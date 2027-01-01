//! The window while Primnox controls another one.
//!
//! The React side turns this on when a control session starts and off when
//! the last one ends (`useControlMode`). While it is on, the window is a
//! compact panel that stays on top, in the corner of the target's screen that
//! covers the target least, so the user watches each step land in the
//! application behind it and can stop or correct it without looking for
//! Primnox. Spec: .planning/specs/agent-presence-panel.md.
//!
//! The target's rectangle is read here rather than taken from the backend:
//! this process is per-monitor DPI aware and the backend's coordinates may
//! not be, and the corner is chosen in this window's own physical pixels.

use std::sync::Mutex;

use tauri::{PhysicalPosition, PhysicalSize, State, WebviewWindow};

/// The panel's size in logical pixels: wide enough for a step line and the
/// composer, tall enough for a dozen steps.
const PANEL_W: f64 = 400.0;
const PANEL_H: f64 = 640.0;
/// Room for the window's name, Stop, a few steps and the line to type in.
const PANEL_LEAST: f64 = 400.0;
/// And never more than this much of the screen's height: on a small laptop it hid most of what
/// it is there to show.
const PANEL_MOST: f64 = 0.6;
/// Gap between the panel and the screen's edge. `computer/presence.py` keeps
/// the same one when it moves the panel out of a gesture's way.
const MARGIN: f64 = 16.0;

/// Where the window was before it became the panel, to put it back exactly.
struct Geometry {
    position: PhysicalPosition<i32>,
    size: PhysicalSize<u32>,
    maximized: bool,
}

#[derive(Default)]
pub struct Saved(Mutex<Option<Geometry>>);

impl Saved {
    /// While the panel is up: the window's geometry from before it, which is
    /// what a restart should bring back (window_state.rs).
    pub fn before_panel(&self) -> Option<(crate::window_state::Rect, bool)> {
        let slot = self.0.lock().ok()?;
        slot.as_ref().map(|g| {
            (
                crate::window_state::Rect {
                    x: g.position.x,
                    y: g.position.y,
                    w: g.size.width,
                    h: g.size.height,
                },
                g.maximized,
            )
        })
    }
}

fn fail(e: impl std::fmt::Display) -> String {
    e.to_string()
}

/// The main window's HWND, so the backend can hand the foreground back to it
/// after an action that had to take it (`POST /computer/shell`).
#[tauri::command]
pub fn shell_window(window: WebviewWindow) -> Result<i64, String> {
    #[cfg(windows)]
    {
        let hwnd = window.hwnd().map_err(fail)?;
        Ok(hwnd.0 as isize as i64)
    }
    #[cfg(not(windows))]
    {
        let _ = window;
        Err("Only the Windows build controls other windows.".into())
    }
}

#[cfg(windows)]
fn rect_of(hwnd: i64) -> Option<(i32, i32, i32, i32)> {
    use windows_sys::Win32::Foundation::RECT;
    use windows_sys::Win32::UI::WindowsAndMessaging::{GetWindowRect, IsWindow};
    let handle = hwnd as isize as windows_sys::Win32::Foundation::HWND;
    let mut rect = RECT {
        left: 0,
        top: 0,
        right: 0,
        bottom: 0,
    };
    // SAFETY: plain reads of a window handle the backend just named; both
    // calls fail cleanly on a handle that is no longer a window.
    unsafe {
        if IsWindow(handle) == 0 || GetWindowRect(handle, &mut rect) == 0 {
            return None;
        }
    }
    Some((rect.left, rect.top, rect.right, rect.bottom))
}

#[cfg(not(windows))]
fn rect_of(_hwnd: i64) -> Option<(i32, i32, i32, i32)> {
    None
}

fn overlap(a: (i32, i32, i32, i32), b: (i32, i32, i32, i32)) -> i64 {
    let w = (a.2.min(b.2) - a.0.max(b.0)).max(0) as i64;
    let h = (a.3.min(b.3) - a.1.max(b.1)).max(0) as i64;
    w * h
}

/// The taskbar button lights up until the window is looked at: a reminder from the calendar, while something
/// else is in front (frontend/src/lib/callOver.ts). Nothing is brought forward, so no typing goes astray.
#[tauri::command]
pub fn attention(window: WebviewWindow) -> Result<(), String> {
    crate::background::in_the_taskbar(&window);
    window
        .request_user_attention(Some(tauri::UserAttentionType::Informational))
        .map_err(fail)
}

/// Into the panel, or back out of it.
///
/// `target` is the HWND of the window under control, when there is one; the
/// panel goes on its screen, in the corner that hides the least of it, and
/// bottom-right when nothing tells the corners apart.
#[tauri::command]
pub fn control_mode(
    window: WebviewWindow,
    saved: State<'_, Saved>,
    on: bool,
    target: Option<i64>,
) -> Result<(), String> {
    if !on {
        let geometry = saved.0.lock().map_err(fail)?.take();
        window.set_always_on_top(false).map_err(fail)?;
        if let Some(g) = geometry {
            window.set_size(g.size).map_err(fail)?;
            window.set_position(g.position).map_err(fail)?;
            if g.maximized {
                window.maximize().map_err(fail)?;
            }
        }
        return Ok(());
    }

    // Out of the taskbar first: a minimised window reports the parking spot
    // Windows keeps it at (-32000, -32000), and putting it back there at the
    // end hid the answer the user was waiting for.
    if window.is_minimized().unwrap_or(false) {
        window.unminimize().map_err(fail)?;
    }
    {
        let mut slot = saved.0.lock().map_err(fail)?;
        // Entered twice (a second window taken over before the first was let
        // go): the geometry to go back to is still the one from before both.
        if slot.is_none() {
            let maximized = window.is_maximized().unwrap_or(false);
            if maximized {
                window.unmaximize().map_err(fail)?;
            }
            *slot = Some(Geometry {
                position: window.outer_position().map_err(fail)?,
                size: window.outer_size().map_err(fail)?,
                maximized,
            });
        }
    }
    if window.is_maximized().unwrap_or(false) {
        window.unmaximize().map_err(fail)?;
    }
    window.set_always_on_top(true).map_err(fail)?;

    let target_rect = target.and_then(rect_of);
    let monitor = match target_rect {
        Some((l, t, r, b)) => window
            .monitor_from_point(((l + r) / 2) as f64, ((t + b) / 2) as f64)
            .map_err(fail)?,
        None => None,
    };
    let monitor = match monitor {
        Some(m) => m,
        None => match window.current_monitor().map_err(fail)? {
            Some(m) => m,
            None => return Ok(()),
        },
    };
    let scale = monitor.scale_factor();
    let work = monitor.work_area();
    let (wx, wy) = (work.position.x, work.position.y);
    let (ww, wh) = (work.size.width as i32, work.size.height as i32);
    let margin = (MARGIN * scale).round() as i32;
    let width = ((PANEL_W * scale).round() as i32).min(ww - 2 * margin);
    let height = ((PANEL_H * scale).round() as i32)
        .min((wh as f64 * PANEL_MOST).round() as i32)
        .max((PANEL_LEAST * scale).round() as i32)
        .min(wh - 2 * margin);

    let right = wx + ww - margin - width;
    let bottom = wy + wh - margin - height;
    let left = wx + margin;
    let top = wy + margin;
    let corners = [(right, bottom), (right, top), (left, bottom), (left, top)];
    let (x, y) = match target_rect {
        Some(t) => *corners
            .iter()
            .min_by_key(|(x, y)| overlap((*x, *y, x + width, y + height), t))
            .unwrap_or(&corners[0]),
        None => corners[0],
    };

    window
        .set_size(PhysicalSize::new(width as u32, height as u32))
        .map_err(fail)?;
    window
        .set_position(PhysicalPosition::new(x, y))
        .map_err(fail)?;
    Ok(())
}
