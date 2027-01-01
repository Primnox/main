//! In-app updates, from Primnox's downloads on Cloudflare, or from the same
//! release on `Primnox/public` when those don't answer (docs/releasing.md).
//!
//! The places are asked one at a time here, not all by the plugin. Given the
//! list, it goes on to the next only for some faults: a page that says 200 and
//! isn't JSON ends the check, a server that never answers holds it for good,
//! and an installer that can't be fetched is not looked for elsewhere
//! (tauri-plugin-updater 2.12.0, read 2026-12-25). Wherever an installer comes
//! from, it passes the same signature check.
//!
//! Done here in Rust rather than through the updater plugin's own JS commands
//! for one reason: on Windows, installing runs the NSIS installer and then
//! ends this process with `std::process::exit(0)`. That skips
//! `RunEvent::Exit`, so the bundled backend would be left running — holding
//! its own files open, which the installer then cannot replace. The plugin
//! offers one hook before that exit, and only the Rust side can set it.
//!
//! It also keeps the webview's reach small: it can ask for a check, a
//! download and an install of an update this side found and verified, and
//! nothing else — the plugin's commands are not granted to the window.
//!
//! The plugin finds an update and installs it. The installer itself is fetched
//! by `carry.rs`, which changes a connection that crawls or breaks off; the
//! plugin would wait for the one it has. So the signature is checked here, as
//! the plugin does it and with the same library (`genuine`).
//!
//! The flow is check → download (verified against the public key in
//! tauri.conf.json before it is kept) → install on the person's word. Nothing
//! installs by itself: a reply, or a window under control, stops when the
//! backend does.
//!
//! A verified signature is not enough on its own. `latest.json` is not
//! signed, so whoever could serve it could pair a new version number with an
//! OLD release's installer and signature — a genuine, signed, outdated build.
//! The plugin's `requireSignedVersion` guards this with a `version:` field
//! in the signature, but the Tauri CLI (2.11.5, measured 2026-09-26) never
//! writes one, so turning it on refuses every update. The field it does
//! write, `file:Primnox_2.0.1_x64-setup.exe`, is covered by the same
//! signature and names the version too — `signed_for` checks that instead.
//! When the CLI starts writing `version:`, turn `requireSignedVersion` on.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::Duration;

use base64::Engine;
use futures_util::stream::{FuturesUnordered, StreamExt};
use serde::Serialize;
use tauri::ipc::Channel;
use tauri::{AppHandle, Runtime, State, Url};
use tauri_plugin_updater::{Error, Update, UpdaterExt};

use crate::{backend, carry};

/// How long one place may take over `latest.json`, a kilobyte or two.
const MANIFEST_TIMEOUT: Duration = Duration::from_secs(20);
/// How long the first place has to itself. It answers in 0.3 to 0.5 s.
const HEAD_START: Duration = Duration::from_secs(2);
/// How long a place may take to pick up when asked what is new. For the
/// installer see `carry.rs`, where the whole download has no limit: on a slow
/// line it takes as long as it takes.
const SILENCE: Duration = Duration::from_secs(30);

/// What has been found and downloaded so far, between one command and the next.
#[derive(Default)]
pub struct Pending {
    update: Mutex<Option<Update>>,
    /// Downloaded and verified, with the version it is for.
    bytes: Mutex<Option<(String, Vec<u8>)>>,
    downloading: AtomicBool,
}

#[derive(Serialize, Clone, Debug, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Info {
    pub current_version: String,
    /// Why this build cannot update itself; `None` when it can.
    pub unavailable: Option<String>,
}

#[derive(Serialize, Clone, Debug, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Available {
    pub version: String,
    pub current_version: String,
    pub notes: Option<String>,
    pub date: Option<String>,
    /// Already downloaded in this run — ready to install.
    pub downloaded: bool,
}

#[derive(Serialize, Clone, Debug)]
#[serde(tag = "event", rename_all = "camelCase")]
pub enum Progress {
    #[serde(rename_all = "camelCase")]
    Chunk {
        downloaded: u64,
        total: Option<u64>,
    },
    Finished,
}

/// Why this build cannot update itself, if it cannot.
pub fn unavailable_reason(is_dev: bool, pubkey: &str) -> Option<&'static str> {
    if is_dev {
        return Some("Updates are off in development builds.");
    }
    if pubkey.trim().is_empty() {
        return Some("This build was made without an update key, so it can't check for updates.");
    }
    None
}

/// The public key the build was configured with, from `plugins.updater`.
pub fn configured_pubkey(updater: Option<&serde_json::Value>) -> String {
    updater
        .and_then(|u| u.get("pubkey"))
        .and_then(|k| k.as_str())
        .unwrap_or_default()
        .to_string()
}

/// Where to ask for updates, in order, from `plugins.updater.endpoints`.
pub fn configured_places(updater: Option<&serde_json::Value>) -> Vec<Url> {
    updater
        .and_then(|u| u.get("endpoints"))
        .and_then(|e| e.as_array())
        .map(|list| {
            list.iter()
                .filter_map(|e| e.as_str()?.parse().ok())
                .collect()
        })
        .unwrap_or_default()
}

const SIGNATURE_REFUSED: &str =
    "The downloaded update didn't pass its signature check, so it was not installed.";

/// The installer a signature was made for, from its trusted comment.
pub fn signed_file(signature: &str) -> Option<String> {
    let decoded = base64::engine::general_purpose::STANDARD
        .decode(signature.trim())
        .ok()?;
    let text = String::from_utf8(decoded).ok()?;
    let comment = text
        .lines()
        .find_map(|l| l.strip_prefix("trusted comment: "))?;
    comment
        .split('\t')
        .find_map(|f| f.strip_prefix("file:"))
        .map(str::to_string)
}

/// Was this signature made for `version`'s installer? The bundler names it
/// `<product>_<version>_<arch>…`, so the underscores keep 2.0.1 from matching
/// 2.0.10. Only meaningful once the signature is verified (`genuine`).
pub fn signed_for(signature: &str, version: &str) -> bool {
    signed_file(signature).is_some_and(|file| file.contains(&format!("_{version}_")))
}

/// Is this the installer of `version`, signed with the key this build trusts?
/// The first half is what the plugin's own `download` does: minisign over the
/// bytes, which covers the trusted comment too, and a `version:` in there must
/// be the one announced. Only then is the comment's file name worth reading.
pub fn genuine(bytes: &[u8], signature: &str, pubkey: &str, version: &str) -> bool {
    let text = |encoded: &str| {
        let decoded = base64::engine::general_purpose::STANDARD.decode(encoded.trim());
        String::from_utf8(decoded.ok()?).ok()
    };
    let check = || -> Option<bool> {
        let key = minisign_verify::PublicKey::decode(&text(pubkey)?).ok()?;
        let signed = minisign_verify::Signature::decode(&text(signature)?).ok()?;
        key.verify(bytes, &signed, true).ok()?;
        let said = signed
            .trusted_comment()
            .split('\t')
            .find_map(|f| f.strip_prefix("version:"));
        let plain = |v: &str| v.trim_start_matches('v').to_string();
        Some(said.is_none_or(|v| plain(v) == plain(version)) && signed_for(signature, version))
    };
    check().unwrap_or(false)
}

/// A sentence for the person, not the error's debug text.
pub fn describe(error: &Error) -> String {
    match error {
        Error::Reqwest(_) | Error::Network(_) | Error::Io(_) => {
            "Couldn't reach the update server. Check the connection and try again.".into()
        }
        // Also what every check says until the first release is published.
        Error::ReleaseNotFound => "No update was found on the update server.".into(),
        Error::TargetNotFound(_) | Error::TargetsNotFound(_) => {
            "The newest release has no installer for this computer.".into()
        }
        Error::Minisign(_)
        | Error::Base64(_)
        | Error::SignatureUtf8(_)
        | Error::SignedVersionMismatch { .. }
        | Error::MissingSignedVersion => SIGNATURE_REFUSED.into(),
        other => format!("The update failed: {other}"),
    }
}

fn unavailable<R: Runtime>(app: &AppHandle<R>) -> Option<String> {
    let pubkey = configured_pubkey(app.config().plugins.0.get("updater"));
    unavailable_reason(cfg!(debug_assertions), &pubkey).map(str::to_string)
}

fn available(update: &Update, downloaded: bool) -> Available {
    Available {
        version: update.version.clone(),
        current_version: update.current_version.clone(),
        notes: update.body.clone().filter(|b| !b.trim().is_empty()),
        date: update.date.map(|d| d.to_string()),
        downloaded,
    }
}

fn places<R: Runtime>(app: &AppHandle<R>) -> Vec<Url> {
    configured_places(app.config().plugins.0.get("updater"))
}

/// What one place says: a newer version, or that there is none.
async fn check_at<R: Runtime>(app: &AppHandle<R>, place: &Url) -> Result<Option<Update>, Error> {
    let stopping = app.clone();
    app.updater_builder()
        .endpoints(vec![place.clone()])?
        .timeout(MANIFEST_TIMEOUT)
        .configure_client(|c| c.connect_timeout(SILENCE).read_timeout(SILENCE))
        // Replaces the plugin's own hook, so it is called here too.
        .on_before_exit(move || {
            backend::stop();
            stopping.cleanup_before_exit();
        })
        .build()?
        .check()
        .await
}

/// The first place that answers decides. The next one is asked when one fails,
/// or has said nothing for `HEAD_START`: waiting out a place that is down took
/// the whole `MANIFEST_TIMEOUT` before the other was asked. When none answers,
/// the last one's fault is the one to tell: GitHub is up when anything is.
async fn check_places<R: Runtime>(
    app: &AppHandle<R>,
    places: &[Url],
) -> Result<Option<Update>, Error> {
    let mut left = places.iter().enumerate();
    let mut asked = FuturesUnordered::new();
    let mut fault = (0, Error::EmptyEndpoints);
    loop {
        if asked.is_empty() {
            match left.next() {
                Some((n, place)) => asked.push(ask(app, n, place)),
                None => return Err(fault.1),
            }
        }
        let answer = if left.len() == 0 {
            asked.next().await
        } else {
            match tokio::time::timeout(HEAD_START, asked.next()).await {
                Ok(answer) => answer,
                Err(_) => {
                    if let Some((n, place)) = left.next() {
                        asked.push(ask(app, n, place));
                    }
                    continue;
                }
            }
        };
        match answer {
            Some((_, Ok(found))) => return Ok(found),
            Some((n, Err(e))) => {
                eprintln!("[updater] {} did not answer: {e}", places[n]);
                if n >= fault.0 {
                    fault = (n, e);
                }
            }
            None => {}
        }
    }
}

async fn ask<R: Runtime>(
    app: &AppHandle<R>,
    n: usize,
    place: &Url,
) -> (usize, Result<Option<Update>, Error>) {
    (n, check_at(app, place).await)
}

/// The installer `update` names, verified before anybody gets the bytes.
async fn fetch(
    update: &Update,
    pubkey: &str,
    on: &mut impl FnMut(Progress),
) -> Result<Vec<u8>, String> {
    let bytes = carry::download(&update.download_url, &mut |downloaded, total| {
        on(Progress::Chunk { downloaded, total })
    })
    .await
    .map_err(|e| describe(&e))?;
    if !genuine(&bytes, &update.signature, pubkey, &update.version) {
        return Err(SIGNATURE_REFUSED.into());
    }
    on(Progress::Finished);
    Ok(bytes)
}

/// `update`'s installer, or the same version's from another place when that
/// one can't be fetched or fails its check. What is told is the first fault.
async fn fetch_somewhere<R: Runtime>(
    app: &AppHandle<R>,
    update: Update,
    places: &[Url],
    on: &mut impl FnMut(Progress),
) -> Result<(Update, Vec<u8>), String> {
    let pubkey = configured_pubkey(app.config().plugins.0.get("updater"));
    let fault = match fetch(&update, &pubkey, on).await {
        Ok(bytes) => return Ok((update, bytes)),
        Err(e) => e,
    };
    for place in places {
        let Ok(Some(other)) = check_at(app, place).await else {
            continue;
        };
        if other.version != update.version || other.download_url == update.download_url {
            continue;
        }
        eprintln!("[updater] {fault} Trying {}", other.download_url);
        if let Ok(bytes) = fetch(&other, &pubkey, on).await {
            return Ok((other, bytes));
        }
    }
    Err(fault)
}

#[tauri::command]
pub fn update_info<R: Runtime>(app: AppHandle<R>) -> Info {
    Info {
        current_version: app.package_info().version.to_string(),
        unavailable: unavailable(&app),
    }
}

#[tauri::command]
pub async fn update_check<R: Runtime>(
    app: AppHandle<R>,
    pending: State<'_, Pending>,
) -> Result<Option<Available>, String> {
    if let Some(reason) = unavailable(&app) {
        return Err(reason);
    }
    let found = check_places(&app, &places(&app))
        .await
        .map_err(|e| describe(&e))?;

    let downloaded = match (&found, pending.bytes.lock().ok().as_deref()) {
        (Some(update), Some(Some((version, _)))) => *version == update.version,
        _ => false,
    };
    let answer = found.as_ref().map(|u| available(u, downloaded));
    if !downloaded {
        if let Ok(mut bytes) = pending.bytes.lock() {
            *bytes = None;
        }
    }
    if let Ok(mut slot) = pending.update.lock() {
        *slot = found;
    }
    Ok(answer)
}

#[tauri::command]
pub async fn update_download<R: Runtime>(
    app: AppHandle<R>,
    pending: State<'_, Pending>,
    on_progress: Channel<Progress>,
) -> Result<(), String> {
    let update = pending
        .update
        .lock()
        .ok()
        .and_then(|u| u.clone())
        .ok_or("There is no update to download — check for one first.")?;
    if pending.downloading.swap(true, Ordering::SeqCst) {
        return Err("The update is already downloading.".into());
    }
    let result = fetch_somewhere(&app, update, &places(&app), &mut |p| {
        let _ = on_progress.send(p);
    })
    .await;
    pending.downloading.store(false, Ordering::SeqCst);
    let (update, bytes) = result?;
    if let Ok(mut slot) = pending.bytes.lock() {
        *slot = Some((update.version.clone(), bytes));
    }
    if let Ok(mut slot) = pending.update.lock() {
        *slot = Some(update);
    }
    Ok(())
}

/// Stops the backend and runs the installer. On Windows this does not return.
#[tauri::command]
pub fn update_install<R: Runtime>(
    app: AppHandle<R>,
    pending: State<'_, Pending>,
) -> Result<(), String> {
    let update = pending
        .update
        .lock()
        .ok()
        .and_then(|u| u.clone())
        .ok_or("There is no update to install.")?;
    let bytes = pending
        .bytes
        .lock()
        .ok()
        .and_then(|b| {
            b.as_ref()
                .filter(|(v, _)| *v == update.version)
                .map(|(_, b)| b.clone())
        })
        .ok_or("The update hasn't finished downloading.")?;
    update.install(bytes).map_err(|e| describe(&e))?;
    // Only reached where install() returns (macOS, Linux): start the new build.
    backend::stop();
    app.restart();
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn development_builds_never_update() {
        assert!(unavailable_reason(true, "a key").is_some());
    }

    #[test]
    fn a_build_without_a_key_says_so() {
        assert!(unavailable_reason(false, "")
            .unwrap()
            .contains("update key"));
        assert!(unavailable_reason(false, "  \n").is_some());
        assert_eq!(unavailable_reason(false, "dW50cnVzdGVkIGNvbW1lbnQ6"), None);
    }

    #[test]
    fn reads_the_key_from_the_plugin_config() {
        let updater = serde_json::json!({"pubkey": "KEY", "endpoints": []});
        assert_eq!(configured_pubkey(Some(&updater)), "KEY");
        assert_eq!(configured_pubkey(Some(&serde_json::json!({}))), "");
        assert_eq!(configured_pubkey(None), "");
    }

    #[test]
    fn a_bad_signature_is_named_as_one() {
        let said = describe(&Error::MissingSignedVersion);
        assert!(
            said.contains("signature") && said.contains("not installed"),
            "{said}"
        );
        let said = describe(&Error::SignedVersionMismatch {
            signed: "2.0.0".into(),
            announced: "9.9.9".into(),
        });
        assert!(said.contains("signature"), "{said}");
    }

    fn sig(trusted: &str) -> String {
        base64::engine::general_purpose::STANDARD.encode(format!(
            "untrusted comment: signature from tauri secret key
RUQf
trusted comment: {trusted}
Qk9C
"
        ))
    }

    #[test]
    fn reads_the_installer_a_signature_was_made_for() {
        let s = sig("timestamp:1790386031\tfile:Primnox_2.0.1_x64-setup.exe");
        assert_eq!(
            signed_file(&s).as_deref(),
            Some("Primnox_2.0.1_x64-setup.exe")
        );
        assert_eq!(signed_file("not base64 at all"), None);
        assert_eq!(signed_file(&sig("timestamp:1")), None);
    }

    #[test]
    fn an_old_release_announced_as_a_new_one_is_refused() {
        let s = sig("timestamp:1\tfile:Primnox_2.0.1_x64-setup.exe");
        assert!(signed_for(&s, "2.0.1"));
        assert!(!signed_for(&s, "2.0.2"));
        assert!(!signed_for(&s, "2.0.10"));
        assert!(!signed_for(
            &sig("timestamp:1\tfile:Primnox_2.0.10_x64-setup.exe"),
            "2.0.1"
        ));
        assert!(signed_for(
            &sig("timestamp:1\tfile:Primnox_2.0.0-alpha.1_x64-setup.exe"),
            "2.0.0-alpha.1"
        ));
        assert!(!signed_for(
            &sig("timestamp:1\tfile:Primnox_2.0.0-alpha_x64-setup.exe"),
            "2.0.0-alpha.1"
        ));
    }

    #[test]
    fn a_network_failure_reads_as_one() {
        let said = describe(&Error::Network("timed out".into()));
        assert!(said.contains("Couldn't reach"), "{said}");
    }

    // ── Two places, asked over HTTP ─────────────────────────────────────────
    // A key made for these tests alone and thrown away, and what it signed.
    const KEY: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IG1pbmlzaWduIHB1YmxpYyBrZXk6IDczRTJEMjc3NTNDOEZGRjYKUldUMi84aFRkOUxpYzl3MFpBNVVyaTZhNzEyTGNERGFXd3k4VGU3aUFEbG9CSjJ4M25EVHgwU0oK";
    const NEW: &[u8] = b"Primnox test installer";
    const NEW_SIG: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVUMi84aFRkOUxpY3hRRzE5dnh2aHBOZ1dvcVZOdDVlRmYvQkxwQ05pU0FPeUswSXhWVC9zYXh4bXRYVW8xZlhDU0RLNUdCd2VoQkFndHBsWDk5a0VpMmR1ckNPT0pxeFFVPQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzk4MjA0OTg4CWZpbGU6UHJpbW5veF85LjAuMF94NjQtc2V0dXAuZXhlCmIvN1VOWmp6QTMwc2RpUDhNWlNKQjRUWSszVytQZm5jSVRJOTRoaVZXb0VOcllvVzdEMmlWRy80Q3ZPOFJucS9YNExsaGpuWXpyczFQM2RaN0dsSkNBPT0K";
    const OLD: &[u8] = b"Primnox old installer";
    const OLD_SIG: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVUMi84aFRkOUxpY3d3Zlk0VTdVWWszaVcxYmRDMzQ5Y09EUUpNRmhESi94djRIdzEzN1RwVTQ4akJOWjMzOXlhR083WFBqM3h2RFkvd1ZQZmdlOGowV25GRUNvVGVZcWdnPQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzk4MjA0OTg4CWZpbGU6UHJpbW5veF84LjAuMF94NjQtc2V0dXAuZXhlCkp6bDFGb0pNdXJEMTh0cmFzSDNEWVVEcjBZVDdxakNVSUF0ejdNVzRXRVBCMmkzQU1WS0QxSWRsMGh2bWNmT0xMU1RWMEd2T0FaOXY5R0lYdHEwMkNRPT0K";

    /// A server on this computer: each path with its status and body. Counts what it is asked.
    struct Place {
        at: String,
        asked: std::sync::Arc<std::sync::atomic::AtomicUsize>,
    }

    fn serve(files: impl Fn(&str) -> Vec<(&'static str, u16, Vec<u8>)>) -> Place {
        use std::io::{BufRead, BufReader, Write};
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let at = format!("http://{}", listener.local_addr().unwrap());
        let files = files(&at);
        let asked = std::sync::Arc::new(std::sync::atomic::AtomicUsize::new(0));
        let count = asked.clone();
        std::thread::spawn(move || {
            for stream in listener.incoming() {
                let mut stream = stream.unwrap();
                let mut lines = BufReader::new(stream.try_clone().unwrap()).lines();
                let first = lines.next().unwrap().unwrap();
                while lines.next().is_some_and(|l| !l.unwrap().is_empty()) {}
                count.fetch_add(1, Ordering::SeqCst);
                let path = first.split(' ').nth(1).unwrap().to_string();
                let (status, body) = files
                    .iter()
                    .find(|(p, _, _)| *p == path)
                    .map(|(_, s, b)| (*s, b.clone()))
                    .unwrap_or((404, b"There is no such file.".to_vec()));
                let head = format!(
                    "HTTP/1.1 {status} X\r\ncontent-length: {}\r\nconnection: close\r\n\r\n",
                    body.len()
                );
                let _ = stream.write_all(head.as_bytes());
                let _ = stream.write_all(&body);
            }
        });
        Place { at, asked }
    }

    fn latest(at: &str, version: &str, signature: &str) -> Vec<u8> {
        let one = serde_json::json!({"signature": signature, "url": format!("{at}/setup.exe")});
        let os = if cfg!(windows) {
            "windows"
        } else if cfg!(target_os = "macos") {
            "darwin"
        } else {
            "linux"
        };
        let target = format!("{os}-{}", std::env::consts::ARCH);
        serde_json::json!({"version": version, "notes": "", "platforms": {target: one}})
            .to_string()
            .into_bytes()
    }

    /// A place with everything in order.
    fn good() -> Place {
        serve(|at| {
            vec![
                ("/latest.json", 200, latest(at, "9.0.0", NEW_SIG)),
                ("/setup.exe", 200, NEW.to_vec()),
            ]
        })
    }

    /// An address where nobody listens.
    fn down() -> String {
        let l = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        format!("http://{}", l.local_addr().unwrap())
    }

    /// Check and download as the two commands do, with `first` before `second`.
    fn update_from(first: &str, second: &str) -> Result<(Url, Vec<u8>), String> {
        let places = [first, second].map(|p| format!("{p}/latest.json"));
        update_with(serde_json::json!({"pubkey": KEY, "endpoints": places}))
    }

    /// The same for an app of 2.0.0 with this in its configuration.
    fn update_with(updater: serde_json::Value) -> Result<(Url, Vec<u8>), String> {
        let app = app_with(updater);
        tauri::async_runtime::block_on(async {
            let update = check_places(&app, &super::places(&app))
                .await
                .map_err(|e| describe(&e))?
                .ok_or("no update")?;
            let (update, bytes) =
                fetch_somewhere(&app, update, &super::places(&app), &mut |_| {}).await?;
            Ok((update.download_url, bytes))
        })
    }

    fn app_with(updater: serde_json::Value) -> AppHandle<tauri::test::MockRuntime> {
        let mut context = tauri::test::mock_context(tauri::test::noop_assets());
        context.config_mut().version = Some("2.0.0".into());
        context
            .config_mut()
            .plugins
            .0
            .insert("updater".into(), updater);
        let app = tauri::test::mock_builder()
            .plugin(tauri_plugin_updater::Builder::new().build())
            .build(context)
            .unwrap();
        app.handle().clone()
    }

    fn came_from(got: Result<(Url, Vec<u8>), String>, place: &Place) {
        let (url, bytes) = got.unwrap();
        assert_eq!(url.as_str(), format!("{}/setup.exe", place.at));
        assert_eq!(bytes, NEW);
    }

    #[test]
    fn cloudflare_is_asked_first_and_github_not_at_all() {
        let (cloudflare, github) = (good(), good());
        came_from(update_from(&cloudflare.at, &github.at), &cloudflare);
        assert_eq!(github.asked.load(Ordering::SeqCst), 0);
    }

    #[test]
    fn when_cloudflare_is_down_github_is_used() {
        let github = good();
        came_from(update_from(&down(), &github.at), &github);
        for status in [404, 429, 503] {
            let out = serve(|_| vec![("/latest.json", status, b"error".to_vec())]);
            came_from(update_from(&out.at, &github.at), &github);
        }
    }

    #[test]
    fn a_place_that_says_nothing_does_not_hold_up_the_check() {
        // It takes the call and never answers, which used to cost the whole of MANIFEST_TIMEOUT.
        let silent = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let at = format!("http://{}", silent.local_addr().unwrap());
        let github = good();
        let began = std::time::Instant::now();
        let app = app_with(serde_json::json!({"pubkey": KEY, "endpoints": [format!("{at}/latest.json"), format!("{}/latest.json", github.at)]}));
        let found = tauri::async_runtime::block_on(check_places(&app, &super::places(&app)));
        assert_eq!(found.unwrap().unwrap().version, "9.0.0");
        assert!(began.elapsed() < MANIFEST_TIMEOUT / 2, "{:?}", began.elapsed());
    }

    #[test]
    fn a_page_in_place_of_the_manifest_does_not_end_the_check() {
        // The plugin alone stops here: it reads any 200 as JSON.
        let page = serve(|_| vec![("/latest.json", 200, b"<html>Sorry</html>".to_vec())]);
        let github = good();
        came_from(update_from(&page.at, &github.at), &github);
    }

    #[test]
    fn an_installer_cloudflare_cannot_give_comes_from_github() {
        let without = serve(|at| vec![("/latest.json", 200, latest(at, "9.0.0", NEW_SIG))]);
        let github = good();
        came_from(update_from(&without.at, &github.at), &github);
    }

    #[test]
    fn a_changed_installer_is_refused_wherever_it_is() {
        let changed = || {
            serve(|at| {
                vec![
                    ("/latest.json", 200, latest(at, "9.0.0", NEW_SIG)),
                    ("/setup.exe", 200, b"Primnox test installeR".to_vec()),
                ]
            })
        };
        let github = good();
        came_from(update_from(&changed().at, &github.at), &github);
        let refused = update_from(&changed().at, &changed().at).unwrap_err();
        assert_eq!(refused, SIGNATURE_REFUSED);
    }

    #[test]
    fn an_old_installer_under_a_new_version_is_refused() {
        let old = || {
            serve(|at| {
                vec![
                    ("/latest.json", 200, latest(at, "9.0.0", OLD_SIG)),
                    ("/setup.exe", 200, OLD.to_vec()),
                ]
            })
        };
        assert_eq!(
            update_from(&old().at, &old().at).unwrap_err(),
            SIGNATURE_REFUSED
        );
    }

    /// A place whose installer breaks off after `first`, and goes on with `rest` when asked for what is missing.
    fn in_two(first: &'static [u8], rest: &'static [u8]) -> Place {
        use std::io::{BufRead, BufReader, Write};
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let at = format!("http://{}", listener.local_addr().unwrap());
        let manifest = latest(&at, "9.0.0", NEW_SIG);
        let asked = std::sync::Arc::new(std::sync::atomic::AtomicUsize::new(0));
        let count = asked.clone();
        std::thread::spawn(move || {
            for stream in listener.incoming() {
                let mut stream = stream.unwrap();
                let said: Vec<String> = BufReader::new(stream.try_clone().unwrap())
                    .lines()
                    .map(|l| l.unwrap().to_lowercase())
                    .take_while(|l| !l.is_empty())
                    .collect();
                count.fetch_add(1, Ordering::SeqCst);
                let whole = first.len() + rest.len();
                let (head, body): (String, &[u8]) = if said[0].contains("latest.json") {
                    (
                        format!("200 OK\r\ncontent-length: {}", manifest.len()),
                        &manifest,
                    )
                } else if said.contains(&format!("range: bytes={}-", first.len())) {
                    let range = format!("{}-{}/{whole}", first.len(), whole - 1);
                    (
                        format!(
                            "206 Part\r\ncontent-range: bytes {range}\r\ncontent-length: {}",
                            rest.len()
                        ),
                        rest,
                    )
                } else {
                    (format!("200 OK\r\ncontent-length: {whole}"), first)
                };
                let _ = write!(stream, "HTTP/1.1 {head}\r\nconnection: close\r\n\r\n");
                let _ = stream.write_all(body);
            }
        });
        Place { at, asked }
    }

    #[test]
    fn an_installer_that_breaks_off_is_carried_on_where_it_was() {
        let (cloudflare, github) = (in_two(&NEW[..9], &NEW[9..]), good());
        came_from(update_from(&cloudflare.at, &github.at), &cloudflare);
        // The manifest, the first nine bytes, the rest.
        assert_eq!(cloudflare.asked.load(Ordering::SeqCst), 3);
        assert_eq!(github.asked.load(Ordering::SeqCst), 0);
    }

    #[test]
    fn one_whose_second_half_is_another_files_is_refused() {
        let changed = || in_two(&NEW[..9], b"est installeR");
        assert_eq!(NEW.len(), 9 + b"est installeR".len());
        let github = good();
        came_from(update_from(&changed().at, &github.at), &github);
        assert_eq!(
            update_from(&changed().at, &changed().at).unwrap_err(),
            SIGNATURE_REFUSED
        );
    }

    #[test]
    fn only_the_trusted_key_and_the_announced_version_will_do() {
        assert!(genuine(NEW, NEW_SIG, KEY, "9.0.0"));
        assert!(!genuine(NEW, NEW_SIG, KEY, "9.0.1"));
        assert!(!genuine(NEW, OLD_SIG, KEY, "9.0.0"));
        assert!(!genuine(OLD, NEW_SIG, KEY, "9.0.0"));
        assert!(!genuine(NEW, "", KEY, "9.0.0"));
        assert!(!genuine(NEW, NEW_SIG, "", "9.0.0"));
        // The key installed copies trust did not sign the tests' installer.
        let config: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        let ours = configured_pubkey(config["plugins"].get("updater"));
        assert!(!genuine(NEW, NEW_SIG, &ours, "9.0.0"));
    }

    #[test]
    fn with_both_down_it_says_so() {
        let said = update_from(&down(), &down()).unwrap_err();
        assert!(said.contains("Couldn't reach"), "{said}");
    }

    #[test]
    #[ignore = "downloads the published installer, 104 MB; run it by hand, built with PRIMNOX_REAL_WAITS=1"]
    fn the_published_update_comes_and_is_genuine() {
        let config: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        let began = std::time::Instant::now();
        let (url, bytes) = update_with(config["plugins"]["updater"].clone()).unwrap();
        println!(
            "{} bytes from {url} in {:.0?}",
            bytes.len(),
            began.elapsed()
        );
        assert_eq!(url.host_str(), Some("downloads.primnox.workers.dev"));
    }

    #[test]
    fn this_build_asks_cloudflare_and_then_github() {
        let config: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).unwrap();
        let updater = config["plugins"].get("updater");
        let hosts: Vec<String> = configured_places(updater)
            .iter()
            .map(|u| u.host_str().unwrap().to_string())
            .collect();
        assert_eq!(hosts, ["downloads.primnox.workers.dev", "github.com"]);
        // The key every installed copy trusts. It changes only with a new key pair.
        assert!(configured_pubkey(updater).starts_with("dW50cnVzdGVkIGNvbW1lbnQ6"));
        assert!(configured_places(None).is_empty());
    }
}
