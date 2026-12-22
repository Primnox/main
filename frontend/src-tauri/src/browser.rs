//! The Code tab's browser: a real web view inside the main window.
//!
//! The browser pane in the page is an iframe, and most sites refuse to be
//! framed. Here the pane's rectangle is covered by a child webview of the main
//! window instead, which loads any site the way a browser tab does.
//!
//! The page asks for it by rectangle (CSS pixels of the main webview, which
//! has no window chrome above it, so they are the window's logical pixels) and
//! moves, hides and closes it as the pane does. The webview reports where it
//! navigated with the "code-browser" event.
//!
//! The commands are async on purpose: a synchronous command runs on the main
//! thread, and creating a webview there deadlocks on Windows (the view stayed
//! on about:blank and the call never returned).
//!
//! What it loads is never the app: it gets no capability (capabilities/
//! default.json names the "main" webview only, and a remote origin is denied
//! the IPC bridge unless a capability lists it), so a page in it cannot call
//! any command of ours.

use serde::Serialize;
use tauri::{
    webview::{PageLoadEvent, WebviewBuilder},
    AppHandle, Emitter, LogicalPosition, LogicalSize, Manager, Url, WebviewUrl,
};

const LABEL: &str = "code-browser";

#[derive(Clone, Serialize)]
struct Nav {
    url: String,
    loading: bool,
}

fn parse(url: &str) -> Result<Url, String> {
    let url = Url::parse(url).map_err(|e| format!("{url} isn't an address: {e}"))?;
    match url.scheme() {
        "http" | "https" => Ok(url),
        other => Err(format!(
            "The browser opens http and https pages, not {other}:."
        )),
    }
}

/// Show the browser at a rectangle, loading `url`; if it is already open, move
/// it there and load `url` only when it is a different page.
#[tauri::command]
pub async fn browser_open(
    app: AppHandle,
    url: String,
    x: f64,
    y: f64,
    width: f64,
    height: f64,
) -> Result<(), String> {
    let target = parse(&url)?;
    if let Some(view) = app.get_webview(LABEL) {
        view.set_position(LogicalPosition::new(x, y))
            .map_err(|e| e.to_string())?;
        view.set_size(LogicalSize::new(width.max(1.0), height.max(1.0)))
            .map_err(|e| e.to_string())?;
        let _ = view.show();
        if view.url().map(|u| u != target).unwrap_or(true) {
            view.navigate(target).map_err(|e| e.to_string())?;
        }
        return Ok(());
    }
    let window = app
        .get_window("main")
        .ok_or("The main window isn't open.")?;
    let emit_nav = app.clone();
    let emit_load = app.clone();
    let builder = WebviewBuilder::new(LABEL, WebviewUrl::External(target))
        .on_navigation(move |url| {
            let _ = emit_nav.emit(
                "code-browser",
                Nav {
                    url: url.to_string(),
                    loading: true,
                },
            );
            // Only web pages: a site that tries to send the view to file:, or
            // to a custom scheme of some other app, is refused.
            matches!(url.scheme(), "http" | "https")
        })
        .on_page_load(move |_view, payload| {
            let _ = emit_load.emit(
                "code-browser",
                Nav {
                    url: payload.url().to_string(),
                    loading: matches!(payload.event(), PageLoadEvent::Started),
                },
            );
        });
    window
        .add_child(
            builder,
            LogicalPosition::new(x, y),
            LogicalSize::new(width.max(1.0), height.max(1.0)),
        )
        .map_err(|e| e.to_string())?;
    Ok(())
}

/// Follow the pane: a new rectangle, or hidden (a menu or dialog is over it).
#[tauri::command]
pub async fn browser_bounds(
    app: AppHandle,
    x: f64,
    y: f64,
    width: f64,
    height: f64,
    visible: bool,
) -> Result<(), String> {
    let Some(view) = app.get_webview(LABEL) else {
        return Ok(());
    };
    if !visible {
        return view.hide().map_err(|e| e.to_string());
    }
    view.set_position(LogicalPosition::new(x, y))
        .map_err(|e| e.to_string())?;
    view.set_size(LogicalSize::new(width.max(1.0), height.max(1.0)))
        .map_err(|e| e.to_string())?;
    view.show().map_err(|e| e.to_string())
}

/// Back, forward or reload, as the page's own history does them.
#[tauri::command]
pub async fn browser_go(app: AppHandle, action: String) -> Result<(), String> {
    let Some(view) = app.get_webview(LABEL) else {
        return Ok(());
    };
    let js = match action.as_str() {
        "back" => "history.back()",
        "forward" => "history.forward()",
        "reload" => "location.reload()",
        _ => return Err(format!("Unknown browser action {action:?}.")),
    };
    view.eval(js).map_err(|e| e.to_string())
}

#[tauri::command]
pub async fn browser_close(app: AppHandle) -> Result<(), String> {
    if let Some(view) = app.get_webview(LABEL) {
        view.close().map_err(|e| e.to_string())?;
    }
    Ok(())
}
