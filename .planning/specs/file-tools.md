# Spec: File tools — Primnox works on the user's own folders

**Created**: 2026-09-25
**Status**: approved in chat ("fix them"), building on `fix/cua-defects`
**Author**: Aniketh Pani
**Epic**: none

## Problem

Primnox has no way to act on the user's files except clicking through File Explorer, one model call per click, 16 steps per message. Measured through the app on 2026-09-25, task L2-01 ("in Documents, make PrimnoxTest with three text files, rename one, move the folder to the Desktop") failed three times out of three. The model reached for `run_python` / `run_shell`, which run in a sandbox that cannot see the user's folders, and then told the user the folder was on their Desktop. It wasn't. "Organise my files" has the same shape at a larger scale.

## Goal

A file task on the user's own folders is done with real file operations, in a handful of tool calls, after one approval that shows the whole plan.

- L2-01 passes through the app with the local gemma4 26B.
- Every change is refused unless its real path, after resolving junctions and symlinks, is inside Desktop, Documents, Downloads, Pictures, Music or Videos.
- Nothing is ever overwritten or permanently deleted.

## User stories

- As a user, I ask "organise my Downloads by file type". Primnox lists the folder, shows me one card with every move it plans, and does it once I allow it.
- As a user, I can read exactly what will change before anything changes, in words, not JSON.

## Requirements

**Must have**
- `list_folder(path, find?)`: read-only. Names, folder or file, size, modified date. Bounded, with `find` to filter.
- `change_files(steps)`, a plan of ops:
  - `make_folder`;
  - `write_file` (new files only);
  - `rename` (a new name in the same folder);
  - `move` (into an existing folder, or to a full new path);
  - `trash` (to the Recycle Bin).
- The whole plan is validated before any step runs. That includes the effects of earlier steps, so "make a folder, then write into it" is valid.
- One approval card lists every step in plain words. It always asks, even with auto-approve on, like `control_window`.
- Steps stop at the first failure, and the result says which ran and which did not.
- An invalid plan is refused before the user is asked, so a card is never shown for a plan that cannot run.

**Nice to have (later)**
- Undo of the last `change_files` plan.
- Copy.

**Out of scope**
- Permanent delete, and any path outside the six known folders (system folders, other drives, other users).
- Reading file contents. That is what attachments are for.

## Data model / API

No schema or HTTP changes. Two registered tools, a `precheck` hook on `ToolSpec`, and a prompt line.

## UI changes

None. The approval card already renders a tool's own prompt text.

## Edge cases

1. `..` or a junction that leads outside the known folders is refused, including a junction inside Documents that points elsewhere.
2. The destination already exists: refused, and nothing in the plan runs.
3. A later step refers to a path an earlier step moved: it resolves against the plan's effects, not the disk as it was.
4. OneDrive-redirected Documents or Desktop: known folders are resolved through `SHGetKnownFolderPath`, not `%USERPROFILE%\Documents`.
5. Paths the model writes as `~/Desktop`, `Desktop/x` or `C:\Users\me\Desktop\x` all resolve to the same place.
6. A plan that is too long (over 100 steps) is refused with advice to split it.

## Testing criteria

Real filesystem, with a unique folder per test in the real Documents and Desktop, cleaned up afterwards:
- the L2-01 plan end to end;
- outside-root, `..` and junction escapes refused;
- no overwrite;
- validation before any step runs;
- trash leaves the folder;
- the prompt lists every step.

Then L2-01 through the app.

## Dependencies

Windows `shell32` (known folders, `SHFileOperationW` for the Recycle Bin). On other platforms the tools are not advertised.
