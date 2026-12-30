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
mod carry;
pub mod closing;
pub mod links;
pub mod presence;
pub mod updater;
pub mod window_state;

use tauri::{Manager, RunEvent, WebviewWindowBuilder, WindowEvent};

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        // First, so a second launch exits before its setup() runs: that setup
        // would start a second backend over the same data folder, and in the
        // days of the fixed port it killed the running one, with every turn in
        // flight in the first window. Instead the existing window is brought
        // forward.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if closing::opened() {
                return;
            }
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_updater::Builder::new().build())
        .manage(updater::Pending::default())
        .manage(presence::Saved::default())
        .manage(window_state::Normal::default())
        .invoke_handler(tauri::generate_handler![
            updater::update_info,
            updater::update_check,
            updater::update_download,
            updater::update_install,
            backend::restart_app,
            presence::shell_window,
            presence::control_mode,
            presence::attention,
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
            let port = backend::start(&resource_dir, cfg!(debug_assertions), &version);
            // The window is made here rather than from tauri.conf.json ("create":
            // false there), because only here can it be told, before the page's
            // first script runs, which port this launch's backend is on.
            let config = app
                .config()
                .app
                .windows
                .iter()
                .find(|w| w.label == "main")
                .cloned()
                .ok_or("tauri.conf.json has no main window")?;
            let mut builder = WebviewWindowBuilder::from_config(handle, &config)?
                // A link meant for a new window opens in the browser (links.rs);
                // the app's own window never becomes a page it can't leave.
                .on_new_window(|url, _features| {
                    links::open_outside(&url);
                    tauri::webview::NewWindowResponse::Deny
                });
            if let Some(port) = port {
                builder = builder.initialization_script(backend::api_script(port, backend::key()));
            }
            let window = builder.build()?;
            // Where it was left (window_state.rs). The window starts hidden
            // (tauri.conf.json) so it doesn't jump from the centre; this shows it.
            window_state::restore(&window);
            Ok(())
        })
        .on_window_event(|window, event| {
            let webview = window.app_handle().get_webview_window(window.label());
            let panel = window
                .try_state::<presence::Saved>()
                .and_then(|s| s.before_panel());
            match event {
                WindowEvent::Moved(_) | WindowEvent::Resized(_) => {
                    if let Some(w) = &webview {
                        window_state::track(w, panel.is_some());
                    }
                }
                WindowEvent::CloseRequested { api, .. } => {
                    if let Some(w) = &webview {
                        window_state::remember(w, panel);
                    }
                    // Kept until the engine has stopped, out of sight: with its last window the app would end first.
                    api.prevent_close();
                    closing::begin(window.app_handle(), false);
                }
                _ => {}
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
