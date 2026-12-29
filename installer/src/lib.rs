//! Primnox Setup: the window that installs Primnox.
//!
//! `ui/` asks and shows, `setup.rs` does it, `fetch.rs` downloads and checks,
//! `list.rs` knows what there is. The page can only call the commands here.

pub mod fetch;
pub mod list;
pub mod setup;

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::ipc::Channel;
use tauri::State;

#[derive(Default)]
struct Going {
    on: AtomicBool,
    stop: AtomicBool,
}

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
struct Start {
    folder: String,
    mirror_bytes: u64,
    memory_bytes: u64,
}

/// Ten times a second is enough to look at. A download comes in thousands of
/// pieces, and with one message each the bar fell far behind the number.
#[derive(Default)]
struct Seldom(Option<(std::mem::Discriminant<setup::Progress>, Instant)>);

impl Seldom {
    fn lets(&mut self, p: &setup::Progress) -> bool {
        let (step, now) = (std::mem::discriminant(p), Instant::now());
        let whole = match p {
            setup::Progress::Install => true,
            setup::Progress::Download { came, total }
            | setup::Progress::Mirror { came, total }
            | setup::Progress::Memory { came, total } => *total == Some(*came),
        };
        let due = self
            .0
            .is_none_or(|(s, at)| s != step || now - at >= Duration::from_millis(100));
        if due || whole {
            self.0 = Some((step, now));
        }
        due || whole
    }
}

#[tauri::command]
fn start() -> Start {
    let parts = list::parts();
    let sum = |files: &[list::File]| files.iter().map(|f| f.bytes).sum();
    Start {
        folder: setup::usual_folder(),
        mirror_bytes: sum(&parts.mirror),
        memory_bytes: sum(&parts.memory),
    }
}

/// The folder as it will be used, or why it can't be.
#[tauri::command]
fn check_folder(folder: String) -> Result<String, String> {
    setup::folder(&folder)
}

#[tauri::command]
async fn install(
    mut wishes: setup::Wishes,
    going: State<'_, Going>,
    on_progress: Channel<setup::Progress>,
) -> Result<setup::Done, String> {
    wishes.folder = setup::folder(&wishes.folder)?;
    if setup::is_running() {
        return Err("Primnox is open. Close it, then try again.".into());
    }
    if going.on.swap(true, Ordering::SeqCst) {
        return Err("Primnox is already being installed.".into());
    }
    going.stop.store(false, Ordering::SeqCst);
    let mut seldom = Seldom::default();
    let scratch = std::env::temp_dir().join(format!("primnox-setup-{}", std::process::id()));
    let done = setup::install(
        &wishes,
        &setup::Places {
            carried: list::carried(),
            releases: &list::releases(),
            parts: &list::parts(),
            models: &setup::models_folder(),
            scratch: &scratch,
        },
        &going.stop,
        &mut |p| {
            if seldom.lets(&p) {
                let _ = on_progress.send(p);
            }
        },
    )
    .await;
    let _ = std::fs::remove_dir_all(&scratch);
    going.on.store(false, Ordering::SeqCst);
    done
}

#[tauri::command]
fn stop(going: State<'_, Going>) {
    going.stop.store(true, Ordering::SeqCst);
}

/// Opens the Primnox that was just installed.
#[tauri::command]
fn open_primnox(folder: String) -> Result<(), String> {
    let program = format!("{}\\{}", setup::folder(&folder)?, setup::PROGRAM);
    std::process::Command::new(program)
        .spawn()
        .map(|_| ())
        .map_err(|_| "Primnox didn't open. Start it from the Start menu.".into())
}

pub fn run() {
    if cfg!(windows) && tauri::webview_version().is_err() {
        // Every Windows 11 and most of Windows 10 has it. Without it there is no window to say this in.
        let _ = std::process::Command::new("powershell")
            .args(["-NoProfile", "-WindowStyle", "Hidden", "-Command",
                   "Add-Type -AssemblyName PresentationFramework; [void][System.Windows.MessageBox]::Show('Primnox needs Microsoft Edge WebView2, which this computer does not have. Install it from microsoft.com, then open Primnox Setup again.', 'Primnox Setup')"])
            .status();
        return;
    }
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .manage(Going::default())
        .invoke_handler(tauri::generate_handler![
            start,
            check_folder,
            install,
            stop,
            open_primnox
        ])
        .run(tauri::generate_context!())
        .expect("Primnox Setup could not start");
}

#[cfg(test)]
mod tests {
    use super::*;
    use setup::Progress::*;

    #[test]
    fn it_tells_seldom_but_never_leaves_out_a_step_or_the_end() {
        let mut seldom = Seldom::default();
        let at = |came| Download {
            came,
            total: Some(1000),
        };
        let told = (1..=1000).filter(|n| seldom.lets(&at(*n))).count();
        assert!((2..20).contains(&told), "{told}");
        assert!(seldom.lets(&Install));
        assert!(seldom.lets(&Memory {
            came: 1,
            total: Some(9)
        }));
    }
}
