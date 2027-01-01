//! The window opens where it was left (tracker 5.4): same size, same place,
//! maximised if it was.
//!
//! Not tauri-plugin-window-state: that keeps the geometry from every move and
//! resize, and the computer-use panel (presence.rs) moves and shrinks the
//! window, so quitting during a control session reopened Primnox as a 400px
//! panel in a corner. Here the geometry is written once, on close, and while
//! the panel is up it is the geometry from before the panel.
//!
//! Edge cases, each handled in `place` or `remember`:
//! - the monitor it was on is gone (a laptop off its dock): centred on the
//!   first screen instead of opening out of sight;
//! - bigger than the screen it lands on: shrunk to fit;
//! - minimised when closed: Windows parks minimised windows at (-32000,
//!   -32000); the last normal geometry is kept instead;
//! - maximised when closed: reopens maximised, and un-maximising goes back to
//!   the size it had before;
//! - a missing, unreadable or nonsense file: the default window.

use std::path::PathBuf;
use std::sync::Mutex;

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager, PhysicalPosition, PhysicalSize, WebviewWindow};

const FILE: &str = "window.json";
/// Smallest window worth restoring; below this it's a mistake, not a choice.
const MIN_W: u32 = 480;
const MIN_H: u32 = 360;
/// How much of the title bar must be on a screen to count as reachable.
const GRAB_W: i32 = 120;
const GRAB_H: i32 = 40;

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Rect {
    pub x: i32,
    pub y: i32,
    pub w: u32,
    pub h: u32,
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Stored {
    pub rect: Rect,
    pub maximized: bool,
}

/// The last normal (not minimised, not maximised, not the panel) geometry.
#[derive(Default)]
pub struct Normal(pub Mutex<Option<Rect>>);

/// Where a stored rectangle should open, given the screens there are now.
/// None means "use the default window".
pub fn place(saved: Rect, screens: &[Rect]) -> Option<Rect> {
    if saved.w < MIN_W || saved.h < MIN_H || screens.is_empty() {
        return None;
    }
    // The screen holding most of the title bar's grab area, if any does.
    let reach = |s: &Rect| {
        let left = saved.x.max(s.x);
        let right = (saved.x + saved.w as i32).min(s.x + s.w as i32);
        let top = saved.y.max(s.y);
        let bottom = (saved.y + GRAB_H).min(s.y + s.h as i32);
        (right - left).max(0) as i64 * (bottom - top).max(0) as i64
    };
    let best = screens.iter().max_by_key(|s| reach(s)).copied().unwrap();
    let on_screen = reach(&best) >= GRAB_W as i64 * (GRAB_H as i64 / 2);
    let screen = if on_screen { best } else { screens[0] };
    let w = saved.w.min(screen.w);
    let h = saved.h.min(screen.h);
    if !on_screen {
        return Some(Rect {
            x: screen.x + (screen.w - w) as i32 / 2,
            y: screen.y + (screen.h - h) as i32 / 2,
            w,
            h,
        });
    }
    // Keep it inside the screen it is on: shrunk first, then nudged in.
    let x = saved.x.clamp(screen.x, screen.x + (screen.w - w) as i32);
    let y = saved.y.clamp(screen.y, screen.y + (screen.h - h) as i32);
    Some(Rect { x, y, w, h })
}

fn path(app: &AppHandle) -> Option<PathBuf> {
    app.path().app_config_dir().ok().map(|d| d.join(FILE))
}

pub fn read(app: &AppHandle) -> Option<Stored> {
    let text = std::fs::read_to_string(path(app)?).ok()?;
    serde_json::from_str(&text).ok()
}

fn write(app: &AppHandle, stored: &Stored) {
    let Some(p) = path(app) else { return };
    if let Some(dir) = p.parent() {
        let _ = std::fs::create_dir_all(dir);
    }
    // Written beside and renamed over, so a crash mid-write can't leave half
    // a file (which would only cost the default window, but still).
    let tmp = p.with_extension("json.tmp");
    if let Ok(text) = serde_json::to_string(stored) {
        if std::fs::write(&tmp, text).is_ok() {
            let _ = std::fs::rename(&tmp, &p);
        }
    }
}

fn screens(window: &WebviewWindow) -> Vec<Rect> {
    window
        .available_monitors()
        .unwrap_or_default()
        .iter()
        .map(|m| {
            let (p, s) = (m.position(), m.size());
            Rect {
                x: p.x,
                y: p.y,
                w: s.width,
                h: s.height,
            }
        })
        .collect()
}

/// At start: put the window where it was, and with `show` bring it up.
pub fn restore(window: &WebviewWindow, show: bool) {
    if let Some(stored) = read(window.app_handle()) {
        if let Some(r) = place(stored.rect, &screens(window)) {
            let _ = window.set_size(PhysicalSize::new(r.w, r.h));
            let _ = window.set_position(PhysicalPosition::new(r.x, r.y));
            if let Some(n) = window.try_state::<Normal>() {
                if let Ok(mut slot) = n.0.lock() {
                    *slot = Some(r);
                }
            }
            if stored.maximized {
                let _ = window.maximize();
            }
        }
    }
    if show {
        let _ = window.show();
    }
}

/// On every move and resize: keep the geometry if it is a normal one.
pub fn track(window: &WebviewWindow, in_panel: bool) {
    if in_panel || window.is_minimized().unwrap_or(false) || window.is_maximized().unwrap_or(false)
    {
        return;
    }
    let (Ok(p), Ok(s)) = (window.outer_position(), window.outer_size()) else {
        return;
    };
    if let Some(n) = window.try_state::<Normal>() {
        if let Ok(mut slot) = n.0.lock() {
            *slot = Some(Rect {
                x: p.x,
                y: p.y,
                w: s.width,
                h: s.height,
            });
        }
    }
}

/// On close. `panel` is the geometry from before the computer-use panel, if
/// the panel is up.
pub fn remember(window: &WebviewWindow, panel: Option<(Rect, bool)>) {
    let stored = if let Some((rect, maximized)) = panel {
        Stored { rect, maximized }
    } else {
        let normal = window
            .try_state::<Normal>()
            .and_then(|n| n.0.lock().ok().and_then(|s| *s));
        let Some(rect) = normal else { return };
        Stored {
            rect,
            maximized: window.is_maximized().unwrap_or(false),
        }
    };
    write(window.app_handle(), &stored);
}

#[cfg(test)]
mod tests {
    use super::*;

    const LAPTOP: Rect = Rect {
        x: 0,
        y: 0,
        w: 1920,
        h: 1080,
    };
    const RIGHT: Rect = Rect {
        x: 1920,
        y: 0,
        w: 2560,
        h: 1440,
    };

    #[test]
    fn a_window_on_screen_opens_where_it_was() {
        let r = Rect {
            x: 200,
            y: 100,
            w: 1280,
            h: 800,
        };
        assert_eq!(place(r, &[LAPTOP]), Some(r));
    }

    #[test]
    fn on_the_second_screen_it_stays_there() {
        let r = Rect {
            x: 2200,
            y: 300,
            w: 1400,
            h: 900,
        };
        assert_eq!(place(r, &[LAPTOP, RIGHT]), Some(r));
    }

    #[test]
    fn the_screen_it_was_on_is_gone_so_it_is_centred_on_the_first() {
        let r = Rect {
            x: 2200,
            y: 300,
            w: 1400,
            h: 900,
        };
        assert_eq!(
            place(r, &[LAPTOP]),
            Some(Rect {
                x: 260,
                y: 90,
                w: 1400,
                h: 900
            })
        );
    }

    #[test]
    fn bigger_than_the_screen_is_shrunk_to_fit_and_kept_inside() {
        let r = Rect {
            x: 100,
            y: 50,
            w: 2560,
            h: 1440,
        };
        assert_eq!(
            place(r, &[LAPTOP]),
            Some(Rect {
                x: 0,
                y: 0,
                w: 1920,
                h: 1080
            })
        );
    }

    #[test]
    fn half_off_the_edge_is_nudged_back_in() {
        let r = Rect {
            x: 1500,
            y: 600,
            w: 1000,
            h: 700,
        };
        assert_eq!(
            place(r, &[LAPTOP]),
            Some(Rect {
                x: 920,
                y: 380,
                w: 1000,
                h: 700
            })
        );
    }

    #[test]
    fn the_minimised_parking_spot_is_never_restored() {
        let r = Rect {
            x: -32000,
            y: -32000,
            w: 1280,
            h: 800,
        };
        let placed = place(r, &[LAPTOP]).unwrap();
        assert!(placed.x >= 0 && placed.y >= 0);
    }

    #[test]
    fn a_title_bar_above_the_screen_is_unreachable_and_recentred() {
        let r = Rect {
            x: 300,
            y: -500,
            w: 1280,
            h: 800,
        };
        assert_eq!(
            place(r, &[LAPTOP]),
            Some(Rect {
                x: 320,
                y: 140,
                w: 1280,
                h: 800
            })
        );
    }

    #[test]
    fn tiny_or_no_screens_mean_the_default_window() {
        assert_eq!(
            place(
                Rect {
                    x: 0,
                    y: 0,
                    w: 400,
                    h: 640
                },
                &[LAPTOP]
            ),
            None
        ); // the panel's size
        assert_eq!(
            place(
                Rect {
                    x: 0,
                    y: 0,
                    w: 1280,
                    h: 800
                },
                &[]
            ),
            None
        );
    }

    #[test]
    fn a_screen_left_of_the_main_one_works() {
        let left = Rect {
            x: -1920,
            y: 0,
            w: 1920,
            h: 1080,
        };
        let r = Rect {
            x: -1700,
            y: 100,
            w: 1280,
            h: 800,
        };
        assert_eq!(place(r, &[LAPTOP, left]), Some(r));
    }

    #[test]
    fn nonsense_in_the_file_is_not_a_crash() {
        assert!(serde_json::from_str::<Stored>("{\"rect\":{\"x\":1}}").is_err());
        assert!(serde_json::from_str::<Stored>("not json").is_err());
        assert!(serde_json::from_str::<Stored>(
            "{\"rect\":{\"x\":1,\"y\":2,\"w\":-5,\"h\":3},\"maximized\":false}"
        )
        .is_err());
    }
}
