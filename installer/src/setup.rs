//! The installation itself: get Primnox's own installer, run it without its
//! window, then fetch the parts the person ticked.
//!
//! That installer stays the one that puts files in place, because it is also
//! what an installed copy updates itself with. This window only asks, downloads
//! and shows how far it is.

use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::atomic::AtomicBool;

use serde::{Deserialize, Serialize};

use crate::fetch::{self, Fault};
use crate::list::{Carried, File, Parts, Releases};

/// The app's program (package `name` in frontend/src-tauri/Cargo.toml) and its engine.
pub const PROGRAM: &str = "primnox2.exe";
const ENGINE: &str = "primnox_backend.exe";

#[derive(Deserialize, Clone, Debug)]
#[serde(rename_all = "camelCase")]
pub struct Wishes {
    pub folder: String,
    pub desktop: bool,
    pub autostart: bool,
    pub mirror: bool,
    pub memory: bool,
}

#[derive(Serialize, Clone, Debug, PartialEq)]
#[serde(tag = "step", rename_all = "camelCase")]
pub enum Progress {
    Download { came: u64, total: Option<u64> },
    Install,
    Mirror { came: u64, total: Option<u64> },
    Memory { came: u64, total: Option<u64> },
}

#[derive(Serialize, Debug, PartialEq)]
#[serde(rename_all = "camelCase")]
pub struct Done {
    pub version: String,
    /// Parts that were wanted and didn't come. Primnox fetches them itself later.
    pub missed: Vec<&'static str>,
}

/// The folder as it will be used: absolute, on a drive, and one of Primnox's own,
/// so that installing into Documents never mixes the two.
pub fn folder(said: &str) -> Result<String, String> {
    let path = said.trim().trim_matches('"').replace('/', "\\");
    let path = path.trim_end_matches('\\');
    let bytes = path.as_bytes();
    let on_a_drive = bytes.len() >= 2 && bytes[0].is_ascii_alphabetic() && bytes[1] == b':';
    let rest = path.get(2..).unwrap_or_default();
    if !on_a_drive
        || !(rest.is_empty() || rest.starts_with('\\'))
        || rest
            .chars()
            .any(|c| c.is_control() || "<>:\"|?*".contains(c))
        || rest.split('\\').any(|part| part == "..")
    {
        return Err("Choose a folder on this computer, such as C:\\Programs\\Primnox.".into());
    }
    let own = path
        .rsplit('\\')
        .next()
        .is_some_and(|last| last.eq_ignore_ascii_case("Primnox"));
    Ok(if own {
        path.to_string()
    } else {
        format!("{path}\\Primnox")
    })
}

/// What the installer is told. `/NODESKTOP` and `/AUTOSTART` are ours
/// (frontend/src-tauri/windows/hooks.nsh). `/D=` has to be last, and without
/// quotes even when the folder has spaces: NSIS takes the rest of the line.
pub fn arguments(wishes: &Wishes) -> String {
    let mut said = String::from("/S");
    if !wishes.desktop {
        said += " /NODESKTOP";
    }
    if wishes.autostart {
        said += " /AUTOSTART";
    }
    format!("{said} /D={}", wishes.folder)
}

fn run(installer: &Path, arguments: &str) -> std::io::Result<bool> {
    let mut command = Command::new(installer);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.raw_arg(arguments);
    }
    #[cfg(not(windows))]
    command.args(arguments.split(' '));
    Ok(command.status()?.success())
}

/// A tool of Windows, without a console window flashing up.
fn ask_windows(program: &str, arguments: &[&str]) -> String {
    let mut command = Command::new(program);
    command.args(arguments);
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    command
        .output()
        .map(|o| String::from_utf8_lossy(&o.stdout).into_owned())
        .unwrap_or_default()
}

/// Is a copy open? Its files can't be replaced then, and closing it for the
/// person could lose a reply that is being written.
pub fn is_running() -> bool {
    [PROGRAM, ENGINE].iter().any(|name| {
        ask_windows(
            "tasklist",
            &["/FI", &format!("IMAGENAME eq {name}"), "/NH", "/FO", "CSV"],
        )
        .to_lowercase()
        .contains(name)
    })
}

/// Where it is installed already, or where it goes when nobody says otherwise.
pub fn usual_folder() -> String {
    let said = ask_windows(
        "reg",
        &[
            "query",
            r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\Primnox",
            "/v",
            "InstallLocation",
        ],
    );
    installed_in(&said).unwrap_or_else(|| {
        let local = std::env::var("LOCALAPPDATA").unwrap_or_else(|_| "C:".into());
        format!("{local}\\Primnox")
    })
}

fn installed_in(said: &str) -> Option<String> {
    let line = said.lines().find(|l| l.contains("InstallLocation"))?;
    folder(line.split_once("REG_SZ")?.1).ok()
}

/// Where the app reads its models from (backend/primnox2/models/parts.py `folder`).
pub fn models_folder() -> PathBuf {
    if let Some(said) = std::env::var_os("PRIMNOX2_MODELS") {
        return said.into();
    }
    let local = std::env::var_os("LOCALAPPDATA").map(PathBuf::from);
    local
        .unwrap_or_else(std::env::temp_dir)
        .join("Primnox2")
        .join("models")
}

/// What was ticked, where the app looks for it. Memory search turned down is not
/// downloaded by the app either. The Privacy Mirror starts out unticked, so not
/// ticking it is no answer: nothing is written, the Mirror is off, and the app
/// gets its model if it is switched on one day.
fn write_choices(models: &Path, wishes: &Wishes) -> std::io::Result<()> {
    let mut said = serde_json::json!({"memory": if wishes.memory { "yes" } else { "no" }});
    if wishes.mirror {
        said["mirror"] = "yes".into();
    }
    std::fs::create_dir_all(models)?;
    std::fs::write(models.join("choices.json"), said.to_string())
}

/// A sentence for the person.
pub fn say(fault: &Fault) -> String {
    match fault {
        Fault::Stopped => "Stopped. Nothing was installed.".into(),
        Fault::Unreachable(_) => {
            "Primnox couldn't be downloaded. Check your internet connection and try again.".into()
        }
        Fault::Wrong => "The download isn't the one Primnox made, so it was not installed. \
                         Try again in a while."
            .into(),
        Fault::Disk(_) => "The download couldn't be saved. Check that there is space on this \
                           computer and try again."
            .into(),
    }
}

pub struct Places<'a> {
    /// Installed instead of the newest release, when there is one.
    pub carried: Option<Carried>,
    pub releases: &'a Releases,
    pub parts: &'a Parts,
    pub models: &'a Path,
    /// A folder of our own for the download, empty and thrown away after.
    pub scratch: &'a Path,
}

/// Primnox's own installer as a file, and its version.
async fn installer(
    at: &Places<'_>,
    stop: &AtomicBool,
    tell: fetch::Tell<'_>,
) -> Result<(PathBuf, String), Fault> {
    let Some(Carried { version, installer }) = at.carried else {
        return fetch::installer(at.releases, at.scratch, stop, tell).await;
    };
    let to = at.scratch.join(fetch::INSTALLER);
    std::fs::create_dir_all(at.scratch)
        .and_then(|_| std::fs::write(&to, installer))
        .map_err(|e| Fault::Disk(e.to_string()))?;
    let size = installer.len() as u64;
    tell(size, Some(size));
    Ok((to, version.into()))
}

pub async fn install(
    wishes: &Wishes,
    at: &Places<'_>,
    stop: &AtomicBool,
    tell: &mut (dyn FnMut(Progress) + Send),
) -> Result<Done, String> {
    let (installer, version) = installer(at, stop, &mut |came, total| {
        tell(Progress::Download { came, total })
    })
    .await
    .map_err(|e| say(&e))?;

    tell(Progress::Install);
    // First, so that the app never starts without knowing.
    write_choices(at.models, wishes).map_err(|e| say(&Fault::Disk(e.to_string())))?;
    let arguments = arguments(wishes);
    let ran = tauri::async_runtime::spawn_blocking(move || run(&installer, &arguments)).await;
    if !matches!(ran, Ok(Ok(true))) {
        return Err(
            "Windows didn't finish installing Primnox. Close other programs, and if your \
                    antivirus asks about Primnox, allow it. Then try again."
                .into(),
        );
    }

    // Primnox is installed from here on: what fails now is fetched by the app itself.
    let mut missed = vec![];
    if wishes.memory {
        let mut on = |came, total| tell(Progress::Memory { came, total });
        if !all(&at.parts.memory, at.models, stop, &mut on).await {
            missed.push("memory");
        }
    }
    if wishes.mirror {
        let mut on = |came, total| tell(Progress::Mirror { came, total });
        if !all(&at.parts.mirror, at.models, stop, &mut on).await {
            missed.push("mirror");
        }
    }
    Ok(Done { version, missed })
}

async fn all(files: &[File], folder: &Path, stop: &AtomicBool, tell: fetch::Tell<'_>) -> bool {
    let total = files.iter().map(|f| f.bytes).sum();
    let mut before = 0;
    for file in files {
        let mut on = |came, _| tell(before + came, Some(total));
        if fetch::model(file, folder, stop, &mut on).await.is_err() {
            return false;
        }
        before += file.bytes;
    }
    true
}

#[cfg(test)]
mod tests;
