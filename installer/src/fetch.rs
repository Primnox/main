//! Downloads. A file appears under its name only once it is whole and right:
//! an installer by Primnox's signature, a model by its SHA-256.

use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use base64::Engine;
use futures_util::StreamExt;
use serde::Deserialize;
use sha2::{Digest, Sha256};

use crate::list::{File, Releases};

/// How long a place may say nothing before it is given up on.
const SILENCE: Duration = Duration::from_secs(30);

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

async fn get(url: &str) -> Result<reqwest::Response, Fault> {
    let said = client()?
        .get(url)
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

/// `url` into `to`; its SHA-256. Removed again when it doesn't come whole.
async fn save(url: &str, to: &Path, stop: &AtomicBool, tell: Tell<'_>) -> Result<String, Fault> {
    let disk = |e: std::io::Error| Fault::Disk(e.to_string());
    if let Some(folder) = to.parent() {
        std::fs::create_dir_all(folder).map_err(disk)?;
    }
    let said = get(url).await?;
    let whole = said.content_length();
    let mut file = std::fs::File::create(to).map_err(disk)?;
    let (mut hash, mut came, mut stream) = (Sha256::new(), 0u64, said.bytes_stream());
    let result = loop {
        if stop.load(Ordering::SeqCst) {
            break Err(Fault::Stopped);
        }
        match stream.next().await {
            None if whole.is_some_and(|w| w != came) => {
                break Err(Fault::Unreachable("the download broke off".into()))
            }
            None => break file.flush().map_err(disk),
            Some(Err(e)) => break Err(Fault::Unreachable(e.to_string())),
            Some(Ok(bytes)) => {
                if let Err(e) = file.write_all(&bytes) {
                    break Err(disk(e));
                }
                hash.update(&bytes);
                came += bytes.len() as u64;
                tell(came, whole);
            }
        }
    };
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
        let to = folder.join("Primnox-installer.exe");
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
