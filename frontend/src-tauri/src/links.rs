//! Links that ask for a new window open in the person's own browser.
//!
//! With no handler of its own, the shell turns every new-window request down
//! without a word (wry sets it handled), so `<a target="_blank">` did nothing
//! and `window.open` returned null. Admin's Docs button then fell back to
//! loading the docs in the app's own window, which has no title bar or back
//! button: there was no way back short of Alt+F4 (reported 2026-12-20).
//!
//! Only web and mail addresses leave the app. Anything else a page asks to
//! open (a file path, a custom scheme, about:blank) is turned down, so a page
//! inside the window can't use this to start a program.

use tauri::Url;

/// Whether a new-window request for `url` is handed to the system browser.
pub fn opens_outside(url: &Url) -> bool {
    matches!(url.scheme(), "http" | "https" | "mailto")
}

/// Hands `url` to the system's default handler, off the window's thread:
/// starting a browser can take a moment, and the request waits on this.
pub fn open_outside(url: &Url) {
    if !opens_outside(url) {
        return;
    }
    let address = url.to_string();
    std::thread::spawn(move || open(&address));
}

#[cfg(windows)]
fn open(address: &str) {
    use windows_sys::Win32::UI::Shell::ShellExecuteW;
    use windows_sys::Win32::UI::WindowsAndMessaging::SW_SHOWNORMAL;
    // ShellExecute, not `cmd /c start`: cmd would read the & in a query
    // string as the start of another command.
    let wide = |s: &str| {
        s.encode_utf16()
            .chain(std::iter::once(0))
            .collect::<Vec<u16>>()
    };
    let (verb, file) = (wide("open"), wide(address));
    unsafe {
        ShellExecuteW(
            std::ptr::null_mut(),
            verb.as_ptr(),
            file.as_ptr(),
            std::ptr::null(),
            std::ptr::null(),
            SW_SHOWNORMAL,
        );
    }
}

#[cfg(target_os = "macos")]
fn open(address: &str) {
    let _ = std::process::Command::new("open").arg(address).spawn();
}

#[cfg(all(unix, not(target_os = "macos")))]
fn open(address: &str) {
    let _ = std::process::Command::new("xdg-open").arg(address).spawn();
}

#[cfg(test)]
mod tests {
    use super::*;

    fn url(s: &str) -> Url {
        s.parse().unwrap()
    }

    #[test]
    fn web_and_mail_addresses_leave_the_app() {
        assert!(opens_outside(&url(
            "https://main-2ubb.onrender.com/docs/?t=abc&x=1"
        )));
        assert!(opens_outside(&url("http://127.0.0.1:5273/")));
        assert!(opens_outside(&url("mailto:someone@example.com")));
    }

    #[test]
    fn nothing_else_does() {
        assert!(!opens_outside(&url("about:blank")));
        assert!(!opens_outside(&url("file:///C:/Windows/System32/calc.exe")));
        assert!(!opens_outside(&url("ms-settings:privacy")));
        assert!(!opens_outside(&url("javascript:alert(1)")));
    }
}
