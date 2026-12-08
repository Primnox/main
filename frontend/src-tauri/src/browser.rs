//! The Code tab's browser: real web views inside the main window, one per tab.
//!
//! The browser pane in the page is an iframe, and most sites refuse to be
//! framed. Here the pane's rectangle is covered by a child webview of the main
//! window instead, which loads any site the way a browser tab does.
//!
//! Each tab of the pane has its own webview, labelled `code-browser-<tab>`, so
//! a tab keeps its page, scroll and history while another is shown. Only the
//! tab the page names is ever visible: every call that shows one hides the
//! rest.
//!
//! The page asks for a view by rectangle (CSS pixels of the main webview, which
//! has no window chrome above it, so they are the window's logical pixels) and
//! moves, hides and closes it as the pane does. A view reports where it
//! navigated with the "code-browser" event and its page title with
//! "code-browser-title", each naming its tab.
//!
//! "Send to chat" takes a picture of a tab's page (browser_capture): the page
//! draws itself into an image with a script the app passes in, then hands the
//! image back by navigating to an address on CAPTURE_HOST, which the view
//! refuses and reports as a "code-browser-capture" event instead. That is the
//! only way back: the page has no IPC, by design (below).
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

/// Labels of the tab views. The bare prefix without a dash was the label of
/// the single view before tabs; it is still closed with the others.
const PREFIX: &str = "code-browser";

/// Where a page hands back a picture of itself (see browser_capture). The
/// `.invalid` top-level domain never resolves, so this address can never load.
const CAPTURE_HOST: &str = "primnox-capture.invalid";

#[derive(Clone, Serialize)]
struct Nav {
    tab: String,
    url: String,
    loading: bool,
}

#[derive(Clone, Serialize)]
struct Title {
    tab: String,
    title: String,
}

/// A picture of a page: `data` is everything after the `#` of the hand-back
/// address (`<id>:<data URL>` or `<id>:error:<message>`, percent-encoded).
#[derive(Clone, Serialize)]
struct Capture {
    tab: String,
    data: String,
}

fn parse(url: &str) -> Result<Url, String> {
    let url = Url::parse(url).map_err(|e| format!("{url} isn't an address: {e}"))?;
    match url.scheme() {
        "http" | "https" => Ok(url),
        other => Err(format!("The browser opens http and https pages, not {other}:.")),
    }
}

/// The webview label of a tab. Tab ids come from the page: short, and only
/// letters, digits, `-` and `_`, which are all valid in a label.
fn label(tab: &str) -> Result<String, String> {
    let ok = !tab.is_empty() && tab.len() <= 32 && tab.chars().all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_');
    if ok {
        Ok(format!("{PREFIX}-{tab}"))
    } else {
        Err(format!("{tab:?} isn't a browser tab id."))
    }
}

fn is_tab_view(label: &str) -> bool {
    label == PREFIX || label.starts_with(&format!("{PREFIX}-"))
}

/// Hide every tab view except `keep`.
fn hide_others(app: &AppHandle, keep: &str) {
    for (label, view) in app.webviews() {
        if label != keep && is_tab_view(&label) {
            let _ = view.hide();
        }
    }
}

/// Show a tab at a rectangle, loading `url`; if its view is already open, move
/// it there and load `url` only when it is a different page. Every other tab's
/// view is hidden.
#[tauri::command]
pub async fn browser_open(app: AppHandle, tab: String, url: String, x: f64, y: f64, width: f64, height: f64) -> Result<(), String> {
    let name = label(&tab)?;
    let target = parse(&url)?;
    hide_others(&app, &name);
    if let Some(view) = app.get_webview(&name) {
        view.set_position(LogicalPosition::new(x, y)).map_err(|e| e.to_string())?;
        view.set_size(LogicalSize::new(width.max(1.0), height.max(1.0))).map_err(|e| e.to_string())?;
        let _ = view.show();
        if view.url().map(|u| u != target).unwrap_or(true) {
            view.navigate(target).map_err(|e| e.to_string())?;
        }
        return Ok(());
    }
    let window = app.get_window("main").ok_or("The main window isn't open.")?;
    let emit_nav = app.clone();
    let emit_load = app.clone();
    let emit_title = app.clone();
    let nav_tab = tab.clone();
    let load_tab = tab.clone();
    let title_tab = tab;
    let builder = WebviewBuilder::new(&name, WebviewUrl::External(target))
        .on_navigation(move |url| {
            if url.host_str() == Some(CAPTURE_HOST) {
                let data = url.fragment().unwrap_or_default().to_string();
                let _ = emit_nav.emit("code-browser-capture", Capture { tab: nav_tab.clone(), data });
                return false;
            }
            let _ = emit_nav.emit("code-browser", Nav { tab: nav_tab.clone(), url: url.to_string(), loading: true });
            // Only web pages: a site that tries to send the view to file:, or
            // to a custom scheme of some other app, is refused.
            matches!(url.scheme(), "http" | "https")
        })
        .on_page_load(move |_view, payload| {
            let _ = emit_load.emit(
                "code-browser",
                Nav {
                    tab: load_tab.clone(),
                    url: payload.url().to_string(),
                    loading: matches!(payload.event(), PageLoadEvent::Started),
                },
            );
        })
        .on_document_title_changed(move |_view, title| {
            let _ = emit_title.emit("code-browser-title", Title { tab: title_tab.clone(), title });
        });
    window
        .add_child(builder, LogicalPosition::new(x, y), LogicalSize::new(width.max(1.0), height.max(1.0)))
        .map_err(|e| e.to_string())?;
    Ok(())
}

/// Follow the pane: the shown tab at a new rectangle, or hidden (a menu or
/// dialog is over it, or the tab has no page yet). Every other tab's view is
/// hidden either way.
#[tauri::command]
pub async fn browser_bounds(app: AppHandle, tab: String, x: f64, y: f64, width: f64, height: f64, visible: bool) -> Result<(), String> {
    let name = label(&tab)?;
    hide_others(&app, &name);
    let Some(view) = app.get_webview(&name) else { return Ok(()) };
    if !visible {
        return view.hide().map_err(|e| e.to_string());
    }
    view.set_position(LogicalPosition::new(x, y)).map_err(|e| e.to_string())?;
    view.set_size(LogicalSize::new(width.max(1.0), height.max(1.0))).map_err(|e| e.to_string())?;
    view.show().map_err(|e| e.to_string())
}

/// Back, forward, reload or stop in one tab, as the page itself does them.
#[tauri::command]
pub async fn browser_go(app: AppHandle, tab: String, action: String) -> Result<(), String> {
    let Some(view) = app.get_webview(&label(&tab)?) else { return Ok(()) };
    let js = match action.as_str() {
        "back" => "history.back()",
        "forward" => "history.forward()",
        "reload" => "location.reload()",
        "stop" => "window.stop()",
        _ => return Err(format!("Unknown browser action {action:?}.")),
    };
    view.eval(js).map_err(|e| e.to_string())
}

/// Run the app's capture script in a tab's page. The script ends by sending
/// the page to CAPTURE_HOST with the picture after the `#`; the answer comes
/// as a "code-browser-capture" event, not from this call.
#[tauri::command]
pub async fn browser_capture(app: AppHandle, tab: String, script: String) -> Result<(), String> {
    let view = app.get_webview(&label(&tab)?).ok_or("That tab has no page to capture.")?;
    view.eval(script).map_err(|e| e.to_string())
}

/// Close one tab's view, or with no tab every one of them.
#[tauri::command]
pub async fn browser_close(app: AppHandle, tab: Option<String>) -> Result<(), String> {
    match tab {
        Some(tab) => {
            if let Some(view) = app.get_webview(&label(&tab)?) {
                view.close().map_err(|e| e.to_string())?;
            }
        }
        None => {
            for (label, view) in app.webviews() {
                if is_tab_view(&label) {
                    let _ = view.close();
                }
            }
        }
    }
    Ok(())
}
