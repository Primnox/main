//! Quick ask: Ctrl+Shift+Space from anywhere brings Primnox forward with a new
//! chat and the cursor in the composer, the way ChatGPT's and Claude's desktop
//! apps answer a shortcut.
//!
//! The window does the rest: it hears `pnx-quick-ask` (frontend
//! src/app/App.tsx) and opens a new chat. If another app already owns the
//! shortcut, registering fails; that is logged and Primnox starts as usual,
//! because a missing shortcut is not a reason to refuse to open.

use tauri::{AppHandle, Manager, Runtime};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};

fn shortcut() -> Shortcut {
    Shortcut::new(Some(Modifiers::CONTROL | Modifiers::SHIFT), Code::Space)
}

pub fn plugin<R: Runtime>() -> tauri::plugin::TauriPlugin<R> {
    tauri_plugin_global_shortcut::Builder::new()
        .with_handler(|app, pressed, event| {
            if event.state() == ShortcutState::Pressed && pressed == &shortcut() {
                open(app);
            }
        })
        .build()
}

pub fn register<R: Runtime>(app: &AppHandle<R>) {
    if let Err(err) = app.global_shortcut().register(shortcut()) {
        eprintln!("[quick-ask] Ctrl+Shift+Space is not available ({err}); Primnox starts without it");
    }
}

fn open<R: Runtime>(app: &AppHandle<R>) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.unminimize();
        let _ = window.show();
        let _ = window.set_focus();
        let _ = window.eval("window.dispatchEvent(new CustomEvent('pnx-quick-ask'))");
    }
}
