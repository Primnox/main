# Spec: Agent presence, part 2 — Primnox stays in front while it works

**Created**: 2026-11-23
**Status**: built and tested live on 2026-11-23 (Calculator: steps on top, a correction taken mid-task, Stop from the panel). Uncommitted on `research/drift-chat-l3`. Asked for by the user ("the user should know whats going on so you keep the app in the front and cua back like claude does to see the steps and react").
**Extends**: `agent-presence.md` (glow, hold-Esc, cursor). Nothing here replaces those.

## Problem

While Primnox controls a window, the step list lives in the Primnox window, and that window is easy to lose:

- **An action that needs the keyboard takes the foreground.** `press_keys` / `type_into` with `take_focus`, and the borrowed-mouse tools (`drag_at`, `draw`), bring the target forward.
  - The give-back is a single `SetForegroundWindow(previous)`. Windows can refuse it.
  - It does nothing when `previous` was the target itself.
  - Nothing gives focus back after a borrowed-mouse gesture.
- **A newly launched program can open over Primnox.** It didn't from a dev shell (measured: Calculator and Paint opened under the foreground window). From the release build the backend is a child of the foreground Tauri process, so it may.
- **Primnox has no "in control" layout.** A full 1280×800 window either covers the target or sits behind it.
- **Corrections are queued.** A message typed while the turn runs waits behind it. During a long control task that is useless as a correction, so the only way to react is Stop.

## Goal

Claude's own computer use as the picture: a compact Primnox panel floats on top while Primnox works, and the application being driven changes behind it.

## Requirements (must)

1. **Compact, on-top panel while any window is under control** (desktop app only):
   - When the first control session of the open conversation starts:
     - the window remembers its size, position and maximised state;
     - it becomes always-on-top;
     - it shrinks to a compact panel (about 400×620) in the corner of the target's monitor that overlaps the target least.
   - When the last session ends (finished, Stop, Esc, take back, turn end), the window goes back to exactly where it was and stops being on top.
   - The window under control comes up right behind the panel, out of the taskbar if need be, without the keyboard (2027-01-01: "primnox on top and behind the controlling like an overlay so i can see whats goin on"). Once when control begins and when the work moves to another window, never at every step.
2. **The panel shows, live:**
   - which window is under control, and the time left;
   - every step as it happens (running / done / failed, with the failure reason);
   - approval cards and questions, which must be answerable from the panel;
   - the model's latest words;
   - corrections the user has sent, and whether the model has received them.
3. **Stop in one click.** It ends control of every window, as holding Esc does, and cancels the running reply.
4. **Corrections reach the running task.**
   - Text sent from the panel goes to the running turn as a note.
   - The model gets it with its next tool result, so it can change course without the task being cancelled and the window re-approved.
   - A note that arrives too late (the model already answering, no more steps) is sent as an ordinary follow-up message instead, so nothing typed is lost.
5. **Expand.** A button returns to the full layout while control continues. It stays full until the next control period.
6. **Focus comes back.** After any action that had to take the foreground:
   - the foreground returns to where it was;
   - when that was the target itself, it returns to the Primnox window;
   - the give-back uses the same refusal-proof route as `bring_to_front`, and is checked by reading the foreground back.
   - This covers `press_keys` / `type_into` with `take_focus`, `drag_at`, `draw`, and `launch_app` when the new window took the foreground.
7. **Mouse gestures are never blocked by the panel.**
   - Before a borrowed-mouse gesture whose points fall under the panel, the panel moves to a corner of that monitor that holds none of the points.
   - If no corner is clear, it stops being on top for the length of the gesture.
   - Either way it is back on top before focus is given back.
8. **Background actions don't touch any of this.** UIA invoke, posted messages and page (CDP) actions leave the foreground and the panel alone.

## How

- **Shell (Rust):**
  - `shell_window` returns the main window's HWND.
  - `control_mode(on, target_hwnd)` saves and restores the geometry, sets always-on-top and places the panel. It reads the target's rectangle itself, in the shell's DPI-aware physical pixels.
- **Backend:**
  - `computer/presence.py` holds the shell HWND (registered with `POST /computer/shell`), `give_back(previous, target)`, and `step_aside(points)`.
  - Focus-taking call sites use them.
  - `kernel/steering.py` holds notes per running turn. `POST /turns/{id}/notes` adds one; it answers 409 when the turn isn't running. The tool loop appends pending notes to the next tool result and emits `turn.note` (`pending` → `delivered`, or `missed` at turn end).
- **Frontend:**
  - `useControlMode` turns compact on and off from the open conversation's live sessions.
  - `ControlPanel` is the compact layout. The full layout shows delivered notes too.
  - In a browser tab nothing changes size; focus give-back still works there.

## Out of scope

- Closing transient UI on give-back. Giving focus back can close a menu the target had open. Menus opened through UI Automation are re-read before use, so the model sees it closed.
- Several monitors with the target spanning two: the panel goes on the monitor holding the target's centre.
- Notes after a page reload: they live in events, not history, so a reload drops them from view. The model still had them.

## Edge cases

- **The user drags the panel somewhere else:** left there until control ends. The saved full-size geometry is untouched.
- **The user maximises or expands the panel mid-control:** Expand (5) covers it.
- **Primnox's own window as the target:** refused already (`actions._press_background`).
- **The shell HWND is stale** (window recreated, backend restarted): every use checks `IsWindow` and quietly does nothing. The frontend re-registers on every socket reconnect.
- **Give-back refused by Windows:** reported in the step's result ("the window kept focus"), never claimed.

## Testing (real, never pytest suites, never cua_bench)

- **Live, in the desktop app:**
  - ask Primnox to work Calculator (launch, approve, key presses with `take_focus`);
  - screenshot the panel on top with steps updating while Calculator changes behind it;
  - after each focus-taking step, the foreground is Primnox again;
  - Stop from the panel ends control, the glow goes, and the window goes back to full size;
  - a correction typed mid-task is delivered and acted on.
