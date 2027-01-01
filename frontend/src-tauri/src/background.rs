//! Primnox goes on without its window.
//!
//! Closing the window ended everything: a reminder for ten o'clock, a schedule, a Code session an hour into its work, and
//! what a phone was watching through remote control. Now the window can go and the rest stays, with an icon by the clock to
//! open it again or to quit.
//!
//! The first time the window is closed the person is asked (frontend/src/app/CloseChoice.tsx), once, because a program that
//! stays without saying so is one that won't go away. Until they have answered, pressing × again quits, so that a page that
//! hangs can't keep the window open either. Their answer is kept beside the window's own place (background.json).
//!
//! On Windows only. A Mac has the Dock for this, and an icon by the clock on Linux needs a library not everybody has; there
//! × quits, as it did.
//!
//! Opening with Windows is the entry Primnox Setup makes (windows/hooks.nsh, /AUTOSTART) under the same name, which the
//! uninstaller takes away. One made here starts out of sight.

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager, WebviewWindow};

const FILE: &str = "background.json";
/// Told to the page when the window is closed and nobody has said yet what that means.
pub const ASK: &str = "window.dispatchEvent(new Event('primnox:close-asked'))";
/// On the command line of a start nobody is looking at.
pub const QUIETLY: &str = "--background";

#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct Kept {
    /// Goes on when the window is closed. None: never asked.
    #[serde(default)]
    pub keep: Option<bool>,
}

#[derive(Debug, PartialEq)]
pub enum Close {
    /// The window goes, Primnox doesn't.
    Hide,
    Ask,
    Quit,
}

/// The question is on the screen.
static ASKED: AtomicBool = AtomicBool::new(false);

/// What closing the window means. `asked`: it was pressed before, and no answer came.
pub fn on_close(can: bool, keep: Option<bool>, asked: bool) -> Close {
    match (can, keep) {
        (false, _) | (_, Some(false)) => Close::Quit,
        (_, Some(true)) => Close::Hide,
        (_, None) if asked => Close::Quit,
        _ => Close::Ask,
    }
}

pub const fn can() -> bool {
    cfg!(windows)
}

fn path(app: &AppHandle) -> Option<PathBuf> {
    app.path().app_config_dir().ok().map(|d| d.join(FILE))
}

pub fn read(app: &AppHandle) -> Kept {
    path(app)
        .and_then(|p| std::fs::read_to_string(p).ok())
        .and_then(|t| serde_json::from_str(&t).ok())
        .unwrap_or_default()
}

fn write(app: &AppHandle, kept: &Kept) -> Result<(), String> {
    let p = path(app).ok_or("There is no folder to keep this in.")?;
    if let Some(dir) = p.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    let text = serde_json::to_string(kept).map_err(|e| e.to_string())?;
    std::fs::write(p, text).map_err(|_| "That couldn’t be saved. Is the disk full?".to_string())
}

/// The window was asked to close. True when it is taken care of here.
pub fn closed(window: &WebviewWindow) -> bool {
    let app = window.app_handle();
    match on_close(can(), read(app).keep, ASKED.swap(true, Ordering::SeqCst)) {
        Close::Quit => false,
        Close::Hide => {
            ASKED.store(false, Ordering::SeqCst);
            let _ = window.hide();
            true
        }
        Close::Ask => window.eval(ASK).is_ok(),
    }
}

/// Bring the window back, from wherever it is.
pub fn open(app: &AppHandle) {
    if let Some(w) = app.get_webview_window("main") {
        let _ = w.unminimize();
        let _ = w.show();
        let _ = w.set_focus();
    }
}

/// Somebody has come to the window by the button `in_the_taskbar` gave it. The library around it was not told that it is
/// there, and for one it takes as hidden × and Maximise do nothing. For any other window this changes nothing.
pub fn seen(window: &WebviewWindow) {
    if window.is_visible().unwrap_or(false) {
        let _ = window.show();
    }
}

/// A hidden window has no button in the taskbar to light up. It gets one, without coming to the front.
pub fn in_the_taskbar(window: &WebviewWindow) {
    if window.is_visible().unwrap_or(true) {
        return;
    }
    #[cfg(windows)]
    if let Ok(hwnd) = window.hwnd() {
        use windows_sys::Win32::UI::WindowsAndMessaging::{ShowWindow, SW_SHOWMINNOACTIVE};
        // SAFETY: a window of this process, and a call that only shows it.
        unsafe { ShowWindow(hwnd.0 as _, SW_SHOWMINNOACTIVE) };
    }
}

pub fn quietly(args: &[String]) -> bool {
    args.iter().any(|a| a == QUIETLY)
}

pub fn started_quietly() -> bool {
    can() && quietly(&std::env::args().collect::<Vec<_>>())
}

/// The icon by the clock. There only while closing the window leaves Primnox running: for anybody else it has no use.
#[cfg(windows)]
pub fn icon(app: &AppHandle, show: bool) -> tauri::Result<()> {
    use tauri::menu::{Menu, MenuItem};
    use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
    if let Some(there) = app.tray_by_id("main") {
        return there.set_visible(show);
    }
    if !show {
        return Ok(());
    }
    let menu = Menu::with_items(
        app,
        &[
            &MenuItem::with_id(app, "open", "Open Primnox", true, None::<&str>)?,
            &MenuItem::with_id(app, "quit", "Quit Primnox", true, None::<&str>)?,
        ],
    )?;
    let mut made = TrayIconBuilder::with_id("main")
        .tooltip("Primnox")
        .menu(&menu)
        .show_menu_on_left_click(false)
        .on_menu_event(|app, e| match e.id().as_ref() {
            "open" => open(app),
            "quit" => crate::closing::begin(app, false),
            _ => (),
        })
        .on_tray_icon_event(|tray, e| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = e
            {
                open(tray.app_handle());
            }
        });
    if let Some(image) = app.default_window_icon() {
        made = made.icon(image.clone());
    }
    made.build(app).map(|_| ())
}

#[cfg(not(windows))]
pub fn icon(_app: &AppHandle, _show: bool) -> tauri::Result<()> {
    Ok(())
}

// ── opening with Windows ───────────────────────────────────────────────────

/// What the entry says: this program, and out of sight where closing it leaves it running as well.
pub fn entry(program: &str, quietly: bool) -> String {
    if quietly {
        format!("\"{program}\" {QUIETLY}")
    } else {
        format!("\"{program}\"")
    }
}

#[cfg(windows)]
mod with_windows {
    use windows_sys::Win32::Foundation::ERROR_SUCCESS;
    use windows_sys::Win32::System::Registry::{
        RegDeleteKeyValueW, RegGetValueW, RegSetKeyValueW, HKEY_CURRENT_USER, REG_SZ, RRF_RT_REG_SZ,
    };

    const RUN: &str = "Software\\Microsoft\\Windows\\CurrentVersion\\Run";
    const NAME: &str = "Primnox";

    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().chain([0]).collect()
    }

    pub fn on() -> bool {
        let (run, name) = (wide(RUN), wide(NAME));
        // SAFETY: both strings end in a zero and outlive the call; nothing is written anywhere.
        unsafe {
            RegGetValueW(
                HKEY_CURRENT_USER,
                run.as_ptr(),
                name.as_ptr(),
                RRF_RT_REG_SZ,
                std::ptr::null_mut(),
                std::ptr::null_mut(),
                std::ptr::null_mut(),
            ) == ERROR_SUCCESS
        }
    }

    pub fn set(to: Option<&str>) -> bool {
        let (run, name) = (wide(RUN), wide(NAME));
        // SAFETY: as above; the length is that of the value, in bytes, with its zero.
        unsafe {
            match to {
                Some(value) => {
                    let v = wide(value);
                    RegSetKeyValueW(
                        HKEY_CURRENT_USER,
                        run.as_ptr(),
                        name.as_ptr(),
                        REG_SZ,
                        v.as_ptr().cast(),
                        (v.len() * 2) as u32,
                    ) == ERROR_SUCCESS
                }
                None => {
                    RegDeleteKeyValueW(HKEY_CURRENT_USER, run.as_ptr(), name.as_ptr());
                    !on()
                }
            }
        }
    }
}

#[cfg(not(windows))]
mod with_windows {
    pub fn on() -> bool {
        false
    }
    pub fn set(_to: Option<&str>) -> bool {
        false
    }
}

fn set_entry(on: bool, quietly: bool) -> Result<(), String> {
    let program = std::env::current_exe().map_err(|e| e.to_string())?;
    let text = entry(&program.to_string_lossy(), quietly);
    if with_windows::set(on.then_some(text.as_str())) {
        Ok(())
    } else {
        Err("Windows didn’t let Primnox change that. Task Manager, under Startup apps, has the same switch.".into())
    }
}

// ── for the page ───────────────────────────────────────────────────────────

#[derive(Serialize)]
#[serde(rename_all = "camelCase")]
pub struct Info {
    can: bool,
    keep: bool,
    with_windows: bool,
}

fn info(app: &AppHandle) -> Info {
    Info {
        can: can(),
        keep: read(app).keep == Some(true),
        with_windows: with_windows::on(),
    }
}

#[tauri::command]
pub fn background_info(app: AppHandle) -> Info {
    info(&app)
}

fn keep_from_now(app: &AppHandle, keep: bool) -> Result<(), String> {
    write(app, &Kept { keep: Some(keep) })?;
    icon(app, keep).map_err(|e| e.to_string())?;
    // An entry that is there goes along: started out of sight by somebody who quits with × it could only be found by its icon.
    if with_windows::on() {
        set_entry(true, keep)?;
    }
    Ok(())
}

/// Settings › General.
#[tauri::command]
pub fn background_set(
    app: AppHandle,
    keep: Option<bool>,
    with_windows: Option<bool>,
) -> Result<Info, String> {
    if let Some(keep) = keep {
        keep_from_now(&app, keep)?;
    }
    if let Some(on) = with_windows {
        set_entry(on, read(&app).keep == Some(true))?;
    }
    Ok(info(&app))
}

/// The answer to the question × asked: None when they only sent the question away.
#[tauri::command]
pub fn background_answer(app: AppHandle, keep: Option<bool>) -> Result<(), String> {
    ASKED.store(false, Ordering::SeqCst);
    let Some(keep) = keep else { return Ok(()) };
    let kept = keep_from_now(&app, keep);
    if keep {
        kept?; // not hidden where there is no icon to open it by
        if let Some(w) = app.get_webview_window("main") {
            let _ = w.hide();
        }
    } else {
        crate::closing::begin(&app, false);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn closing_asks_once_and_then_does_what_was_said() {
        assert_eq!(on_close(true, None, false), Close::Ask);
        assert_eq!(on_close(true, Some(true), false), Close::Hide);
        assert_eq!(on_close(true, Some(false), false), Close::Quit);
    }

    #[test]
    fn pressed_again_without_an_answer_it_quits() {
        assert_eq!(on_close(true, None, true), Close::Quit);
        // Said before, it holds however often it is pressed.
        assert_eq!(on_close(true, Some(true), true), Close::Hide);
    }

    #[test]
    fn where_there_is_no_icon_it_quits_as_ever() {
        for keep in [None, Some(true), Some(false)] {
            assert_eq!(on_close(false, keep, false), Close::Quit);
        }
    }

    #[test]
    fn a_file_that_can_t_be_read_is_nobody_asked() {
        for text in ["{}", "{\"keep\":null}"] {
            assert_eq!(serde_json::from_str::<Kept>(text).unwrap(), Kept::default());
        }
        assert!(
            serde_json::from_str::<Kept>("{\"keep\":true}")
                .unwrap()
                .keep
                == Some(true)
        );
    }

    #[test]
    fn the_entry_names_the_program_in_quotes() {
        assert_eq!(
            entry("C:\\Program Files\\Primnox\\Primnox.exe", false),
            "\"C:\\Program Files\\Primnox\\Primnox.exe\""
        );
        assert!(entry("C:\\P\\Primnox.exe", true).ends_with("\" --background"));
        assert!(quietly(&["Primnox.exe".into(), QUIETLY.into()]));
        assert!(!quietly(&["Primnox.exe".into()]));
    }
}
