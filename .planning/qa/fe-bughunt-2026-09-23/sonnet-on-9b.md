# FE bug hunt 2026-09-23 — sonnet-on-9b (chat core)

- Instance: http://localhost:5311/?api=http://127.0.0.1:4111
- Model: local `huihui_ai/qwen3.5-abliterated:9b` via Ollama
- Tester: Claude Sonnet 5, via Claude Browser pane, own tab
- Focus: chat core (composer, streaming, stop/retry/regenerate/edit/copy, rendering, conversations, scrolling, model behaviour)

Status: IN PROGRESS

## Findings

### 1. Composer silently loses keyboard focus during background re-renders; further typing is swallowed by the sidebar and can navigate the whole app away, discarding the draft

- **Severity:** Critical
- **Area:** Composing
- **Steps to reproduce:**
  1. Start a new chat, click the composer, and begin typing a message (any message; longer messages make it much more likely).
  2. While typing, do nothing else — just keep typing at normal-tool speed (a few hundred ms between keystrokes is enough).
  3. Periodically check `document.activeElement` (or just keep typing and watch the app).
- **Expected:** Focus stays in the composer for the whole time the user is typing; typed characters always land in the message text.
- **Actual:** At some point during/after typing, `document.activeElement` silently changes from the composer `<textarea>` to an unrelated element — observed landing on: a hidden/closed account menu's `menuitem` (role="menuitem", class `fui-MenuItem`), and a chat-list row (`role="row"` in the recents list). Once focus has moved, further characters are no longer inserted into the composer; they are instead consumed by whatever list/menu now holds focus (Fluent UI composite-list keyboard/typeahead handling). This was observed to:
  - Open the **Settings** page mid-type (typed "@test" → landed on a menu item → "Settings > General" opened; the entire composed text was gone).
  - Open the **Calendar** page mid-type while typing a 448-character prompt — the whole prompt was silently discarded; the composer was back to its empty placeholder afterward.
  - Move focus onto a sidebar chat-list row after only 8s idle (no typing) following a successful entry, with the app then auto-switching the whole main pane to a *different, unrelated conversation* ("Create a PDF document about Python basics") that had a task running — while my own new/empty chat and its draft text ("BUGTEST123") were still sitting in the composer, now unfocused and off-screen from the user's mental model.
  - Change the URL's `?api=` query value from `4111` to `4112` was NOT observed to persist (a false lead from a stale cached screenshot) — but the main content pane switching conversations with zero clicks from me was directly reproduced and is real.
- **Evidence:** Console shows, on every load: `WebSocket connection to 'ws://127.0.0.1:4111/ws' failed: WebSocket is closed before the connection is established`, plus repeated `[error] Keyborg instance k1 is being disposed incorrectly.` Keyborg is the Fluent UI/tabster focus-management library that implements the composite-list roving-tabindex keyboard navigation seen in the sidebar (`@fluentui/react-list [useList]` grid-role warnings also fire repeatedly in console). Network log shows very heavy polling of `/tasks`, `/models`, `/settings`, `/health` (hundreds of requests within a few minutes). The pattern fits: frequent list re-renders (driven by the polling) repeatedly tear down/recreate the sidebar's keyboard focus zone; Keyborg's disposal is buggy under that churn, and focus gets silently reassigned away from the composer to whatever element currently owns roving tabindex in a list/menu — including a *closed* menu's item.
- **Model-specific:** No — this is a frontend focus-management bug, unrelated to model output.
- **Confidence:** High — reproduced independently 3 times with different endpoints (Settings, Calendar, a foreign conversation) using different trigger sequences.
- **Probable cause:** `frontend/src/lib/crs.ts:446-455` (socket reconnect-on-close loop) combined with Fluent UI composite list keyboard/focus management in `frontend/src/app/RecentsPanel.tsx` (uses `@fluentui/react-list` with `role="grid"`/roving tabindex) and Keyborg (bundled with Fluent UI's `FluentProvider`/tabster integration) mismanaging focus-zone disposal under rapid re-renders. Not fully root-caused inside the frontend-only ruleset (would need to inspect the actual polling-interval source to say for certain what's re-rendering the list so often); flagged as the most likely mechanism given the console/network evidence lined up with every reproduction.
- **Impact:** This is data loss for the user's in-progress message, with no warning, and can silently relocate the user to a completely unrelated page or conversation while they believe they are still composing. Given how easily it triggered here (any message of nontrivial length, or even ~8s of standing still), this looks like it would hit real users regularly, not as an edge case.
- **Additional data point (lower confidence):** once, the main pane switched itself from the chat list to the **Library** page between two read-only checks where I performed no click and no keypress at all. I could not rule out a delayed side-effect of my own preceding click, so I'm not counting this as a fully independent repro, but it's consistent with the same class of bug and is why the severity above accounts for "view changes with no clear trigger," not just "typing gets stolen."

### 2. Assistant reply's markdown (table + task list) rendered twice inside a single message

- **Severity:** Medium
- **Area:** Reply rendering
- **Steps to reproduce:**
  1. New chat → send: "Reply with a fenced python code block that prints hello, then a markdown table 2x2, then a task list with 2 items."
  2. Let the model finish (it called `run_python` as a tool instead of only writing a code block, then wrote prose).
  3. Inspect the rendered reply.
- **Expected:** One table, one 2-item task list (whatever the model produced once).
- **Actual:** The single assistant message (one sender header, one timestamp, one "Copy reply" button at the bottom — confirmed via accessibility tree, so this is one logical message, not two) renders **two `<table>` elements and two identical 2-item task lists back to back**, both with identical cell text ("A/B/C/D" header+row) and identical items ("First item", "Second item"). Confirmed at the DOM level: `document.querySelectorAll('table').length === 2` for this single reply, both under a shared ancestor.
- **Evidence:** `read_page` accessibility dump for the message shows: `table` → `list` (2 items) → `table` → `list` (2 items) all inside one message block with a single trailing "Copy reply" button.
- **Model-specific:** Unclear / possibly. A 9B local model can degenerate into verbatim self-repetition, which would make this the model echoing its own output twice rather than a rendering bug. I could not fully distinguish "frontend duplicated the accumulated markdown while finalizing the stream" from "the model's raw text genuinely contained the block twice" without backend access (out of scope for this frontend-only pass). Flagging as a rendering-layer symptom either way, since even if the model repeated itself, a well-behaved renderer/UX could be expected to not be the focus — recording as observed, cause unconfirmed.
- **Confidence:** High that duplication is visible to the user; medium on frontend-vs-model attribution.
- **Probable cause:** Not identified with confidence from the frontend alone.
- **Corroborating note:** in this same session, a later unrelated prompt ("count from 1 to 20, one sentence per number") produced 20 lines that were all the literal same templated sentence with only the leading digit changed ("1 is the number of steps taken by the robot in its first hour." … "20 is the number of steps taken by the robot in its first hour." — even wrongly carrying "the robot" over from a previous unrelated turn). That's a clear, independent example of this specific local model degenerating into verbatim self-repetition, which makes "the model genuinely emitted the table/task-list twice" a more likely explanation for this finding than a frontend duplication bug. Also, after navigating away and back, the persisted/reloaded version of the message still shows the table and task list duplicated exactly as before, which fits either explanation (stored duplicate content either way) but at least rules out "it was only a transient live-rendering glitch that clears on reload."

### 3. No way to edit a sent message, and no "Regenerate" for a successful reply — only failed turns get a Retry button

- **Severity:** High
- **Area:** Composing / conversation controls
- **Steps to reproduce:**
  1. Send any message and let it complete successfully (not an error).
  2. Hover over the user message, hover over the assistant reply, right-click either one, check the toolbar next to "Copy reply".
- **Expected:** Per the task brief's own framing of "chat core," a user expects some way to edit a message they already sent (and have it re-run), and/or regenerate a reply they didn't like, the way essentially every comparable chat product offers.
- **Actual:** There is no edit affordance on user messages at all (no icon on hover, no right-click menu, nothing added to the DOM on hover — verified by diffing `document.querySelectorAll('button')` before/after hovering and right-clicking). Assistant messages only ever show a single "Copy reply" button (verified: `Copy reply`'s parent container has exactly one child, itself) plus the separate "Reasoning" disclosure toggle when applicable. Confirmed in source: `frontend/src/app/views/ChatView.tsx` only wires a "Retry" button for turns where `t.status === 'failed'` (`ChatView.tsx:726-736`, guarded further by `t.error.retryable !== false`); there is no `onEdit`/edit-message handler and no unconditional "Regenerate" action anywhere in the file for a turn that completed normally.
- **Evidence:** DOM inspection (button lists before/after hover/right-click were identical aside from `Copy reply`); source read of `frontend/src/app/views/ChatView.tsx` lines ~180-370 and ~606-738.
- **Model-specific:** No.
- **Confidence:** High — confirmed both behaviorally (UI) and in source.
- **Probable cause:** `frontend/src/app/views/ChatView.tsx` — the transcript only renders a `Retry` action inside the failed-turn `MessageBar` (around line 726); there's no generic regenerate/edit affordance wired to `onRetry`/`onSend` for a completed turn.
- **Note:** the task's "already known" list excludes "Retry offered again on already-retried turns," which matches this same failed-turn Retry mechanism — so that part of the feature is known to exist and have its own quirk. This finding is about the *absence* of edit/regenerate for the much more common case of a successful reply, which is a different gap.

### 4. "Rename" pre-fills the edit field with the truncated/ellipsized title, not the full title

- **Severity:** Medium
- **Area:** Conversations
- **Steps to reproduce:**
  1. Send a message long enough that the sidebar truncates its auto-generated title with "…" (any message over ~40 chars will do; here: "Reply with a fenced python code block that prints hello, then a markdown table 2x2, then a task list with 2 items.").
  2. In the sidebar, click "Options for …" on that conversation → Rename.
  3. Inspect the text now sitting in the rename input.
- **Expected:** The rename field is pre-filled with the conversation's full title, so accepting it unchanged (pressing Enter without editing) is a no-op.
- **Actual:** The rename `<input>`'s value is `"Reply with a fenced python code block that prints hello…"` — i.e., the truncated sidebar label with a literal `…` (U+2026) character appended, not the full original text ("…then a markdown table 2x2, then a task list with 2 items." is missing). Confirmed via `document.activeElement.value` immediately after opening the Rename field (not a CSS ellipsis — the JS string itself is short and ends in the ellipsis character). If a user opens Rename just to glance at the full title, or hits Enter/clicks away expecting to keep the existing name, the conversation's title gets permanently truncated with a literal trailing "…" baked in as real text.
- **Evidence:** `document.activeElement.value` immediately after clicking Rename returned the truncated+ellipsis string, verified against the original sent message text.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/RecentsPanel.tsx:303-309` — `<NameDialog initial={renaming?.title} .../>` seeds the rename field straight from `Conversation.title`. The identical truncated string (same cut point, same literal `…`) shows up in the sidebar row, the chat header, and the context panel, which only makes sense if `title` itself is already a hard character-count truncation of the first user message with an ellipsis baked in at the data level (not independent CSS `text-overflow: ellipsis` in each of those differently-sized UI spots, which would cut at different points). So the underlying conversation title was never the full first message to begin with; Rename just makes that pre-existing loss visible and easy to accidentally "confirm."

### 5. Rename dialog becomes unresponsive to Cancel/Save for an extended period — needs several repeated clicks before it actually closes

- **Severity:** High
- **Area:** Conversations
- **Steps to reproduce:**
  1. Open the Rename dialog on any conversation (sidebar "Options for …" → Rename).
  2. Click "Cancel".
- **Expected:** The dialog closes immediately on the first click of Cancel (or Save, or Escape, or a backdrop click).
- **Actual:** Clicking "Cancel" did nothing — the dialog (same DOM node, verified by holding a live JS reference and checking `.isConnected`, not a freshly-recreated look-alike) stayed mounted, fully visible (`display: block`, `opacity: 1`, `aria-modal="true"`), and interactive-looking. I then tried, in order, all still with no effect: a second "Cancel" click, a "Save" click (with the field unchanged), a click on empty space outside the dialog (backdrop light-dismiss). None of these closed it on first attempt. Only after re-locating the button fresh and clicking "Cancel" again did the dialog finally disappear (`document.querySelectorAll('[role="dialog"]').length` went from 1 to 0, and the retained node reference's `.isConnected` flipped to `false`). In total it took roughly 5 separate, correctly-targeted click attempts across several tool round-trips before the dialog responded to anything.
- **Evidence:** Repeated `getBoundingClientRect()`-verified clicks on the real, non-disabled Cancel button (confirmed `disabled: false`, `type: "button"`) had no effect across multiple attempts; a stored reference to the dialog node stayed `isConnected: true` through all of them, then eventually became `false`.
- **Model-specific:** No.
- **Confidence:** High. **Update after further testing (see Finding #6 below):** I found the actual mechanism. The right-hand "Context" panel (`role="complementary"`/aside) renders as a `position: static`, `z-index: auto` block that nonetheless sits visually and hit-test-wise on top of other same-region content — its bounding box is `x:692-992, y:32-802` (full column height), which fully covers the on-screen position of the Rename dialog's Cancel/Save buttons (`~x:763-867, y:411-420` — inside that box). `document.elementFromPoint()` at the buttons' exact center returned the Context panel's header `<div>`, not the button, confirming clicks in that whole vertical strip are being swallowed by the aside rather than reaching whatever dialog/button is supposedly on top of it. The dialog eventually closes on a click that happens to land where the aside isn't (or on a re-render that briefly changes the hit-testing), which is why repeated attempts "eventually" worked. This is the same mechanism as Finding #6.
- **Probable cause:** `frontend/src/app/App.tsx` / wherever the context-panel `<aside>` is composed into the layout — it isn't given a lower stacking priority than dialogs/menus, so any modal or floating control whose on-screen position falls under the aside's column (roughly the right third of the window, full height) receives no pointer events. `frontend/src/app/NameDialog.tsx:83` (`onClick={onClose}`) is correct in isolation; the buttons are just not receiving the click.




### 6. Top-bar "Search chats, files, or anything…" button is unclickable whenever the Context panel is open — the Context panel's column intercepts the click

- **Severity:** High
- **Area:** Search / navigation chrome
- **Steps to reproduce:**
  1. Open any conversation (Context panel is open by default on the right).
  2. Click the "Search chats, files, or anything… Ctrl K" bar at the top of the main pane.
- **Expected:** Clicking it opens the search dialog, same as pressing Ctrl+K, same as clicking the separate "Search" item in the left sidebar.
- **Actual:** Nothing happens. Verified three ways:
  1. Clicking it (via a real, coordinate-accurate click on the actual `<button>`, confirmed by `getBoundingClientRect()`) never opened the search dialog (`document.querySelectorAll('[role="dialog"]').length` stayed `0`).
  2. `document.elementFromPoint(cx, cy)` at the button's own center returns a `<div>` belonging to the "Context" panel header, not the button — and `button.contains(topElement)` is `false`. So the button is not the topmost hit-testable element at its own screen position.
  3. Toggling "Hide context panel" did not change this — the aside's bounding box (`x:692-992, y:32-802`) is still present/overlapping afterward (possibly because that control collapses panel *content* rather than removing the column, or itself didn't respond — see Finding #5's mechanism).
  4. By contrast, the separate "Search" entry in the left sidebar (different screen position, not under the aside) opens the dialog immediately and reliably, as does the Ctrl+K shortcut.
- **Evidence:** `elementFromPoint` hit-testing as described; source at `frontend/src/app/TopBar.tsx:172-177` shows the button is correctly wired to `onClick={onOpenSearch}` — the wiring isn't the problem, the click never arrives.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** Same root cause as Finding #5 — the Context panel `<aside>` occupies `x:692-992` for the full viewport height and isn't layered behind other floating/top-bar UI that happens to share that horizontal band, so it silently eats clicks meant for whatever visually appears to be "in front of" or "next to" it. Given the Context panel is open by default on every conversation, this makes the top search bar dead on arrival for most users unless they already know Ctrl+K or the sidebar's own Search entry.


### 7. No "@" mention/reference menu in the composer (only "/" slash commands exist)

- **Severity:** Low
- **Area:** Composing
- **Steps to reproduce:** Focus the composer, type `@`.
- **Expected:** Given the task brief for this pass explicitly calls out testing "the slash/@ menus" as a pair, and `/` opens a command palette (Explain, Summarize, Improve, Find, Remember), a symmetrical `@` trigger (e.g. to reference a file, a past conversation, or a person) would be expected.
- **Actual:** Typing `@` does nothing — no popup, no suggestions, it's just inserted as a literal character. Confirmed in source: there is no `@`-trigger handling anywhere in `frontend/src` (no matches for a mention trigger in `ChatView.tsx` or elsewhere), versus the slash-command menu which is fully implemented.
- **Model-specific:** No.
- **Confidence:** High that the behavior is absent; low-medium on whether this counts as a "bug" versus a feature that was simply never planned — flagging since the task explicitly asked me to check it.
- **Probable cause:** Feature not implemented.

### 8. Sending a message immediately after a previous one (before its turn is confirmed complete) can contaminate the new reply with the previous reply's content

- **Severity:** Medium
- **Area:** Composing / streaming
- **Steps to reproduce:**
  1. Send a short prompt ("Write a haiku about the sea.") and, as soon as the composer clears, immediately send a second, unrelated message ("Second message while first streams") without waiting.
  2. Read the second message's reply.
- **Expected:** The second reply addresses only the second message.
- **Actual:** The first reply was: "Deep blue waves roll on, Salt spray kisses sunlit skin, Silence fills the deep." The second reply was: "Deep blue waves roll on, Salt spray kisses sunlit skin, Silence fills the deep. Second message while first streams, The haiku waits, half-formed, Your voice cuts through the hum." — i.e., it opens by repeating the entire first haiku verbatim, then continues with new lines that echo the literal text of my second message and explicitly comment on an interruption ("half-formed", "cuts through"). That the model's own output referenced being interrupted is a strong signal that something about the conversation state it was given was genuinely mid-transition, not just the model coincidentally reusing a theme.
- **Evidence:** Transcript text captured via `get_page_text` for both turns, reproduced above verbatim.
- **Model-specific:** Partly — a bigger/more robust model might not narrate the interruption in-character, but the underlying condition (if the new turn's context is built from a not-yet-finalized previous turn) would be a frontend/backend timing issue either way, not something that's "supposed" to happen regardless of model size.
- **Confidence:** Medium. I could not verify with certainty that the first haiku was still actively streaming (vs. already finished) at the exact moment I sent the second message — haikus are short and this model can be fast for short answers — so I can't rule out that this was simply the model choosing to riff on its own previous answer given no other distinguishing context. I attempted a cleaner repro sending a long 500-word essay request and checking `aria-label`/`disabled` on the send control immediately after, but by the time I could re-check, that generation had already finished, so I didn't get a clean second data point either way.
- **Probable cause:** Not confirmed from the frontend alone; flagging as a possible turn/history race condition around rapid successive sends.


### 9. "Reasoning" (thinking) sections vanish completely after a full page reload

- **Severity:** Medium
- **Area:** Model behaviour / thinking display
- **Steps to reproduce:**
  1. Send several messages to a model that shows a "Reasoning" disclosure section (this model did, for every turn in my test conversation).
  2. Confirm each reply shows a "Reasoning" toggle (collapsed or expanded).
  3. Reload the page (`F5`/navigate to the same URL) and reopen the same conversation.
- **Expected:** The reasoning content is either still available (collapsed, expandable) or at minimum the toggle still exists as an empty/placeholder affordance, consistent with switching away and back to the conversation via in-app navigation (which does preserve it — confirmed: reopening the conversation from the sidebar without a hard reload still showed "Reasoning" toggles for every turn).
- **Actual:** After a hard reload, `document.querySelectorAll('button')` filtered for text "Reasoning" returns **zero** matches anywhere on the page — every single "Reasoning" toggle for every turn in the conversation (9 messages, most with reasoning) is gone, not merely collapsed. The tool-call summaries for the same turns also got visually terser on reload (e.g. "run_python / Execute Python code in an isolated sandbox.../ Allowed automatically..." collapsed down to a bare one-line "python run · failed · exit 1 · appcontainer"), but at least those still show *something*; the reasoning content shows nothing at all, with no indication it ever existed.
- **Evidence:** `get_page_text` transcript dump before vs. after a `navigate()` reload of the same URL — "Reasoning" appears before every reply pre-reload, and is absent from all of them post-reload; confirmed via DOM query returning 0 matching buttons.
- **Model-specific:** No — this is about whether previously-generated reasoning is persisted/refetched, not about reasoning content itself.
- **Confidence:** High.
- **Probable cause:** Not located exactly; behaviorally this looks like the reasoning/thinking trace is only ever available from live streaming state (kept in memory) and isn't part of what's returned by `GET /conversations/{id}/history` (or isn't rehydrated from it into the UI), so a reload throws it away while the same conversation object persists in client-side memory across an in-app navigation.


### 10. No "scroll to latest message" control anywhere in the transcript

- **Severity:** Low
- **Area:** Scrolling
- **Steps to reproduce:** Open a conversation with several messages, scroll up to the top.
- **Expected:** A floating "jump to bottom / latest" button (extremely common pattern in chat UIs) to get back to the newest message without manually scrolling.
- **Actual:** No such control appears. Checked for any button with an aria-label mentioning bottom/latest/scroll/jump/newest (none), and for any down-arrow/chevron icon (none found). Confirmed in source: `frontend/src/app/views/ChatView.tsx` has no scroll-to-bottom helper at all (only one unrelated `ArrowDown` keydown handler for something else, line 502).
- **Model-specific:** No.
- **Confidence:** Medium-high (absence-of-feature checks are inherently less certain than presence checks, but both the DOM probe and the source both came up empty).
- **Probable cause:** Feature not implemented.

