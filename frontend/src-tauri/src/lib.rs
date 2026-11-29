//! Primnox V2 desktop shell (Tauri).
//!
//! Deliberately much smaller than V1's `src-tauri`: this crate's whole job is
//! "show the window, run the backend behind it, kill the backend when the
//! window closes." V1's shell additionally reproduces an Electron IPC surface
//! (`window.electron.ipcRenderer`), a "Dynamic Island" overlay window,
//! clipboard-rewriting smart-paste on a global shortcut, and a system tray —
//! none of which frontend's React code calls into (confirmed by grep
//! before writing this: no `window.electron`, no Tauri `invoke`, no
//! `@tauri-apps/*` import anywhere in frontend/src). It talks to the
//! backend over plain HTTP and WebSocket, the same as it would in a browser
//! tab — the window is a shell around that, not a bridge to it.
//!
//! Closing the window quits the app and kills the backend, rather than
//! folding to a tray — the simplest, most predictable behaviour, and the
//! right default for a first release with no tray UI of its own yet.
//!
//! The one thing the React side does call into is the updater (`updater.rs`):
//! installing has to stop the backend first, which only this side can do.

pub mod backend;
pub mod browser;
pub mod presence;
pub mod quickask;
pub mod updater;

use tauri::{Manager, RunEvent, WindowEvent};

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        // First, so a second launch exits before its setup() runs: that setup
        // would reclaim port 4109 by killing the running app's backend, and
        // every turn in flight in the first window died with it. Instead the
        // existing window is brought forward.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(quickask::plugin())
        .manage(updater::Pending::default())
        .manage(presence::Saved::default())
        .invoke_handler(tauri::generate_handler![
            updater::update_info,
            updater::update_check,
            updater::update_download,
            updater::update_install,
            presence::shell_window,
            presence::control_mode,
            browser::browser_open,
            browser::browser_bounds,
            browser::browser_go,
            browser::browser_close,
        ])
        .setup(|app| {
            let handle = app.handle();
            let resource_dir = handle.path().resource_dir().unwrap_or_default();
            // The backend can't know which build it shipped in; tell it, so the
            // beta roster reports the real version instead of a guess.
            let version = handle.package_info().version.to_string();
            backend::start(&resource_dir, cfg!(debug_assertions), &version);
            quickask::register(handle);
            Ok(())
        })
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { .. } = event {
                backend::stop();
            }
        })
        .build(tauri::generate_context!())
        .expect("error while building Primnox");

    app.run(|_app, event| {
        if let RunEvent::ExitRequested { .. } | RunEvent::Exit = event {
            backend::stop();
        }
    });
}
