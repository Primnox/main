//! Closing Primnox: the window goes at once, and the engine is stopped behind it.
//!
//! The engine was stopped first, on the thread that draws the window. Asking it to let go of other programs' windows takes
//! up to three and a half seconds when it is busy, and ending the programs under it takes Windows a while too, so a window
//! that somebody had closed stood there, frozen (2026-12-30).
//!
//! Whoever opens Primnox again meanwhile reaches the one that is going (tauri_plugin_single_instance), where nothing would
//! come of it. So that one starts again when it is done.

use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

/// For the page to send what was typed in the last moment (draftStore.ts). It does that by itself when it is taken down,
/// and by then there was no engine to send it to.
const LAST_WORDS: Duration = Duration::from_millis(150);
pub const SAY_IT: &str = "window.dispatchEvent(new Event('primnox:closing'))";

static NOW: Closing = Closing::new();

pub struct Closing {
    begun: AtomicBool,
    again: AtomicBool,
}

impl Closing {
    const fn new() -> Self {
        Self {
            begun: AtomicBool::new(false),
            again: AtomicBool::new(false),
        }
    }

    /// Somebody opened Primnox. True when it is closing, and will start again once it has.
    fn opened(&self) -> bool {
        let closing = self.begun.load(Ordering::SeqCst);
        if closing {
            self.again.store(true, Ordering::SeqCst);
        }
        closing
    }

    /// `hide` at once, then `stop` on a thread of its own, then `leave`, told whether to start again. Only the first time.
    fn run(
        &'static self,
        hide: impl FnOnce(),
        stop: impl FnOnce() + Send + 'static,
        leave: impl FnOnce(bool) + Send + 'static,
    ) {
        if self.begun.swap(true, Ordering::SeqCst) {
            return;
        }
        hide();
        std::thread::spawn(move || {
            std::thread::sleep(LAST_WORDS);
            // Whatever goes wrong there, a Primnox without a window must not stay behind.
            let _ = std::panic::catch_unwind(std::panic::AssertUnwindSafe(stop));
            leave(self.again.load(Ordering::SeqCst));
        });
    }
}

/// See `Closing::opened`.
pub fn opened() -> bool {
    NOW.opened()
}

/// Close Primnox, or with `again` start it anew.
pub fn begin(app: &tauri::AppHandle, again: bool) {
    use tauri::Manager;
    let (window, app) = (app.get_webview_window("main"), app.clone());
    NOW.run(
        || {
            if let Some(w) = window {
                let _ = w.eval(SAY_IT);
                let _ = w.hide();
            }
        },
        crate::backend::stop,
        move |opened| {
            if again || opened {
                app.request_restart();
            } else {
                app.exit(0);
            }
        },
    );
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::mpsc::channel;
    use std::time::Instant;

    #[test]
    fn the_window_goes_before_the_engine_is_stopped() {
        static C: Closing = Closing::new();
        let (tell, told) = channel();
        let (hidden, stopped) = (tell.clone(), tell.clone());
        let began = Instant::now();
        C.run(
            move || hidden.send("hidden").unwrap(),
            move || {
                std::thread::sleep(Duration::from_millis(600));
                stopped.send("stopped").unwrap();
            },
            move |again| tell.send(if again { "again" } else { "gone" }).unwrap(),
        );
        assert!(began.elapsed() < Duration::from_millis(100));
        assert_eq!(told.recv().unwrap(), "hidden");
        // Pressed twice: once is enough.
        C.run(|| panic!("hidden twice"), || (), |_| ());
        assert_eq!(told.recv().unwrap(), "stopped");
        assert_eq!(told.recv().unwrap(), "gone");
    }

    #[test]
    fn opened_again_meanwhile_it_starts_again() {
        static C: Closing = Closing::new();
        assert!(!C.opened()); // open as ever: the window is brought forward
        let (tell, told) = channel();
        C.run(
            || (),
            || std::thread::sleep(Duration::from_millis(200)),
            move |again| tell.send(again).unwrap(),
        );
        assert!(C.opened());
        assert!(told.recv().unwrap());
    }

    #[test]
    fn it_leaves_whatever_goes_wrong() {
        static C: Closing = Closing::new();
        let (tell, told) = channel();
        C.run(
            || (),
            || panic!("no engine"),
            move |again| tell.send(again).unwrap(),
        );
        assert!(!told.recv().unwrap());
    }
}
