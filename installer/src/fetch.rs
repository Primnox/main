//! Downloads. A file appears under its name only once it is whole and right:
//! an installer by Primnox's signature, a model by its SHA-256.

use std::io::{Seek, SeekFrom, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use base64::Engine;
use futures_util::StreamExt;
use serde::Deserialize;
use sha2::{Digest, Sha256};

use crate::list::{File, Releases};

/// The name Primnox's own installer has here, while it is needed.
pub const INSTALLER: &str = "Primnox-installer.exe";

/// The tests can't wait as long as a person's line may need.
const fn wait(real: u64, in_tests: u64) -> Duration {
    Duration::from_millis(if cfg!(test) { in_tests } else { real })
}

/// How long a place may say nothing before it is given up on.
const SILENCE: Duration = wait(30_000, 2_000);

/// The same in the middle of a file, where giving up throws away what came.
const LOST: Duration = wait(90_000, 3_000);

/// How long one connection may take to answer at all. Cloudflare left some waiting for half a minute and
/// answered the next at once (2026-12-28).
const ANSWER: Duration = wait(10_000, 300);

/// Fewer bytes a second than this is a crawl. On 2026-12-28 the same file came at 0.04 MB/s over one
/// connection and at 8 over the next, so a crawling one is dropped and a new one carries on from there.
const CRAWL: f64 = if cfg!(test) { 1e5 } else { 1e6 };

/// How long a crawl, or silence, is watched before that. Twice as long from the second on: a line that is
/// slow by itself isn't helped by a new connection, and loses about a tenth to them. It went on doubling
/// until one connection in six was fast (2026-12-29): the sixth was waited on for 160 seconds, and 4 MB took
/// 4 minutes. As short again once one is fast.
const PATIENCE: Duration = wait(5_000, 200);

/// How often the speed and the Cancel button are looked at while nothing comes.
const LOOK: Duration = wait(500, 40);

#[derive(Debug, PartialEq)]
pub enum Fault {
    /// The person pressed Cancel.
    Stopped,
    /// No answer, or not a good one.
    Unreachable(String),
    /// It came, and is not what it should be.
    Wrong,
    /// It could not be written here.
    Disk(String),
}

/// Told as it comes: how many bytes so far, and of how many when that is known.
pub type Tell<'a> = &'a mut (dyn FnMut(u64, Option<u64>) + Send);

fn client() -> Result<reqwest::Client, Fault> {
    reqwest::Client::builder()
        .user_agent("Primnox-Setup")
        .connect_timeout(SILENCE)
        .read_timeout(SILENCE)
        .build()
        .map_err(|e| Fault::Unreachable(e.to_string()))
}

/// `url`, from its byte `from` on when that isn't the first.
async fn get(url: &str, from: u64) -> Result<reqwest::Response, Fault> {
    let mut asked = client()?.get(url);
    if from > 0 {
        asked = asked.header("Range", format!("bytes={from}-"));
    }
    let said = asked
        .send()
        .await
        .map_err(|e| Fault::Unreachable(e.to_string()))?;
    if !said.status().is_success() {
        return Err(Fault::Unreachable(format!(
            "{url} answered {}",
            said.status()
        )));
    }
    Ok(said)
}

fn disk(e: std::io::Error) -> Fault {
    Fault::Disk(e.to_string())
}

/// Where a 206 says its bytes start.
fn starts_at(said: &reqwest::Response) -> Option<u64> {
    let range = said.headers().get("Content-Range")?.to_str().ok()?;
    range
        .strip_prefix("bytes ")?
        .split('-')
        .next()?
        .parse()
        .ok()
}

/// A file on its way, over as many connections as it takes.
struct Coming {
    file: std::fs::File,
    hash: Sha256,
    came: u64,
    whole: Option<u64>,
    /// Can this place carry on in the middle of a file? Taken to be so until it doesn't.
    resumes: bool,
    patience: Duration,
    /// When the last byte came, over whichever connection.
    heard: Instant,
}

impl Coming {
    /// One connection, from where the last one got to. True: the file is whole. False: this one only crawls.
    async fn over_one(
        &mut self,
        url: &str,
        stop: &AtomicBool,
        tell: Tell<'_>,
    ) -> Result<bool, Fault> {
        let said = match tokio::time::timeout(ANSWER, get(url, self.came)).await {
            Ok(said) => said?,
            Err(_) => return Ok(false),
        };
        if said.status() == reqwest::StatusCode::PARTIAL_CONTENT {
            if starts_at(&said) != Some(self.came) {
                return Err(Fault::Unreachable("other bytes than were asked for".into()));
            }
        } else {
            if self.came > 0 {
                // It sends everything again, so another connection would only lose what this one brings.
                self.resumes = false;
                self.file.set_len(0).map_err(disk)?;
                self.file.seek(SeekFrom::Start(0)).map_err(disk)?;
                (self.hash, self.came) = (Sha256::new(), 0);
            }
            self.whole = said.content_length();
        }
        let mut stream = said.bytes_stream();
        let (mut since, mut had, mut last) = (Instant::now(), self.came, Instant::now());
        loop {
            if stop.load(Ordering::SeqCst) {
                return Err(Fault::Stopped);
            }
            match tokio::time::timeout(LOOK, stream.next()).await {
                Ok(None) if self.whole.is_some_and(|w| w != self.came) => {
                    return Err(Fault::Unreachable("the download broke off".into()))
                }
                Ok(None) => return Ok(true),
                Ok(Some(Err(e))) => return Err(Fault::Unreachable(e.to_string())),
                Ok(Some(Ok(bytes))) => {
                    self.file.write_all(&bytes).map_err(disk)?;
                    self.hash.update(&bytes);
                    self.came += bytes.len() as u64;
                    last = Instant::now();
                    self.heard = last;
                    tell(self.came, self.whole);
                }
                Err(_) => {}
            }
            if !self.resumes {
                continue;
            }
            if last.elapsed() >= PATIENCE {
                return Ok(false);
            }
            let took = since.elapsed();
            if took < self.patience {
                continue;
            }
            let rate = (self.came - had) as f64 / took.as_secs_f64();
            let left = self.whole.map(|w| w.saturating_sub(self.came) as f64);
            if rate >= CRAWL {
                self.patience = PATIENCE;
            } else if left.is_none_or(|l| l > rate * took.as_secs_f64()) {
                self.patience = PATIENCE * 2;
                return Ok(false);
            }
            (since, had) = (Instant::now(), self.came);
        }
    }
}

/// `url` into `to`; its SHA-256. Removed again when it doesn't come whole.
async fn save(url: &str, to: &Path, stop: &AtomicBool, tell: Tell<'_>) -> Result<String, Fault> {
    if let Some(folder) = to.parent() {
        std::fs::create_dir_all(folder).map_err(disk)?;
    }
    let mut it = Coming {
        file: std::fs::File::create(to).map_err(disk)?,
        hash: Sha256::new(),
        came: 0,
        whole: None,
        resumes: true,
        patience: PATIENCE,
        heard: Instant::now(),
    };
    let result = loop {
        let said = it.over_one(url, stop, &mut *tell).await;
        let enough = if it.came > 0 { LOST } else { SILENCE };
        match said {
            _ if stop.load(Ordering::SeqCst) => break Err(Fault::Stopped),
            Ok(true) => break it.file.flush().map_err(disk),
            Ok(false) if it.heard.elapsed() < enough => {}
            Ok(false) => break Err(Fault::Unreachable("nothing comes any more".into())),
            // Broken off in the middle. Nothing at all yet is a place that is down: the caller has another.
            Err(Fault::Unreachable(_))
                if it.came > 0 && it.resumes && it.heard.elapsed() < enough =>
            {
                tokio::time::sleep(LOOK).await
            }
            Err(e) => break Err(e),
        }
    };
    let Coming { file, hash, .. } = it;
    drop(file);
    if let Err(e) = result {
        let _ = std::fs::remove_file(to);
        return Err(e);
    }
    Ok(hash.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

pub fn sha256_of(path: &Path) -> Option<String> {
    let mut file = std::fs::File::open(path).ok()?;
    let mut hash = Sha256::new();
    std::io::copy(&mut file, &mut hash).ok()?;
    Some(hash.finalize().iter().map(|b| format!("{b:02x}")).collect())
}

/// One file of a model into the models' folder. One that is there and right is left alone.
pub async fn model(
    file: &File,
    folder: &Path,
    stop: &AtomicBool,
    tell: Tell<'_>,
) -> Result<(), Fault> {
    // Without a hash it can't be checked, and what can't be checked is not used (hub.py says the same).
    if file.sha256.is_empty() {
        return Err(Fault::Wrong);
    }
    let to = folder.join(&file.path);
    if sha256_of(&to).as_deref() == Some(&file.sha256) {
        tell(file.bytes, Some(file.bytes));
        return Ok(());
    }
    let part = to.with_extension("part");
    if save(&file.url, &part, stop, tell).await? != file.sha256 {
        let _ = std::fs::remove_file(&part);
        return Err(Fault::Wrong);
    }
    std::fs::rename(&part, &to).map_err(|e| Fault::Disk(e.to_string()))
}

#[derive(Deserialize)]
struct Platform {
    signature: String,
    url: String,
}

#[derive(Deserialize)]
struct Manifest {
    version: String,
    platforms: std::collections::HashMap<String, Platform>,
}

/// A release as one place announces it.
#[derive(Clone, Debug)]
pub struct Release {
    pub version: String,
    pub url: String,
    signature: String,
}

pub async fn release_at(place: &str) -> Result<Release, Fault> {
    let bad = |e: reqwest::Error| Fault::Unreachable(e.to_string());
    let said = client()?
        .get(place)
        // A manifest is a kilobyte or two: one that trickles in is as good as none.
        .timeout(Duration::from_secs(20))
        .send()
        .await
        .map_err(bad)?
        .error_for_status()
        .map_err(bad)?;
    let said: Manifest = serde_json::from_str(&said.text().await.map_err(bad)?)
        .map_err(|e| Fault::Unreachable(e.to_string()))?;
    let one = said
        .platforms
        .get("windows-x86_64")
        .ok_or_else(|| Fault::Unreachable("no Windows installer".into()))?;
    Ok(Release {
        version: said.version,
        url: one.url.clone(),
        signature: one.signature.clone(),
    })
}

fn text(base64: &str) -> Option<String> {
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(base64.trim())
        .ok()?;
    String::from_utf8(bytes).ok()
}

/// Is this the installer Primnox signed, for the version announced? As the app's
/// updater asks it (frontend/src-tauri/src/updater.rs): `latest.json` itself isn't
/// signed, so a genuine old installer could be passed off as a new one but for the
/// file name, which the signature covers.
fn genuine(installer: &Path, release: &Release, pubkey: &str) -> bool {
    let check = || -> Option<bool> {
        let key = minisign_verify::PublicKey::decode(&text(pubkey)?).ok()?;
        let signature = minisign_verify::Signature::decode(&text(&release.signature)?).ok()?;
        key.verify(&std::fs::read(installer).ok()?, &signature, true)
            .ok()?;
        let file = signature
            .trusted_comment()
            .split('\t')
            .find_map(|f| f.strip_prefix("file:"))?
            .to_string();
        Some(file.contains(&format!("_{}_", release.version)))
    };
    check().unwrap_or(false)
}

/// The newest installer, checked, from the first place that has a good one.
/// The first that answers says which version it is; the others only stand in for it.
pub async fn installer(
    releases: &Releases,
    folder: &Path,
    stop: &AtomicBool,
    tell: Tell<'_>,
) -> Result<(PathBuf, String), Fault> {
    let mut fault = Fault::Unreachable("nowhere to look".into());
    let mut version: Option<String> = None;
    for place in &releases.places {
        let release = match release_at(place).await {
            Ok(r) if version.as_ref().is_none_or(|v| *v == r.version) => r,
            Ok(_) => continue,
            Err(e) => {
                fault = e;
                continue;
            }
        };
        version = Some(release.version.clone());
        let to = folder.join(INSTALLER);
        match save(&release.url, &to, stop, tell).await {
            Ok(_) if genuine(&to, &release, &releases.pubkey) => return Ok((to, release.version)),
            Ok(_) => {
                let _ = std::fs::remove_file(&to);
                fault = Fault::Wrong;
            }
            Err(e @ (Fault::Stopped | Fault::Disk(_))) => return Err(e),
            Err(e) => fault = e,
        }
    }
    Err(fault)
}
