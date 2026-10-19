# FE bug hunt — Opus on tiny model (qwen3.5:0.8b)

- Instance: http://localhost:5311/?api=http://127.0.0.1:4113 (source: `C:\project\.worktrees\fe-eval`)
- Model: local `qwen3.5:0.8b` via Ollama
- Focus: robustness and edge cases (weak model, hostile input, rapid/concurrent actions, keyboard/a11y, responsive/themes, navigation)
- Method: frontend UI only, via the Browser pane (own tab). Source read only after a UI repro.
- Note: the instance was not empty on arrival — a chat titled "hi" (created 23 Sep 11:43 PM, including an XSS-echo prompt) already existed from an earlier session.
- Screenshots were intermittently unavailable (pane hidden); evidence is often DOM text / network log captured with the browser tools.

## Findings

### 1. Permissions screen shows "Ask for shell only" while the backend actually never asks — high-risk `run_shell` ran with no prompt
- **Severity:** Critical
- **Area:** Settings > Advanced > Permissions; tool permission flow
- **Steps:** Fresh instance, no permission setting ever saved. Open account menu > Settings > Advanced: "Ask for shell only — Sandboxed code runs on its own; shell commands ask." is selected. Start a chat and send a message that makes the model reach for a shell (e.g. a markdown/HTML-heavy "Say OK. # Heading …" prompt — the 0.8b model chose `run_shell echo "4"`).
- **Expected:** a shell command (Settings > Tools lists `run_shell` as **high risk**) shows a permission prompt, as the selected setting promises.
- **Actual:** the turn shows `run_shell … shell (limited tier) · network: balanced · can reach: desktop, documents, downloads … echo "4"` followed by **"Allowed automatically · allow_auto"** and "ran successfully". No prompt was ever shown.
- **Evidence:** DOM text of the turn: `run_shell … echo "4"\nAllowed automatically · allow_auto\nrun_shell\nran successfully`. Settings radios: `[Always ask:false, Ask for shell only:true, Never ask:false]`.
- **Model-specific:** No (any model that calls `run_shell`).
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/settings/AdvancedTab.tsx:116` — `const approval = value('sandbox.auto_approve') || 'safe';` renders "safe" when nothing is stored, but `backend/primnox2/tools/permissions.py:53` defaults `AUTO_APPROVE` to `"all"` (never ask). The UI claims a safer policy than the one in force.

### 2. Changing Permissions to "Always ask" and saving has no effect — tools keep auto-running
- **Severity:** High
- **Area:** Settings > Advanced > Permissions
- **Steps:** Settings > Advanced > select "Always ask" > Save (shows "Saved. Applies from the next message."). Go to a chat and send `Use the run_python tool to run this code: print(12345*6789)`.
- **Expected:** a permission prompt before `run_python` runs.
- **Actual:** 8 × `run_python … Allowed automatically · allow_auto`, all ran. The user was told the change applies from the next message; it does not.
- **Evidence:** DOM text after the turn; Save confirmation text "Saved. Applies from the next message."; radios `[true,false,false]` after save.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `backend/primnox2/tools/permissions.py:53` reads `PRIMNOX2_AUTO_APPROVE` once at import into a module constant; `settings/service.py:set_many` (≈line 141) updates `os.environ` but nothing re-reads it, so the new value only takes effect after a restart.

### 3. "New chat" creates a new, empty server-side conversation on every click
- **Severity:** Medium
- **Area:** Rail / chat list
- **Steps:** Click "New chat" in the rail. Click it again 3 more times while on the empty new-chat screen.
- **Expected:** one empty draft; repeated clicks keep you on it (or chats are only persisted on first send).
- **Actual:** each click POSTs `/conversations` and adds another "New Chat" row: the list became `New Chat, New Chat, New Chat, New Chat, hi`. The home card "Pick up where you left off" then points at an empty "New Chat" instead of the last real conversation.
- **Evidence:** network log: 4 × `POST http://127.0.0.1:4113/conversations → 200`; `[role=row]` texts listed above.
- **Model-specific:** No.
- **Confidence:** High.

### 4. Weak-model tool loops are not detected — identical calls repeat until the step cap, duplicating side effects
- **Severity:** Medium
- **Area:** Agent loop / tool rendering
- **Steps:** Send `Say OK. # Heading **bold** … ` (markdown/HTML test message) or `Use the run_python tool to run this code: print(12345*6789)`.
- **Expected:** a repeated identical tool call (same tool, same args) is caught after 1–2 repeats and the model is told/stopped; side-effecting tools are not re-run blindly.
- **Actual:** `create_workspace` with identical args ran **7 times**, creating 7 identical "Heading" workspaces (7 identical artifact cards in the reply); `run_python print("12345 * 6789")` ran 8 times, each with its own full-size permission card. Only the global step cap stopped it.
- **Evidence:** DOM text: 7 × `create_workspace created workspace "Heading" with 1 file(s)`; 8 × `run_python … Allowed automatically`.
- **Model-specific:** Triggered by the weak model; the missing guard is app-side.
- **Confidence:** High.

### 5. "Too many tool steps" is shown as bare bracketed text in the reply, with no explanation or Retry
- **Severity:** Low
- **Area:** Error presentation
- **Steps:** Trigger a tool loop as in #4.
- **Expected:** a styled notice (like the "Couldn't complete that" error card, which has Retry) explaining the turn was stopped and offering Retry / continue.
- **Actual:** the reply body ends with the literal text `[Stopped: too many tool steps in one turn.]` in normal reply typography; only a Copy button, no Retry.
- **Evidence:** screenshot after the turn; DOM text.
- **Model-specific:** Triggered by weak model.
- **Confidence:** High.

### 6. Single newlines in replies are collapsed — "each on its own line" lists render as one wall of text
- **Severity:** Medium
- **Area:** Reply rendering (markdown)
- **Steps:** Send `List the numbers from 1 to 400, each on its own line, with the English word for each number next to it. No tools.`
- **Expected:** one line per number, as the model produced.
- **Actual:** the model's text is `1: One\n2: Two\n3: Three…` (confirmed in the `<p>` innerHTML) but it renders as a single run-on paragraph `1: One 2: Two 3: Three …`.
- **Evidence:** `p.innerHTML` starts `"1: One\n2: Two\n3: Three\n…"` inside one `<p>`.
- **Model-specific:** No (any model that uses single newlines; small local models do this constantly).
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/MarkdownMessage.tsx:180` — `remarkPlugins={[remarkGfm, remarkMath]}` with no soft-break handling (e.g. `remark-breaks`).

### 7. Permission card flattens the code onto one line and shows the raw id `allow_auto`
- **Severity:** Medium
- **Area:** Tool permission card
- **Steps:** Send `Use Python to compute 17 factorial` (from Tools > Run Python). The model writes a multi-line `def factorial(n): …` function.
- **Expected:** the code the user is being asked about is shown as code — monospace, newlines and indentation preserved, separate from the sandbox description; the resolution reads "Allowed automatically".
- **Actual:** the card reads `…limits: 300s, 1024MB def factorial(n): if n < 0: raise ValueError(…) result = 1 for i in range(2, n + 1): result *= i return result print(factorial(17))` — one run-on line of body text, indentation gone, so the block structure of Python is unreadable exactly where the user is meant to judge it. The footer reads `Allowed automatically · allow_auto` (internal option id).
- **Evidence:** the text node contains `\n\ndef factorial(n):\n    if n < 0:\n        raise …` but the element's computed `white-space` is `normal`; screenshot of the card.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `packages/ui/src/components/FluentTurnBlocks.tsx:124` — `<Body1 className={styles.detail}>{request.detail}</Body1>` without `white-space: pre-wrap`/code styling (the older `PermissionBlock.tsx:41` had `whitespace-pre-wrap`); line 129 falls back to `request.resolved` because `allow_auto` is not among `request.options`.

### 8. Dollar amounts in replies are rendered as LaTeX math
- **Severity:** Medium
- **Area:** Reply rendering (markdown / KaTeX)
- **Steps:** Send `Copy this sentence exactly and say nothing else: The apple costs $5 and the pear costs $10 today.`
- **Expected:** "The apple costs $5 and the pear costs $10 today."
- **Actual:** "The apple costs *5andthepearcosts*10 today." — everything between the two `$` is typeset as italic KaTeX math, spaces removed, dollar signs gone.
- **Evidence:** `<p>` innerHTML: `The apple costs <span class="math math-inline"><span class="katex">…<annotation encoding="application/x-tex">5 and the pear costs </annotation>…`; screenshot shows the italic run.
- **Model-specific:** No (any reply with two `$` amounts in a paragraph — prices, shell variables, etc.).
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/MarkdownMessage.tsx:180` — `remarkMath` with default `singleDollarTextMath: true`.

### 9. RTL text is laid out LTR everywhere; RTL chat titles lose their beginning when truncated
- **Severity:** Low
- **Area:** i18n — composer, message bubbles, replies, chat list, header title
- **Steps:** Send `مرحبا بالعالم، كيف حالك اليوم؟ שלום עולם 你好世界 こんにちは 👨‍👩‍👧‍👦 test`. The model replies in Hebrew.
- **Expected:** `dir="auto"` (or equivalent) on the composer, bubbles and titles so Arabic/Hebrew paragraphs are right-aligned with punctuation at the correct end; truncated titles keep their first words.
- **Actual:** composer and all messages compute `direction: ltr` (`closest('[dir]')` is the app root `dir="ltr"`). The Hebrew reply is left-aligned with `.`/`?` rendered at the wrong end (e.g. `?מה אפשר לעזור לך היום`). In the chat list the title shows `…لم، كيف حالك اليوم؟ שלום עולם` — the first word `مرحبا بالعا` is cut off, because the ellipsis is applied on the LTR end.
- **Evidence:** screenshot of chat and sidebar; `getComputedStyle(textarea).direction === 'ltr'`, `textarea.dir === ''`.
- **Model-specific:** No.
- **Confidence:** High.

### 10. Ctrl+K search results can't be chosen with the keyboard (no arrow keys, Enter does nothing)
- **Severity:** Medium
- **Area:** Global search (Ctrl+K) — keyboard
- **Steps:** Press Ctrl+K, type `run_python` (one chat result appears). Press ↓, then Enter.
- **Expected:** ↓ highlights the first result and Enter opens it (standard command-palette behaviour).
- **Actual:** ↓ does nothing (no highlight, no `aria-activedescendant`, focus stays in the input); Enter does nothing; the dialog stays open. Only Tab → Enter works.
- **Evidence:** after ↓ `document.activeElement` is still the INPUT and no element is selected; after Enter the dialog is still present and the conversation unchanged.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/GlobalSearch.tsx:210-245` — results are plain `<button>`s with no key handling on the SearchBox.

### 11. Ctrl+K dialog has no accessible name and its search field is unlabeled
- **Severity:** Low
- **Area:** Global search — accessibility
- **Steps:** Press Ctrl+K; inspect with a screen reader / accessibility tree.
- **Expected:** dialog announced as e.g. "Search"; input has a label.
- **Actual:** the surface has `aria-labelledby="dialog-title-r18"` but no element with that id exists (no `DialogTitle` is rendered), so the dialog has no name; the input has only a placeholder, no `aria-label`.
- **Evidence:** `document.getElementById(d.getAttribute('aria-labelledby')) === null`; `input.getAttribute('aria-label') === null`.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `GlobalSearch.tsx:211` — `DialogSurface` without `DialogTitle` or `aria-label`.

### 12. Closing Ctrl+K drops keyboard focus to `<body>` instead of returning it to where it was
- **Severity:** Low
- **Area:** Global search — focus management
- **Steps:** Click into the composer, press Ctrl+K, press Escape.
- **Expected:** focus returns to the composer.
- **Actual:** `document.activeElement` is `BODY`; the next keystrokes go nowhere.
- **Evidence:** before: `TEXTAREA`; after Escape (dialog gone): `BODY`.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** the dialog is opened from a global keydown handler (`App.tsx:80`) with no `DialogTrigger`, so Fluent has no trigger to restore focus to.

### 13. Ctrl+K search box only fills ~40% of the dialog; placeholder is truncated
- **Severity:** Low
- **Area:** Global search — layout
- **Steps:** Press Ctrl+K at 1024×768.
- **Expected:** the search field spans the dialog.
- **Actual:** dialog surface 600px wide, SearchBox 235px (input 165px); placeholder reads "Search chats, projects, file".
- **Evidence:** measured `surfaceW: 600, sbW: 235, inputW: 165`; screenshot.
- **Model-specific:** No.
- **Confidence:** High.

### 14. Chat archived in another tab keeps receiving messages invisibly; header then says "New Chat"
- **Severity:** Medium
- **Area:** Multi-tab / chat list sync
- **Steps:** Open the app in two tabs (A and B). In A, open chat X. In B, open X's "…" menu > Archive. In A (list still shows X, nothing updates), type `Say: archived test` and send.
- **Expected:** A learns that X was archived (list refresh, or the send is refused / X is restored), and the title stays X's title.
- **Actual:** tab A's list is not updated after the archive. The message is sent into the archived chat and answered; A's list then refreshes and X disappears, the header switches to "New Chat" and the context panel to "Untitled chat" while you are still typing in X. Archived chats > X shows "1 message" — the conversation stays archived and hidden with new content in it.
- **Evidence:** A's `[role=row]` list still contained X after the archive; after the send, header `New Chat`, panel `Untitled chat`, no row selected; Archived chats dialog lists X.
- **Model-specific:** No.
- **Confidence:** High.

### 15. A reply stopped with Stop has no "stopped" marker — it just ends mid-word, also after reload
- **Severity:** Low
- **Area:** Streaming / Stop
- **Steps:** Send `Write a very long essay (at least 1500 words) about the history of bread. No tools.`; after ~4 s click Stop. Reload.
- **Expected:** the truncated reply is marked as stopped/incomplete (the step-cap case at least prints `[Stopped: …]`).
- **Actual:** the reply ends at "The early machines we" with no indication, before and after reload. It reads as a complete (broken) answer and its outline still appears under "In this answer".
- **Evidence:** DOM has no "stopped/cancelled/interrupted" text; tail of reply text quoted above.
- **Model-specific:** No.
- **Confidence:** High.

### 16. Empty reply from the local model is blamed on "a rate limit or a model that is temporarily unavailable"
- **Severity:** Low
- **Area:** Error copy
- **Steps:** (Seen on the pre-existing "hi" chat) send a 20k-char message to `qwen3.5:0.8b`; the model returns no text.
- **Expected:** copy that fits a local model (e.g. the model produced no output, possibly because the prompt was too long for it).
- **Actual:** "Couldn't complete that — The provider accepted the request and sent no text back. That is usually a rate limit or a model that is temporarily unavailable — check Settings if it repeats." There is no rate limit on an on-device Ollama model.
- **Evidence:** DOM text of the error card on the "hi" chat.
- **Model-specific:** Triggered by the weak model; copy is generic.
- **Confidence:** Medium.

### 17. At phone width the sidebar never collapses — the chat gets 79 px and the context panel covers it
- **Severity:** High
- **Area:** Responsive layout (375 px)
- **Steps:** `resize_window` mobile (375×812), reload with the sidebar expanded, on a chat that has a context panel (e.g. "hi", which shows a Plan).
- **Expected:** below tablet width the sidebar becomes an overlay/drawer and the context panel a sheet, leaving the transcript full width.
- **Actual:** the inline NavDrawer stays 296 px wide; `<main>` is `x=296, width=79`. The context panel (300 px) is laid over the 79 px strip, the message avatars poke through the Plan list, and the composer is a ~25 px column showing "A / s / ." one letter per line.
- **Evidence:** measured `nav drawer width 296`, `main {x:296,width:79}`; screenshot at 375×812.
- **Model-specific:** No.
- **Confidence:** High.

### 18. At ≤375 px the header's theme toggle and context-panel toggle — and the panel's own Close — are off-screen
- **Severity:** Medium
- **Area:** Responsive layout — header
- **Steps:** At 375×812 collapse the sidebar and close the panel: header buttons measure `Switch to dark theme x=416..456`, `Show context panel x=468..508` (viewport 375, no horizontal scroll). At 300×700 after reload the context panel re-opens over the chat with `Close context panel x=332..356` and `Hide context panel x=468` — both outside the viewport.
- **Expected:** header controls wrap/collapse into an overflow menu; the panel's close button is always visible.
- **Actual:** with a mouse/touch there is no way to switch theme, or to close the context panel at 300 px; the chat stays covered.
- **Evidence:** button rects above; screenshots at 375 and 300 px.
- **Model-specific:** No.
- **Confidence:** High.

### 19. On load the app flashes an empty "New Chat" home screen with a disabled composer before restoring the last chat
- **Severity:** Low
- **Area:** Loading state
- **Steps:** Open a chat, reload the page.
- **Expected:** a loading skeleton, or the last chat directly.
- **Actual:** for ~1–2 s the header says "New Chat", the greeting and suggestion cards show, and the composer is disabled with placeholder "Start a new chat to begin…". Then it swaps to the real chat. A user who starts typing immediately types into nothing.
- **Evidence:** screenshot right after reload at 768×1024; 2 s later the textarea is enabled with "Ask anything…" and the transcript is "hi".
- **Model-specific:** No.
- **Confidence:** Medium (timing-dependent).

### 20. The composer draft follows you to other chats — including in and out of Incognito
- **Severity:** Medium
- **Area:** Composer / chat switching / privacy
- **Steps:** In chat "hi" type `my important draft` (don't send). Click chat "What is 2+2?" in the sidebar. Then open the Incognito chat, replace the draft with `incognito secret draft`, and click back to "What is 2+2?".
- **Expected:** each chat keeps its own draft (or the draft is cleared on switch); text typed in an incognito chat never appears in a normal one.
- **Actual:** "What is 2+2?" shows `my important draft` in its composer; after the Incognito round-trip it shows `incognito secret draft`. Pressing Enter sends it to the wrong conversation (and, from Incognito, into a saved one).
- **Evidence:** textarea value after each switch: `inB: "my important draft /sum"`, `afterSwitch: "incognito secret draft"` with header "What is 2+2?".
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/views/ChatView.tsx:224` — `const [draft, setDraft] = useState('')` is not keyed by conversation, and `<ChatView>` (`App.tsx:155`) has no `key`, so the same state survives a conversation change.

### 21. Picking a Tools-menu template leaves focus on the Tools button; what you type lands *before* the template
- **Severity:** Medium
- **Area:** Composer — Tools menu
- **Steps:** Empty composer. Tools > "Read a web page" (inserts `Read this page and summarize it: `). Type `https://example.com` and press Enter.
- **Expected:** focus moves into the composer with the caret after the inserted text.
- **Actual:** `document.activeElement` is the Tools button; the first keystroke moves focus into the textarea with the caret at 0, giving `https://example.comRead this page and summarize it: `. In the first attempt the URL did not make it into the sent message at all — the bubble was just "Read this page and summarize it:" and the model replied "Please provide the URL".
- **Evidence:** `{active: "BUTTON:Tools", ta: "Read this page and summarize it: ", sel: 0}` → after typing `ta: "https://example.comRead this page and summarize it: "`; sent bubble text quoted above.
- **Model-specific:** No.
- **Confidence:** High (caret/focus); Medium (lost URL — seen once).
- **Probable cause:** `ChatView.tsx:450` `insertLeadIn` / template handlers call `setDraft` but never focus the textarea or set the selection to the end.

### 22. Sending the first message from the home screen drops keyboard focus to `<body>`
- **Severity:** Low
- **Area:** Composer — focus
- **Steps:** New chat → click the home composer → type `Say one word: apple` → Enter.
- **Expected:** focus stays in the composer so a follow-up can be typed.
- **Actual:** the home composer is unmounted and replaced by the chat composer; `document.activeElement` is `BODY`. In an existing chat focus is kept.
- **Evidence:** `{active: "BODY", same: false, connected: false}` for the original textarea after send.
- **Model-specific:** No.
- **Confidence:** High.

### 23. Slash-command popup is invisible to assistive tech
- **Severity:** Low
- **Area:** Composer — accessibility
- **Steps:** Type `/` in the composer; use ↓/↑ to move the highlight.
- **Expected:** combobox/listbox semantics (`aria-expanded`, `aria-controls`, `aria-activedescendant`, `role=option` + `aria-selected`) so a screen reader announces the menu and the highlighted command.
- **Actual:** the textarea has none of these attributes; the items are plain `<button tabindex=0>` in unlabelled `<div>`s; the highlight is purely visual. (Keyboard selection itself works.)
- **Evidence:** `aria: "null null null"` on the textarea; items `{role:null, aria-selected:null}`.
- **Model-specific:** No.
- **Confidence:** High.

### 24. Tools > "Read a web page" offers something this setup can't do
- **Severity:** Low
- **Area:** Tools menu / capability discoverability
- **Steps:** Tools > "Read a web page", add `https://example.com`, send.
- **Expected:** the entry is only offered when a tool can fetch a URL, or it explains what's needed.
- **Actual:** Settings > Tools lists no URL-fetch tool — only `read_page`, which "only works if the browser was started with --remote-debugging-port" inside a controlled window. The model answers "I can't access external websites in this environment."
- **Evidence:** reply text; Settings > Tools list (33 tools).
- **Model-specific:** Partly (a stronger model might try desktop control), but the menu entry is misleading either way.
- **Confidence:** Medium.

_(in progress)_
