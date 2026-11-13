//! In-app updates, from the releases published on `Primnox/public`.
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

use base64::Engine;
use serde::Serialize;
use tauri::ipc::Channel;
use tauri::{AppHandle, Runtime, State};
use tauri_plugin_updater::{Error, Update, UpdaterExt};

use crate::backend;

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
/// 2.0.10. Only meaningful after `download` has verified the signature.
pub fn signed_for(signature: &str, version: &str) -> bool {
    signed_file(signature).is_some_and(|file| file.contains(&format!("_{version}_")))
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
    let stopping = app.clone();
    let updater = app
        .updater_builder()
        // Replaces the plugin's own hook, so it is called here too.
        .on_before_exit(move || {
            backend::stop();
            stopping.cleanup_before_exit();
        })
        .build()
        .map_err(|e| describe(&e))?;
    let found = updater.check().await.map_err(|e| describe(&e))?;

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
pub async fn update_download(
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
    let mut downloaded: u64 = 0;
    let result = update
        .download(
            |chunk, total| {
                downloaded += chunk as u64;
                let _ = on_progress.send(Progress::Chunk { downloaded, total });
            },
            || {
                let _ = on_progress.send(Progress::Finished);
            },
        )
        .await;
    pending.downloading.store(false, Ordering::SeqCst);
    // `download` verifies the signature before it returns the bytes — and with
    // it the trusted comment, which is what makes `signed_for` worth asking.
    let bytes = result.map_err(|e| describe(&e))?;
    if !signed_for(&update.signature, &update.version) {
        return Err(SIGNATURE_REFUSED.into());
    }
    if let Ok(mut slot) = pending.bytes.lock() {
        *slot = Some((update.version.clone(), bytes));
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
}
