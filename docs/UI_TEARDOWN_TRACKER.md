# UI teardown tracker

Every distinct idea from the six UI teardowns pasted on 2026-12-05/06, checked
against the code on `claude/festive-carson-my5f6q`.

**Sources:** three chat/Artifacts pastes (`chat1` "complete UI/UX teardown of
Claude… Artifacts", `chat2` "details that make someone use an application for 6
hours", `chat3` "Claude's visual DNA") and three Claude Code pastes (`code1`,
`code2` §96–106, `code3` §71). Together ~462k characters and ~5,700 bullet lines.
After removing exact repeats (`chat1` repeats its sections 1–16 twice), 4,610
unique lines remain. Most are fragments of a larger idea ("Bold.", "Ctrl+K"), so
they are grouped here into **distinct ideas**, one row each.

**Status**

- ✅ built — with where, or the pass/commit
- 🟡 partly — what is missing is said
- ⬜ to do
- ⏭️ skipped on purpose — with why

"Out of scope" means a whole product Primnox is not trying to be (a design tool,
an office suite, an IDE, a video editor). Primnox opens code in VS Code and
documents in their own apps; it is a chat, notes, study and coding assistant.

Edge cases are tested for every item built from this list (see "Tested" column
in the Done log at the end).

---

## 1. Messages and reading

| # | Idea | Status |
|---|---|---|
| 1.1 | Readable column: max width, line height, paragraph spacing, heading hierarchy, lists, blockquotes | ✅ `MarkdownMessage` |
| 1.2 | Code blocks: language label, copy, fold long ones, own surface | ✅ pass 6, `CodeBlock` |
| 1.3 | Copy confirmation is a small icon change in place | ✅ |
| 1.4 | Tables: distinct header, aligned numbers, horizontal overflow handled | ✅ pass 8 |
| 1.5 | Long URLs wrap instead of breaking the layout | ✅ |
| 1.6 | Hover actions don't shift the message | ✅ |
| 1.7 | Copy a reply as Markdown, as plain text | ✅ chevron beside Copy: as Markdown / as plain text (`plainText.ts`) |
| 1.8 | Retry / regenerate a reply | ✅ pass 1 |
| 1.9 | Edit your last prompt and ask again | ✅ pass 11 |
| 1.10 | Thumbs up/down feedback on a reply | ✅ thumbs on finished replies, kept locally (`chat/feedback.py`); counts per model in Usage |
| 1.11 | Continue a reply that stopped | ✅ (Chat: stopped marked; Code: Continue, pass 40) |
| 1.12 | Read a reply aloud | ✅ Read aloud beside Copy, with a voice on this device only (`speech.tsx`) |
| 1.13 | Ask about a selected passage | ✅ pass 7 |
| 1.14 | Outline for long replies | ✅ `OutlinePanel` |
| 1.15 | Citations: quiet markers, source hover preview, open source | ✅ chat too: a reply's links to pages Primnox searched or opened are marked and previewed (`webSources.tsx`) |
| 1.16 | Image in a reply: reserved space, rounded, opens a zoomable viewer | ✅ pass 13 |
| 1.17 | Image viewer: arrow keys move through a gallery | ✅ ←/→ and previous/next with "2 of 5" in the file viewer |
| 1.18 | Search inside the current conversation (find bar) | ✅ Ctrl+F find bar in Chat and Code (`findInTranscript.tsx`), in the app, not the webview's |
| 1.19 | Jump to previous prompt / next tool call / last error | ✅ Alt+↑/↓ messages, Alt+Shift+↑/↓ tool steps, Alt+E errors (`transcriptJump.ts`) |
| 1.20 | Math rendering | ✅ KaTeX in `MarkdownMessage` |
| 1.21 | Reply doesn't jump when the final Markdown is applied | ✅ |
| 1.22 | Copy never includes activity labels | ✅ |

## 2. Streaming and status

| # | Idea | Status |
|---|---|---|
| 2.1 | Stream without re-rendering the whole chat; stable message containers | ✅ |
| 2.2 | Auto-scroll only near the bottom; pause when reading up; jump to latest | ✅ pass 1, 38 |
| 2.3 | Distinguish waiting / thinking / tool running / writing | ✅ `STATUS_COPY`, loaders |
| 2.4 | Tool activity near its reply, expandable, not a message per step | ✅ (Code: Explored row, pass 47) |
| 2.5 | No fake percentages; elapsed time where useful | ✅ |
| 2.6 | Stop keeps the partial reply, marked | ✅ |
| 2.7 | Queued state for a message sent while busy is shown | ✅ one reply at a time per conversation; the next says "Waiting for the reply above…" |
| 2.8 | Screen readers: no announcement per token | ✅ measured: words never announced; Code's seconds counter no longer read out; the end announced once |

## 3. Composer

| # | Idea | Status |
|---|---|---|
| 3.1 | Grows with text, Shift+Enter newline, Enter sends | ✅ |
| 3.2 | Drop or paste files and images | ✅ pass 2 |
| 3.3 | Attachment chips: name truncates, extension visible, remove, progress, failed retry | ✅ |
| 3.4 | Send turns into Stop; Stop doesn't clear the input | ✅ |
| 3.5 | No double submit on double click | ✅ |
| 3.6 | Slash commands and @ mentions | ✅ |
| 3.7 | Drafts kept per chat when switching | ✅ (Chat and Code) |
| 3.8 | Drafts survive an app restart | ✅ `chat/drafts.py`, `data/draftStore.ts` |
| 3.9 | Up arrow in an empty composer recalls the last prompt | ✅ `promptRecall.ts` |
| 3.10 | Says when it is reconnecting | ✅ pass 22 |
| 3.11 | Over-long paste: says how much was sent | ✅ |
| 3.12 | Voice input (dictation) | ⏭️ left out of the chat composer (see `ComposerActions.tsx`); lessons have it (`listening.ts`) |

## 4. Sidebar and navigation

| # | Idea | Status |
|---|---|---|
| 4.1 | Collapse to icons, tooltips on icons, width stable | ✅ |
| 4.2 | Active row subtle, hover doesn't compete | ✅ |
| 4.3 | Rename in place, opens with the name selected | ✅ pass 18 |
| 4.4 | Right-click a row for its menu | ✅ pass 17 |
| 4.5 | Delete asks for confirmation | ✅ |
| 4.6 | Sidebar state remembered across restarts | ✅ (collapsed state) |
| 4.7 | Long titles truncate with full title on hover | ✅ pass 23 |
| 4.8 | Chats named automatically | ✅ pass 45 |
| 4.9 | Pinned chats, archive | ✅ |
| 4.10 | Ctrl+K: recent chats, matches marked, keyboard | ✅ pass 12 |
| 4.11 | Search across chats, notes, files, settings in one place | ✅ settings added to Ctrl+K (Chats, Projects, Files, Documents, Memory, Settings) |
| 4.12 | Projects with instructions and files | ✅ |
| 4.13 | Code sessions grouped by project, status per row | ✅ pass 43, 46 |

## 5. Panels, layout, windows

| # | Idea | Status |
|---|---|---|
| 5.1 | Resizable side panes, remembered, double-click reset, keyboard | ✅ pass 41, 42 |
| 5.2 | Phone-width / narrow window layouts | ✅ passes 30–35 |
| 5.3 | No white flash on launch | ✅ pass 15 |
| 5.4 | Remember window size, position, maximised | ✅ `src-tauri/src/window_state.rs` (compiled + unit-tested on Linux; not yet run on Windows) |
| 5.5 | Reopen the last chat on launch | ✅ the chat last open comes back after a restart (`lastChat.ts`) |
| 5.6 | System tray, global shortcut to show Primnox | ⏭️ your call (desktop integration) |
| 5.7 | Multiple windows, detach a panel | ⏭️ out of scope for now |
| 5.8 | Density setting (compact / comfortable / spacious) | ✅ Settings › Appearance › Density (`density.ts`, `density.css`); fixed-px paddings in our own styles don't follow yet |
| 5.9 | Status bar (model, context, background tasks) | ⏭️ the same facts live in the composer and header; a bar would duplicate them |

## 6. Overlays, menus, dialogs, focus

| # | Idea | Status |
|---|---|---|
| 6.1 | Escape closes the top overlay only; focus returns | ✅ passes 34–36 |
| 6.2 | Menus flip at screen edges; destructive items separated | ✅ Fluent |
| 6.3 | Keyboard shortcuts shown in menus | ✅ account menu has Keyboard shortcuts (Ctrl+/); every tooltip naming a key reads ⌘ on a Mac |
| 6.4 | A list of keyboard shortcuts (help) | ✅ Ctrl+/ or ? opens a searchable list (`shortcuts.ts`, `ShortcutsDialog.tsx`) |
| 6.5 | Dialog buttons say the action, not "OK" | ✅ |
| 6.6 | Focus ring follows the palette, visible on every surface | ✅ pass 3 |
| 6.7 | Reduced motion respected everywhere | ✅ |

## 7. Feedback, errors, notifications

| # | Idea | Status |
|---|---|---|
| 7.1 | Errors say what happened and what to do | ✅ pass 21 |
| 7.2 | Backend disconnected / reconnecting shown | ✅ |
| 7.3 | Model not loaded / loading / out of memory stated plainly | ✅ a local model that doesn't fit, isn't downloaded or is loading says so (`_local_model_problem`) |
| 7.4 | Desktop notification when work finishes in the background | ✅ Code (pass 43) and Chat (`notifyChat.ts`, one shared core) |
| 7.5 | Background tasks visible after their toast is gone | ✅ `TaskIndicator` |
| 7.6 | A notification centre with history | ⏭️ `TaskIndicator` covers tasks; a full centre is your call |
| 7.7 | Empty states: one line, one action | ✅ pass 4 |

## 8. Questions, approvals, permissions

| # | Idea | Status |
|---|---|---|
| 8.1 | A question card that's easy to answer, incl. own words | ✅ pass 48 |
| 8.2 | Approval says what runs, where, and what it would do | ✅ pass 44 |
| 8.3 | Allow once / always; rules can be removed | ✅ |
| 8.4 | Stale approval can't be acted on after the turn ended | ✅ backend cancels pending on stop |

## 9. Code workspace (Claude Code / Codex)

| # | Idea | Status |
|---|---|---|
| 9.1 | Sessions: create per folder, fork, rewind, rename, pin, archive, search | ✅ |
| 9.2 | Plan mode, ask/edit modes | ✅ |
| 9.3 | Diffs per turn and per session, +/− counts, line comments | ✅ pass 46 |
| 9.4 | Accept/reject single hunks | ✅ Keep / Reject on each change in Uncommitted (`revert_hunk`, `GitFile`) |
| 9.5 | Terminal (real PTY), multiple tabs | ✅ terminal tabs, up to 6 per session (`pty.py`, `TerminalTabs`) |
| 9.6 | Git: branch, checkout, commit, push, PR | ✅ |
| 9.7 | Commit message drafted from the diff | ✅ pass 51 |
| 9.8 | PR title/description drafted | ✅ `coding/pr_message.py`, PR form in Changes |
| 9.9 | Preview opens when a dev server starts | ✅ pass 50 |
| 9.10 | Start screen suggestions from the folder | ✅ pass 49 |
| 9.11 | Context meter; summarise and continue | ✅ pass 39 |
| 9.12 | Automatic compaction near the limit | ✅ older turns summarised on their own near the limit (`context/compaction.py`); off with Tuning › context.compact_at = 0 |
| 9.13 | Steering while running; queued messages | ✅ |
| 9.14 | Worktrees | ✅ |
| 9.15 | Export a session as Markdown | ✅ `code/sessionMarkdown.ts`, More › Copy / Save as Markdown |
| 9.16 | Effort setting | ⬜ your call |
| 9.17 | Hooks (tests after edits, format on save) | ⬜ your call |
| 9.18 | Subagents / parallel attempts | ⬜ your call |
| 9.19 | MCP servers in Code | ⬜ your call |
| 9.20 | Debugger, symbol navigation, minimap, multi-cursor | ⏭️ out of scope: opens in VS Code |
| 9.21 | Deployment / release pipeline UI | ⏭️ out of scope |
| 9.22 | Usage and cost per session | ✅ token chip |

## 10. Artifacts / canvas

| # | Idea | Status |
|---|---|---|
| 10.1 | A result opens beside the chat, chat stays visible | ✅ `CanvasBlock` |
| 10.2 | Versions: compare, restore | ✅ `CompareVersionsDialog` |
| 10.3 | Diagrams render | ✅ `DiagramBlock` |
| 10.4 | Rich editors per type (slides, sheets, whiteboard, 3D, video, audio, database, automation builder) | ⏭️ out of scope: whole products |
| 10.5 | Design-tool canvas (layers, snapping, properties panel) | ⏭️ out of scope |
| 10.6 | Collaboration (presence, cursors, shared editing) | ⏭️ out of scope: single-user local app |
| 10.7 | Plugin marketplace, custom renderers | ⏭️ out of scope |

## 11. Settings and look

| # | Idea | Status |
|---|---|---|
| 11.1 | Themes, palettes, dark not pure black, muted secondary text | ✅ DESIGN.md |
| 11.2 | Settings explain themselves in plain words | ✅ passes 9, 26, 27 |
| 11.3 | Search settings | ✅ a Find a setting box over every tab, and in Ctrl+K |
| 11.4 | Microcopy: sentence case, consistent verbs | ✅ ongoing |
| 11.5 | First-run onboarding | ⏭️ sign-in screen and Home already lead; a tour is against "show one thing at a time" |

---

## Count

Tallied from the rows above (2026-12-06, after 9.4):

116 distinct ideas:

- ✅ built: 97
- 🟡 partly: 1 (9.5: one terminal per session; tabs being built)
- ⬜ to do: 6, all your call: 1.18 find bar, 9.12 auto-compact,
  9.16 effort, 9.17 hooks, 9.18 subagents, 9.19 MCP
- ⏭️ skipped: 12

## Done log

| # | What was built | Edge cases tested | Commit |
|---|---|---|---|
| 3.9 | Up in an empty composer brings back your last message (Chat and Code), caret at the end | box not empty; Shift/Ctrl/Alt/Meta held; nothing sent yet; blank last message skipped; / menu open (Up moves the menu); Primnox's own prompts (Continue, summarise, slash-command text) skipped in Code | 7689feb |
| 3.8 | Unsent text survives a restart, stored in the encrypted database (not localStorage) | incognito never stored; unknown/oversized refused; deleted conversation cascades; archived left out; switching chats never saves under the wrong id; opening doesn't wipe; typed-before-load saved; backend down; unicode/newlines | 7689feb |
| 9.15 | A Code session copied or saved as Markdown: prompts, steps in order, diffs, answers to questions and permissions, how each turn ended | code containing backticks gets a longer fence; multi-line quotes; tool output capped with the cut count; failed/running tools; typed answers, timeouts, unanswered; denied permissions; empty thinking dropped; failed/cancelled/running/queued/empty turns; reserved filename characters, empty or dots-only title, 80-char cap, unicode; clipboard refused; disabled when empty | 7655537 |
| 9.8 | Opening the PR form drafts its title and description from the commits the branch adds over its base | base from origin/HEAD, else main/master, never the branch itself; no commits ahead, no base, detached HEAD, not a repo → plain reason; uncommitted work left out; huge diff cut with a note; model down/throws/blank title → empty fields + Try again with reason on hover; title tidied to 72; body bounded; non-string body; typed fields never overwritten, also on reopen; Redraft; reset after opening | d4aabc1 |
| 1.7 | A reply copies as Markdown in one click, or as plain text from the menu beside it | parsed not regex: snake_case, lone *, maths untouched; code kept exactly without fences; nested/numbered/start-number/task lists; links as text (url), bare and autolinks once; images by alt; tables as tab-separated rows; escapes undone; hard breaks; blank input; unicode/emoji; clipboard refused still says so | 2c86a44 |
| 1.17 | In the file viewer, ←/→ and quiet previous/next buttons move through the conversation's files | duplicates counted once; stops at the ends (buttons disabled); modified arrows ignored; one file, a file not in the list, or no list → no controls; picture at full size keeps arrows for panning; typing and sideways-scrolling tables keep their arrows; zoom resets per file | 2456e75 |
| 1.19 | Jump through a Chat or Code transcript by your messages, tool steps and errors, with a lilac landing ring and a short note | counted from the screen, not the last jump; landed element not picked twice (GAP vs slack, a bug the browser run caught); presses mid-scroll step on from the landing; last message that can't reach the top (caught in browser); at the end Alt+↑ goes to the latest; Alt+arrows in a box with text left to the text; macOS Alt+E (´) via e.code; Ctrl/Cmd and other letters ignored; hidden view and open dialog ignored; folded exploration counts as a step; nothing that way / none at all said plainly; reduced motion: no smooth scroll, no ring | 6c6e2ee |
| 6.4 | A keyboard shortcuts list: Ctrl+/ anywhere or ? when not typing, grouped, searchable, ⌘/⌥/⇧ on a Mac, named in both composer hints | only shortcuts the code really has, each naming the file that handles it (test fails if a file goes); ? types normally in boxes, contenteditable and the terminal; plain / still opens commands; Ctrl+/ toggles; filter by words or keys; nothing matching said; Esc closes | 9560c8f |
| 7.4 | A chat reply that finishes, fails or stops to ask while Primnox is in the background says so, as Code already did | title only, never reply text (lock screens); incognito never named; untitled → Chat; already-finished turns on open not news; a new turn arriving finished not news; nothing while in front; cancelled not news; automatic grants not 'asking'; permission denied → title mark only, cleared on focus; Code's notifier refactored onto the same core and its tests still pass | f45884c |
| 5.4 | The desktop window reopens where it was left: size, place, maximised | written once on close, not from every move, so quitting during computer use doesn't save the 400px panel (saves the geometry from before it); monitor gone → centred on the first; bigger than the screen → shrunk; half off → nudged in; title bar unreachable → recentred; Windows minimised parking spot never restored; screens left of the main one; panel-sized or no screens → default; corrupt/missing/negative file → default; atomic write; starts hidden so it doesn't jump, and is always shown | 797f722 |
| 5.8 | Compact / Comfortable / Spacious: Fluent's spacing scale shrinks or grows everywhere at once; text size unchanged | measured in Chromium: the same transcript 878 / 1004 / 1130px; applied before first paint (no flash); survives reload; garbage stored value → comfortable; comfortable stores nothing; other open pages and other windows follow; every spacing step overridden for both axes, no font sizes; storage blocked keeps it until reload | 0c2ecf2 |
| 1.10 | Thumbs up/down on a reply: kept on this machine, shown beside each model in Usage; a thumbs down asks why and offers Try again on the newest reply | only finished replies in saved chats (unknown/running/failed refused; incognito not offered and never asked); same thumb again undoes; changing up↔down replaces; reason only with a thumbs down, ids or bounded free text; failed save rolls back and says so; deleting the chat takes its ratings; per-model counts in Usage; a malformed or missing feedback reply no longer crashes the chat (caught by the old tests); Try again only on the newest reply | 8bd2c82 |
| 2.7 | A message sent while a reply is still writing waits for it, and says so: the engine answers one message of a conversation at a time, so the next reply is written with the answer before it in its context (it used to start at once, on another worker, without it) | found by checking end to end (chat said "Gathering context…" for the second message, and its reply missed the first answer); three queued run in the order sent; other conversations not held up; stopping the running one lets the next go once it has ended (partial text saved first); a queued one stopped before starting never runs; incognito (in-memory queue) the same; a job left 'running' by a crash or a handler that forgot to finish doesn't block (read from the turn); next reply woken at once, not at the next poll; queued with nothing above it still says Queued; tests fail without the fix (5 of 7) | cc9b452 |
| 4.11 | Ctrl+K finds settings too, and picking one opens its tab and rings it | see 11.3 | 2eed3eb |
| 11.3 | Find a setting: one box over every tab's settings, by name or the words people use (dark mode, api key, color); Enter or click opens the tab and lands on it with the lilac ring | a test fails if a listed setting is renamed in its tab, so no result lands on nothing; every tab listed, no duplicates; all words must match, any order; label start ranks first; & = and; empty/space/punctuation finds nothing; regex characters are text; tabs that draw late are waited for (2s), never found → nothing; exact text only (Model ≠ Model behaviour); switching away cancels; landing on the same one twice rings twice; an old pick forgotten when Settings closes, so the Models button opens Models; arrows/Enter in the box; narrow window: own row above the sideways tabs (first try was scrolled off and clipped, caught in the browser); checked in Chromium at 1280 and 640 | 2eed3eb |
| 5.5 | Launch reopens the chat you last had open, not just the one with the newest activity | only the id is kept, never text; incognito never remembered and doesn't replace the last one; remembered chat deleted or archived → the newest; nothing remembered → the newest by activity, not list order (pins first); no chats → a new one; missing updated_at; storage blocked either way → newest; not written until the launch choice is made, so the empty start state can't overwrite it; checked in Chromium: an older chat survives a reload (it used to go back to the newest) | 64fcbd4 |
| 6.3 | Shortcuts are shown where their actions are, written for the platform, and the shortcuts list is in the account menu with its key | audit: the rail already did it right; five tooltips (Find a file, Terminal, Close/Hide terminal, two Search buttons) hard-coded Ctrl, now ⌘ on a Mac (checked each handler accepts ⌘ first, so the hint isn't a lie); a test fails if any tooltip, title, label or placeholder hard-codes Ctrl+ again; one key alone stays itself; menu item only when there is a list to open; aria-keyshortcuts on it; menus whose actions have no shortcut (copy, fork, rename…) left as they are rather than inventing keys | 86c5698 |
| 2.8 | A screen reader hears a reply's stage and its end, never its words or a ticking counter | measured in Chromium by watching every live region during a stream: Chat said only "Writing…"; Code's role=status line held a seconds counter and was re-read every second (fixed: counter aria-hidden, as Chat's is); the end was silent, now one polite "Reply finished./failed./stopped." (Chat and Code); after: Chat "Writing…, Reply finished.", Code "Working…, Reply finished."; opening a chat of finished replies says nothing; switching conversation mid-reply says nothing; two ending together → the newest; cleared after 4s so the same sentence next time is a change | a956f77 |
| 7.3 | A model on this computer that runs out of memory, isn't downloaded or is still loading is said plainly, with the right Retry | from the real texts Ollama/llama.cpp/LM Studio send: out of memory arrived as a 500 → 'provider having trouble' with a Retry that can't work (now: doesn't fit, the sizes Ollama gave, pick a smaller model, no Retry); 'insufficient memory' was called out of quota (fixed, and hosted quota/402 still quota); 'not found, try pulling it' said 'not on this account' (now: not downloaded, run "ollama pull name"); loading/busy → retry worth it; CUDA/cudaMalloc/KV-cache allocation; bare OOM yes, room/zoom no (a bug in my first regex, caught by review); 401 stays a key problem; plain text, no Markdown marks; end to end through the scheduler to the turn's stored error | 5cff2d3 |
| 1.15 | In a chat reply, a link to a page Primnox searched or opened has a quiet dotted mark and a preview on hover or focus: site, title, what the search said, and whether Primnox opened it | same page however written (scheme, www, trailing slash, #fragment, utm/fbclid/gclid) but a real query or another path is another page; mailto/javascript/garbage never matched; a link Primnox never saw stays plain, no claim made; opened beats searched and keeps the search's title and snippet (a bug the browser run caught: opened pages previewed with no title, also in the sources panel); no snippet → site and title only; in-reply anchors untouched; keyboard focus shows it too; reopened chats: links weren't stored with saved steps at all (fixed, bounded to 10, snippet 300, junk entries skipped); search snippet bounded at 300; a result with no snippet no longer crashes the search tool's text | 31b6da8 |
| 1.12 | A finished reply can be read aloud with a voice that runs on this computer; the button becomes lilac bars and Stop reading while it speaks | never an online voice (Edge/Windows Natural voices would send the reply to Microsoft): no local voice → no button, not a cloud fallback; local voice in the language → same family → any local; code blocks named not spelled out, also when cut short; links read as their words, bare addresses as 'a link'; Markdown read as words; sentence-sized pieces (Chromium stops one long utterance after ~15s), paragraphs apart (a bug the tests caught), huge sentences cut at spaces, a giant word cut without looping; one reply at a time, the same button stops it, an old reply ending late changes nothing; switching conversation stops it; an engine that refuses never leaves Stop reading up over silence (caught in the browser); no speech support at all → not offered; reduced motion: bars still; checked in Chromium: no voice → no button, with one → 13 buttons, 6 pieces, Stop works. Not heard with a real voice here: this Linux container has none | 8885bc0 |
| 9.4 | Keep / Reject on each change of a file in Uncommitted; Reject puts that one change back as committed, leaves the rest; a kept change is marked and dimmed | file changed since shown refused (409), nothing touched, diff reloaded; new file refused (would delete it); staged change; no final newline; CRLF and unicode; bad index; path outside folder; last change rejected; other buttons wait while one is put back | f40cec9 |
| 9.5 | A + in the terminal pane opens another terminal in the session's folder; each tab is its own terminal, stays connected behind the others, and closing one stops only that one; deleting a session now stops its terminals (it left them running before) | one tab looks as before (no strip); lowest free number reused; at 6 the + is off and says why; reopening shows only tabs still running; restart replaces only that tab; tab 0/7/1.5/true/"x" refused; list unreadable → tab 1 opens; failed close still removes the tab; arrows wrap, Delete closes; sessions never share a tab. Not tried with a real PowerShell: this container has no pywinpty | f2fb915 |
| 1.18 | Ctrl+F (⌘F on Mac) over the transcript: every match a soft lilac, the current one full lilac, "3 of 12", Enter / Shift+Enter, Esc back to where you were; marks with the CSS highlight API so a streaming reply is never touched | found across bold/code/links in one paragraph, never across paragraphs or list items; regex characters are plain text; case folding that keeps positions (İ); emoji; hidden, buttons and text boxes skipped; cap at 1000 ("1000+"); counts again while a reply streams, keeping your place; not in the terminal, not under a dialog, not for a hidden view; webview's own find kept shut; found in the browser: a match on screen only mid-scroll was left off-screen once the scroll ended, now judged from where the scroll stops | e1a09dd |
| 9.12 | After a reply that filled 80% of the window (or left turns out), the older turns are summarised on a background thread with one call to the active model; from then on the summary goes to the model in their place. Rolling: each new summary is the last one plus the turns after it. The Code context chip says when a summary is being sent | the reply never waits for it; the newest turns (half the window, at least two) stay whole; nothing to do when all fits; a failed, empty or unreachable call changes nothing; a turn too big for one call read by its start and end; a summary whose turns were edited, rewound or deleted is thrown away (fingerprint), also when that happens while the model writes; never made or sent for incognito; gone with its conversation; one at a time per conversation; not sent when everything fits; too big for half the window, not sent. Not tried with a real model here: the echo provider writes no JSON, so in this container the summary call fails and nothing is stored, as designed | 0e4c991 |
