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
| Model picker | Model menu on the composer, per session | `CodeComposer.tsx` |
| Usage and cost | Token chip in the header; tooltip gives cost, "or more" when a price is unknown | `useSessionUsage` in `CodeView.tsx` |
| Steering (97) | A message sent while a turn runs is read after its current step, not queued as a new request | `api.sendNote` in `CodeView.tsx` |
| Over-long input | Says how much of a too-long message was sent | Code composer notes |
| Drafts and reading place (96.3) | Each session keeps its unsent text and where you had scrolled to; a "Jump to the latest" button when scrolled up | added 2026-12-06, see §6 |

So the core loop the teardown spends most of its length on is already built.

## 2. Gaps worth building

Ordered by how much a person would feel the absence. Each one is written the
Primnox way: it should act on its own, with manual controls as a fallback.

1. ~~**Context meter.**~~ Built 2026-12-06: each turn sends `context.used`
   (tokens, window, older turns left out) and the composer shows a ring. Found
   while building it: Primnox already left the oldest turns out on its own when
   they stopped fitting, but never said so. Not automatic yet: summarising
   costs a model call, so it is offered, not run. Known limit: turns beyond
   `context.history_turns` are never read, and are not counted as left out. Claude Code shows it (observed). Primnox's version: a quiet ring
   on the composer that fills as context is used, and **compacts on its own**
   near the limit with a one‑line note ("Summarised older turns to keep going"),
   instead of waiting for the person to type `/compact`.
2. **Effort per session.** The model picker exists; a reasoning-effort setting
   beside it does not. *(Corrected: the first version of this spec said the
   model picker was missing. It isn't.)*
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
6. ~~Usage and cost per session.~~ *(Corrected: already built — the token
   chip in the session header.)*
7. **Audit trail / export.** The events stream exists
   (`/events`); a "Save session as Markdown" is a small add.

## 3. Primnox's own direction (not in Claude Code)

- **Automatic by default** (a goal, not all built yet). Tests should run after
  edits without being asked, commit messages be drafted (built 2026-12-06), the preview open when
  a dev server starts (built 2026-12-06). Claude Code mostly waits to be told.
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
2. Effort setting beside the model picker.
3. Hooks, suggested from the project.
4. Parallel sessions in worktrees.
5. MCP in Code.

Items 3–5 are big features: build them only when the user says so.

## 6. Section 71 checks (the "complete" teardown, pasted 2026-12-06)

The second paste says itself that it "combines Claude Code patterns, common
IDE conventions and additional design recommendations", so it is mostly a
generic IDE checklist (minimap, multi-cursor, rebase, cherry-pick…), not a
description of Claude Code. Primnox is not trying to be an editor: it opens
files in VS Code. Editor and full-Git items are out of scope on purpose.

The useful part is the micro-interaction table (71.36) and the state matrix
(71.37). Checked against the Code view in Chromium:

| 71.36 interaction | Primnox Code | |
|---|---|---|
| Scroll up → pause auto-scroll | Stops following when scrolled up | ✓ already |
| Scroll to bottom → resume | Resumes | ✓ already |
| Jump to latest | **Was missing.** Added: button over the composer when scrolled up | fixed |
| Switch session → restore | **Unsent text was lost** and the view jumped to the end. Now each session keeps its draft and reading place | fixed |
| Stop generation | Stop button and Esc cancel the turn | ✓ already |
| Escape closes overlay / focus returns | Fixed across the app in passes 34–36 | ✓ |
| Approve / deny operation | Command approval with "always" rule | ✓ already |
| Change branch → refresh Git | Branch menu reloads status | ✓ already |
| Drag divider → resize, double-click reset | **Were not resizable.** Sessions list, Tasks and Browser now are, with keyboard support, remembered widths | fixed |
| Restart app → recover state | Sessions and turns are stored; drafts and reading place are not (memory only, like Chat) | partial |

"Stop preserves partial output": checked with the echo provider — the partial
reply stays, marked, before and after a reload. Added Continue on the last
stopped request. Not checked yet: "submit prompt shows queued state".
| Session row status (71.4) | **Rows showed only folder and time**, so a session working or waiting for approval out of sight said nothing. Rows now say Working / Needs your approval / Stopped with an error | fixed |
| Approval shows risk (71.9) | **The card showed the command but never what it would do.** Now names destructive effects, where it runs, and copies the command. A reading aid only: the backend's rules still decide | fixed |
