# Primnox Code — workspace spec

Written 2026-12-06 from a long pasted teardown of Claude Code (sections 36–95),
checked against the Primnox code as it stands on `claude/festive-carson-my5f6q`.

The teardown was written by a chatbot from memory. It is useful as a checklist,
but it is not a source of truth, and parts of it are generic or wrong (see §4).
Everything under "Primnox already has" below was checked in the code, not
assumed.

Three kinds of item are kept apart:

- **Observed** — something Claude Code does.
- **Inspiration** — an idea Primnox can take, in its own form.
- **Primnox's own** — what Primnox does that Claude Code does not, or does
  differently on purpose (automatic by default, desktop‑first, Fluent + Primnox
  motion, not a terminal skin).

## 1. What Primnox Code already has

| Area (teardown §) | Primnox today | Where |
|---|---|---|
| Sessions (38–40) | Session list, new session per folder, search | `CodeView.tsx`, `coding/sessions.py` |
| Modes / plan mode (43) | `ask` / `edits` / `plan`; plan is read‑only and the backend refuses writes in it | `CodeComposer.tsx` MODES, `coding/tools.py` |
| Slash commands (48) | plan, auto, ask, review, test, commit, init (PRIMNOX.md), explain, files, changes, terminal, tasks, compact, permissions, new | `CodeComposer.tsx` COMMANDS |
| Diffs (42) | Per‑turn and per‑session changes drawer, diff view, line comments fed back to the agent | `CodeParts.tsx` DiffView / ChangesDrawer |
| Terminal (44) | Real PTY over a websocket, xterm.js | `coding/pty.py`, `XtermPane.tsx` |
| Permissions (45) | Ask‑before‑running commands, "always" rules, `/permissions` dialog to remove them | `RulesDialog`, `/rules` routes |
| Checkpoints / rewind / fork (50, 56) | Rewind to a checkpoint, fork a session from one | `coding/checkpoints.py`, `RewindDialog` |
| Git (51) | Status chip, branches, checkout, commit with file picker, push, open a PR | `GitActions`, `BranchMenu`, `/git/*` routes |
| Worktrees (59) | A session can get its own worktree under `.primnox/worktrees/` | `coding/project.py` `add_worktree` |
| Tasks (52) | Task list built from the agent's checklists | `SessionPanes.tsx` TasksPane |
| Project instructions (49) | `PRIMNOX.md` read into the prompt, `/init` writes one | `/instructions` route, `/init` |
| Context (50) | `/compact` summarises and continues in a fresh session | COMMANDS |
| IDE (53) | Open file / folder in VS Code | `/open-file`, `/open` |
| Files (41) | Quick open, file preview, file listing | `QuickOpen`, `FilePreview` |
| Browser / preview (67) | In‑app browser pane that suggests the local URLs the session printed | `SessionExtras.tsx` BrowserPane |
| Notifications (71) | Desktop notification when a turn finishes in the background | `useNotifyWhenDone` |

So the core loop the teardown spends most of its length on is already built.

## 2. Gaps worth building

Ordered by how much a person would feel the absence. Each one is written the
Primnox way: it should act on its own, with manual controls as a fallback.

1. **Context meter.** Nothing in the Code view shows how full the session's
   context is. Claude Code shows it (observed). Primnox's version: a quiet ring
   on the composer that fills as context is used, and **compacts on its own**
   near the limit with a one‑line note ("Summarised older turns to keep going"),
   instead of waiting for the person to type `/compact`.
2. **Model and effort picker per session.** Not found in the Code view. Small
   menu on the composer; default chosen automatically by task size.
3. **Hooks** (run a command before/after a tool, e.g. format on save, test after
   edit). Not present. Primnox's version: suggested from the project (it sees
   `prettier`, `ruff`, `pytest`) and switched on with one click, rather than a
   JSON file the person has to write.
4. **Subagents / parallel work.** Not present. Worktrees already exist, so the
   cheapest real version is: "Try this in parallel" spawns a second session in
   its own worktree and the person compares the two diffs. A general subagent
   system is a much bigger piece of work.
5. **MCP servers in Code.** Not present in `coding/`. Worth it only after
   1–3; it is a large surface (auth, tool listing, permissions per tool).
6. **Usage and cost per session.** Not shown. Small once (1) exists, since it
   reads the same numbers.
7. **Audit trail / export.** The events stream exists
   (`/events`); a "Save session as Markdown" is a small add.

## 3. Primnox's own direction (not in Claude Code)

- **Automatic by default** (a goal, not all built yet). Tests should run after
  edits without being asked, commit messages be drafted, the preview open when
  a dev server starts. Claude Code mostly waits to be told.
- **One app, not a terminal.** Code sits beside Chat, Notes, Calendar and
  Study, with shared memory. A coding session can be opened from a chat and
  could write back to notes (not built yet).
- **Desktop look, not a terminal skin.** Fluent UI, Primnox motion
  (`pnx-page`, `pnx-flow`, `pnx-pop`), proper dialogs and panes. The teardown
  says the same at its end; this spec agrees.

## 4. Teardown items to skip, or that are wrong

Being honest about the paste:

- **The React + FastAPI "blueprint" (sections ~85–95)** describes an app from
  scratch. Primnox already has its architecture (`docs/ARCHITECTURE_V2.md`).
  Following the blueprint would mean rebuilding what works. Skip.
- **Implementation phases** in the paste start from "build a chat loop". Primnox
  is far past that; the phases do not apply.
- **Specific UI claims** (exact layouts, panel names, keyboard shortcuts) are
  stated with more certainty than a chatbot can have about another product's
  current build. Treat them as guesses. Do not copy them as requirements.
- **Accessibility and first‑run sections** are generic advice, not Claude Code
  facts. Primnox already does keyboard, focus and reduced‑motion work pass by
  pass (`DESIGN.md`).
- **Copying Claude Code's look** would be the wrong goal for Primnox and may
  also be a product‑identity problem. Take ideas, not appearance.

## 5. Suggested order

1. Context meter + auto‑compact (small, high value, automatic by default).
2. Model/effort picker.
3. Usage/cost readout (reuses 1).
4. Hooks, suggested from the project.
5. Parallel sessions in worktrees.
6. MCP in Code.

Items 4–6 are big features: build them only when the user says so.
