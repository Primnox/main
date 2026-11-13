//! Desktop notifications, for reminders that go off while the Primnox window is
//! minimised or behind another app — the in-app card cannot be seen then.
//!
//! The React side calls this one command (`frontend/src/lib/notify.ts`) when a
//! `reminder.fired` event arrives, rather than the notification plugin's own JS
//! commands: the window is granted nothing of the plugin's, the same choice
//! `updater.rs` makes.

use tauri::AppHandle;
use tauri_plugin_notification::NotificationExt;

/// Long enough for any reminder someone types; short enough that a runaway
/// string cannot fill the screen. Counted in characters, never cut mid-character.
const TITLE_MAX: usize = 80;
const BODY_MAX: usize = 300;

#[tauri::command]
pub fn notify(app: AppHandle, title: String, body: String) -> Result<(), String> {
    app.notification()
        .builder()
        .title(clip(&title, TITLE_MAX))
        .body(clip(&body, BODY_MAX))
        .show()
        .map_err(|e| format!("The notification could not be shown: {e}"))
}

fn clip(text: &str, max: usize) -> String {
    let text = text.trim();
    if text.chars().count() <= max {
        return text.to_string();
    }
    let mut out: String = text.chars().take(max.saturating_sub(1)).collect();
    out.push('…');
    out
}

#[cfg(test)]
mod tests {
    use super::clip;

    #[test]
    fn short_text_is_kept_and_trimmed() {
        assert_eq!(clip("  Call mum  ", 80), "Call mum");
    }

    #[test]
    fn long_text_is_cut_on_a_character_boundary() {
        let cut = clip(&"é".repeat(10), 5);
        assert_eq!(cut.chars().count(), 5);
        assert!(cut.ends_with('…'));
    }
}
