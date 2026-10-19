# Spec: Agent presence — a glowing screen, a way to stop, and a cursor you can read

**Created**: 2026-09-25
**Status**: approved in chat ("yeah yeah yeah go on"), building on `fix/cua-defects`
**Author**: Aniketh Pani
**Epic**: none

## Problem

When Primnox controls a window, very little on the screen says so. The only sign is the `cua.default` cursor, and even that only shows *where* the last action was.

There is no way to stop it quickly. And when `draw` borrows the real mouse, the user's own movement mixes into the strokes: a freehand scribble ended up in the test sun on 2026-09-25.

## Goal

The Microsoft Teams "Give control" picture, for an agent:

- **The screen's edges glow** whenever Primnox is in control. That says *that*.
- **The `cua.default` cursor** says *where*, and follows what Primnox is looking at.
- **Holding Esc** takes control back instantly.
- **Borrowing the real mouse is announced,** and the user moving the mouse stops it cleanly instead of scribbling.

## Requirements (must)

1. **Hold Esc to stop.** Holding Esc for 1 second while any window is under control ends every control session.
   - Esc keys Primnox itself sends (injected) are ignored.
   - The hook watches and never swallows the key, so apps still get Esc.
   - It is installed only while a window is under control.
2. **Stop on the user's own mouse.** While `draw` / `drag_at` borrow the mouse, real (non-injected) mouse movement stops the remaining strokes, and the result says how far it got.
3. **Screen-edge glow**, on every monitor, while any window is under control:
   - four click-through, never-focused, topmost strips per screen, fading inward;
   - a flowing periwinkle / indigo / cyan gradient that breathes; steady when the system asks for reduced motion;
   - brighter, with a top-centre label "Primnox is using your mouse · hold Esc to stop", while the real mouse is borrowed;
   - steady while an approval card is waiting;
   - gone when control ends.
4. **Attention.** A `read_window` with `find` moves the cursor to the first element it found.

## Out of scope

- Per-action cursor animations. Primnox's accessibility clicks don't trigger the driver's animations, and the driver has no call to request one.
- A label on the cursor itself: `cua.default` was chosen as is.
- Hiding the glow from screen capture: visible by default.

## Edge cases

- **Esc used normally** in an app (closing a dialog): a short press does nothing to Primnox; only a 1-second hold stops it.
- **Primnox's own `press_keys` sends Esc:** injected, so ignored.
- **The user moves the mouse while no drawing is in progress:** ignored, since background actions do not use the mouse.
- **Monitors plugged or unplugged while the glow is up:** the strips are rebuilt on the next state change.
- **A full-screen exclusive game:** the topmost glow may not show over it. That is acceptable.

## Testing

- **Pure logic** (default suite): the Esc-hold timing, the injected-versus-real rule, and the glow's state machine.
- **Real** (computer suite):
  - the hook installs and uninstalls;
  - glow strips exist on every monitor with click-through styles, and their pixels at the screen edge are tinted;
  - `find` moves the cursor to the matched element on real Explorer.
