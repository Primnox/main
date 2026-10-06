# FE bug hunt 2026-09-23 — opus-on-9b (end-to-end user journeys)

- Instance: http://localhost:5311/?api=http://127.0.0.1:4111
- Model: local `huihui_ai/qwen3.5-abliterated:9b` via Ollama
- Tester: Claude Opus 5.5, Claude Browser pane, own tab (tab-5)
- Focus: multi-step journeys that cross features
- Shared instance: another tester (Sonnet, chat core) works in the same backend. I only touched chats I created.
- Started: 2026-09-24 18:30 IST

Status: IN PROGRESS

## Findings

### 1. Home greeting and account row are hard-coded to "Aniketh Pani" for every user
- **Severity:** High
- **Area:** Home / rail / account
- **Journey:** J1 first launch as a new user
- **Steps:** Open the scratch instance (no sign-in has ever happened in its data folder). Click **New chat**.
- **Expected:** A neutral greeting ("Good evening.") and an account row that says you're not signed in, or the real account's name.
- **Actual:** "Good evening, **Aniketh**." and the rail footer reads "Aniketh Pani — Connected" with an "available" presence dot. A new user is greeted by someone else's name and told they're connected to an account they never created.
- **Evidence:** Page text of the home screen; accessibility tree `button "Aniketh Pani — account menu"`.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/App.tsx:132` and `:165` pass the literal `accountName="Aniketh Pani"`. The comment in `ChatHome.tsx:221-225` claims "the name from the signed-in account", so the code comment is also wrong.

### 2. Every click on "New chat" creates another empty "New Chat" conversation that stays in the rail
- **Severity:** Medium
- **Area:** Rail / conversations
- **Journey:** J1 first launch
- **Steps:** From the home screen of an empty new chat, click **New chat** in the rail three times.
- **Expected:** Staying on the same empty draft; no new row until something is sent.
- **Actual:** Each click POSTs `/conversations` and adds a permanent "New Chat" row under Today (I had 4 identical "New Chat" rows within a minute). They never go away on their own.
- **Evidence:** Network: `POST /conversations` on each click (`12792.282`, `12792.295`); `GET /conversations` lists extra `turn_count: 0` "New Chat" entries; rail rows `New Chat ×4`.
- **Model-specific:** No.
- **Confidence:** High.

### 3. "Pick up where you left off" sends you to an empty "New Chat"
- **Severity:** Low
- **Area:** Home
- **Journey:** J1 first launch
- **Steps:** Click **New chat** twice (see #2). Look at the card at the bottom-left of home.
- **Expected:** The last conversation that has content.
- **Actual:** "Pick up where you left off — New Chat", which opens another empty chat.
- **Evidence:** Home page text `Pick up where you left off / New Chat`.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `App.tsx:114` picks `conversations.find((c) => c.id !== state.id)` with no `turn_count > 0` filter.

### 4. The rail's "Today" group means "last 24 hours", and message times have no date
- **Severity:** Low
- **Area:** Rail / transcript
- **Journey:** J1 first launch / J7 coming back to an older chat
- **Steps:** At 18:30 on Sep 24, open the rail. A chat created Sep 23 23:47 is under **Today**. Open it: messages are stamped "11:48 PM" with no date.
- **Expected:** Calendar-day grouping (Yesterday), and a date on messages that aren't from today.
- **Actual:** Yesterday's chat is filed under Today, and nothing in the transcript tells you it was yesterday.
- **Evidence:** `created_at 1790187440579` = Sep 23 23:47 IST; browser clock Sep 24 18:30 IST; rail group `Today`.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/RecentsPanel.tsx:129-136` `dayGroup()` uses `Math.floor((Date.now()-ms)/86400000) < 1`. `packages/ui/src/lib/groupByDay.ts` already does it right (with tests) but isn't used here.

### 5. Tool steps (including "saved to memory") vanish from the transcript after you reopen the chat
- **Severity:** Medium
- **Area:** Transcript persistence / memory
- **Journey:** J2 trip planning with preferences
- **Steps:** New chat → "I'm planning a 7-day trip to Kyoto… remember my preferences: vegetarian, nothing before 10am, 150 USD/day. Day 1 plan only." Watch the turn: four `remember — saved to memory` chips and four `read_workspace — no such workspace` chips. Click Memory → Manage memory, then click the Kyoto chat in the rail again.
- **Expected:** The same tool steps are shown when you come back.
- **Actual:** The reply shows only `[Stopped: too many tool steps in one turn.]`. The record that four memories were written is gone; `/turns/{id}/executions` returns `[]` and `/history` has `blocks: []`.
- **Evidence:** Live page text vs. page text after reopening; network `12792.363` `{"executions":[]}`, `12792.347` history.
- **Model-specific:** No (the chips exist live; only persistence is missing).
- **Confidence:** High.

### 6. A turn that hits the tool-step cap gives no answer, is stored as "completed", and offers no Retry
- **Severity:** Medium
- **Area:** Turn lifecycle
- **Journey:** J2 trip planning
- **Steps:** As #5. After ~75 s the reply becomes `[Stopped: too many tool steps in one turn.]`.
- **Expected:** Either the answer the tools were gathering, or a clear failure state with Retry / "continue without tools".
- **Actual:** No plan at all, only a bracketed internal message. History marks the turn `status: "completed"`, `error: null`. The only action on the message is **Copy reply** (copying the error string).
- **Evidence:** history JSON `12792.347`; accessibility tree shows only `Copy reply`.
- **Model-specific:** The looping is model behaviour (9b); the missing failure state and Retry are product.
- **Confidence:** High.

### 7. The context panel's "What Primnox remembers" doesn't update when the turn saves memories
- **Severity:** Low
- **Area:** Context panel / memory
- **Journey:** J2 trip planning
- **Steps:** Open the right panel's **Memory** tab before sending the Kyoto message. Watch while four `saved to memory` chips appear.
- **Expected:** The new memories appear in the panel.
- **Actual:** The panel keeps showing only the single older memory until you leave and come back; the Memory page shows "5 kept".
- **Evidence:** Page text during the turn vs. Memory page `5 kept`.
- **Model-specific:** No.
- **Confidence:** Medium-High.

### 8. Documents written in chat can't be opened, edited or downloaded anywhere, while the reply says they can
- **Severity:** Medium
- **Area:** Documents / Notes
- **Journey:** J3 draft a document and revise it
- **Steps:** New chat → "Draft a short document titled "Offsite agenda"… Save it as a document I can edit later." The reply says "You can download `offsite_agenda.md` from your workspace" and shows a document card. Try to click the card. Open **Notes** and select the note.
- **Expected:** The card opens the note; Notes offers edit and download (or the reply doesn't promise them).
- **Actual:** The card is plain markup (no button, no link). Notes shows the rendered text with no Edit, Download, version picker, or link back to the chat. The only way to change or get the file is to ask the model again.
- **Evidence:** Accessibility tree of the chat (only `Copy reply` is interactive on that message); Notes accessibility tree (only `Search notes` and the list item).
- **Model-specific:** The promise is model text; the missing controls are product.
- **Confidence:** High.

### 9. An internal workspace marker leaks into the reply text and is saved with it
- **Severity:** Low
- **Area:** Transcript / documents
- **Journey:** J3 document revisions
- **Steps:** In the Offsite agenda chat, send "Revision 1: … Update the same document, don't create a new one."
- **Expected:** A normal reply plus the document card.
- **Actual:** The reply ends with `[workspace ws_01a0d38b43e67000af731bcc513bd704 "Offsite Agenda" (markdown, v2) — 1 file stored]`, an internal id the user can't use. It is persisted in `assistant_message.text`, so it's there on every reload.
- **Evidence:** History `12792.811`, turn 2 `assistant_message.text`.
- **Model-specific:** Probably the model echoing a tool-result string, but nothing strips it.
- **Confidence:** High.

### 10. Older turns redraw their document card at the latest version, so the transcript rewrites history
- **Severity:** Medium
- **Area:** Transcript / documents / versions
- **Journey:** J3 document revisions
- **Steps:** Draft the Offsite agenda (v1). Ask for Revision 1 (v2). Click another chat, then back.
- **Expected:** Turn 1 still shows the v1 card it produced ("Welcome & Check-in", "Deep Work Block", "Drafted for Jane Test's team").
- **Actual:** Turn 1's card now says `offsite_agenda.md · v2` and shows v2's text, directly above turn 1's words describing v1. There's no way to see from the transcript what the first turn produced (only via History → Restore diff).
- **Evidence:** History JSON: both turns carry `workspaces: [{…, "version": 2}]`; page text of turn 1 after reopening. Later in the same chat, after a UI restore (v4) and one more edit (v5), turns 1–3 all showed `· v4`, including turn 3 whose text says "The Evening section now sits at the bottom" above a card with no Evening section, and whose own tool chip says `v3`.
- **Model-specific:** No.
- **Confidence:** High.

### 11. Home starter cards wipe whatever you already typed, and neither they nor the Tools menu put focus back in the composer
- **Severity:** Low
- **Area:** Home / composer
- **Journey:** J1 first launch, J4 report + deck
- **Steps:** On a new chat's home screen, type "photosynthesis in plants, with a diagram". Click the **Explain a concept** card. Then start typing.
- **Expected:** The lead-in is added in front of your text (as the Tools menu does), and the caret lands in the composer.
- **Actual:** The composer now holds only "Explain this concept simply: " (your text is gone, no undo), and focus stays on the card, so keystrokes go nowhere until you click the box. Tools → **Write a document** prepends correctly but also leaves focus on the Tools button.
- **Evidence:** `textarea.value` before/after; `document.activeElement` is the card button.
- **Model-specific:** No.
- **Confidence:** High (overwrite); Medium (focus, checked in a pane that wasn't painting, but no `.focus()` call exists).
- **Probable cause:** `frontend/src/app/views/ChatView.tsx:601` `onPickSuggestion={setDraft}` replaces the draft, whereas `insertLeadIn` (`:450`) prepends. Neither path focuses the textarea.

### 12. Two prices in one sentence are rendered as a math formula, and the dollar amounts disappear
- **Severity:** High
- **Area:** Reply rendering
- **Journey:** J5 research with follow-ups
- **Steps:** New chat → "I need a note-taking app for a small team. Give me exactly 3 options…". Then "Tell me more about the second option you mentioned: pricing tier names and one downside."
- **Expected:** "Starter ($12/user/mo), Pro ($20/user/mo), and Team ($36/user/mo)".
- **Actual:** Everything between the first two `$` signs becomes KaTeX inline math: the reply reads "Coda — pricing tiers are Starter (*12/user/mo),Pro(*20/user/mo), and Team ($36/user/mo)" with italic letters, spaces stripped and two dollar signs gone. Any reply quoting two prices in one paragraph (budgets, pricing, invoices) is corrupted.
- **Evidence:** `.katex annotation` text = `12/user/mo), Pro (`; page text shows one letter per line (𝑢 𝑠 𝑒 𝑟 …).
- **Model-specific:** No (any model that writes prices).
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/MarkdownMessage.tsx:180` uses `remarkMath` with its default `singleDollarTextMath: true` (added in 3efb5d0 "render replies fully … math"). Use `[remarkMath, { singleDollarTextMath: false }]` or require `\(...\)`/`$$`.

### 13. Global search only matches titles, although it says it searches chats, documents and files
- **Severity:** Medium
- **Area:** Search
- **Journey:** J7 coming back to an older chat
- **Steps:** Press **Search** in the rail (or Ctrl+K). Type "Fushimi" (in the Kyoto chat's replies), then "Roadmap" (in the Offsite Agenda document body), then "vegetarian" (in the Kyoto chat's first message and in a memory).
- **Expected:** The Kyoto chat and the Offsite Agenda document are found.
- **Actual:** "No matches" for Fushimi and Roadmap. "vegetarian" finds only the memory, not the chat whose first message contains it. Chats and documents are matched on title only; the chat title is the first message truncated at ~60 characters, so words later in that message are also unsearchable.
- **Evidence:** Search dialog text for each query.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `frontend/src/app/GlobalSearch.tsx:128-140`, `:178` filter with `has(c.title)` / `has(w.title)`; only memory goes to the backend search.

### 14. Files a tool creates don't show up in the turn or in the Files panel until you leave the chat and come back
- **Severity:** Medium
- **Area:** Transcript / context panel / files
- **Journey:** J4 PDF report then slide deck
- **Steps:** New chat → "Create a short PDF report (about one page) on the benefits of urban tree planting…". Wait for `run_python … ran successfully, created urban_trees.pdf · 1 file changed` and "Your PDF report is ready: urban_trees.pdf". Open the right panel's **Files** tab.
- **Expected:** A clickable `urban_trees.pdf` chip on the reply, and the file in Files.
- **Actual:** No chip in the reply (the only controls on it are Reasoning, the run_python details and Copy reply) and Files says "No files yet. Attach one, or ask for something to be made." After switching to Library and back, the chip appears and Context reads "1 message · 1 file".
- **Evidence:** Accessibility tree of the live turn vs. after reopening; Files panel text.
- **Model-specific:** No.
- **Confidence:** Medium-High (seen once live, on the PDF turn).

### 15. At a half-screen window width (~800 px) the conversation is squeezed into a ~200 px strip
- **Severity:** Medium
- **Area:** Layout / responsive
- **Journey:** J7 coming back to an older chat (window had been resized to 800×450)
- **Steps:** Open any chat with the context panel open (its default) in an 800 px wide window, e.g. a Windows half-screen snap on a 1600 px display.
- **Expected:** The context panel (and/or the rail) collapses or overlays so the transcript keeps a readable width.
- **Actual:** Rail ≈296 px + context panel 300 px leave the transcript ≈200 px: four words per line, a horizontal scrollbar under the messages, the composer wraps its placeholder over three lines, the send button sits outside the composer box, and the top bar loses the search field and theme button.
- **Evidence:** Screenshot at 800×450; `main` 504 px wide of which `aside` is 300 px. At the same 450 px height the rail's chat list scroll area is **0 px tall** (`scrollHeight 864`): scrolling the rail to the bottom shows Memory and then the account row, with no chats at all, so the only ways back to a chat are Search or "Pick up where you left off".
- **Model-specific:** No.
- **Confidence:** High.

### 16. "Incognito, nothing is saved" — but the incognito chat, with its personal data, is saved and offered back to you
- **Severity:** High
- **Area:** Privacy / incognito
- **Journey:** J6 privacy with fake personal data
- **Steps:** Rail → Chats **⋯** → **New incognito chat**. Send "My colleague John Sample (john.sample@example.com, +1-555-0199) is joining the offsite. Please remember his email…". The context panel says "1 message · incognito, nothing is saved". Click **New chat**. Reload the page.
- **Expected:** Leaving (or at least reloading) discards the incognito chat; it's never suggested elsewhere.
- **Actual:** The "Incognito" row stays in the rail under Today, survives a full reload, and home's **Pick up where you left off** card now points at "Incognito". Opening it shows the full message with the name, email and phone. It only goes away if the user finds **End incognito chat** in the title menu.
- **Evidence:** Rail rows after reload (`"Incognito"` third); home text `Pick up where you left off / Incognito`; transcript after reopening.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `App.tsx:114` `resumeConversation` doesn't skip `incognito` conversations; nothing calls `onEndIncognito` when you navigate away.
- **Not tested:** I didn't press End incognito chat (permanent delete).

### 17. In incognito, asking it to remember something burns the whole turn with no explanation
- **Severity:** Medium
- **Area:** Incognito / tools / turn lifecycle
- **Journey:** J6 privacy
- **Steps:** As #16.
- **Expected:** A reply saying memory is off in incognito (ideally the `remember` tool isn't offered at all).
- **Actual:** Eight `remember — incognito` chips in a row, then `[Stopped: too many tool steps in one turn.]`. No answer; the user is never told why nothing was remembered.
- **Evidence:** Page text of the turn.
- **Model-specific:** Partly — the retry loop is the 9b model; the product still offers `remember` in incognito and returns a bare "incognito" refusal the model doesn't understand.
- **Confidence:** High.

### 18. The home greeting overlaps the "Ideas / Tools / Memory / In action" caption at common widths
- **Severity:** Low
- **Area:** Home layout
- **Journey:** J1 first launch
- **Steps:** Open a new chat in a window 1180–1300 px wide (context panel closed, as it is on home).
- **Expected:** The caption stays clear of the heading.
- **Actual:** "Aniketh." runs into "IDEAS / TOOLS". At 1190 px the name ends at x=1003 while the caption starts at x=955 (48 px overlap); at 1280 px it still overlaps by 2 px. A longer name would be worse.
- **Evidence:** Screenshot at 1190×800; element rects.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `ChatHome.tsx:190` `edgeTop` is absolutely positioned (`right: 140px`) and only hidden below 1180 px (`WIDE`, `:42`), independent of the heading's width.

### 19. Models → Mission control reports "100% Finished" next to "Stopped 1"
- **Severity:** Low
- **Area:** Settings / Models
- **Journey:** J8 changing settings mid-conversation
- **Steps:** After a turn has hit the tool-step cap (#6), open Settings → Models.
- **Expected:** The "Finished" rate reflects turns that were stopped or failed.
- **Actual:** "14 Turns today · 100% Finished" while "This session" in the same card shows "Stopped 1". The earlier `[I couldn't read the tool call…]` turns also count as finished.
- **Evidence:** Settings → Models page text.
- **Model-specific:** No.
- **Confidence:** Medium (the rate is computed server-side; the label is what's wrong for a user).
- **Probable cause:** `frontend/src/app/settings/MissionControl.tsx:130-134` labels provider `success_rate` as "Finished".

### 20. Settings says "shell commands ask", but shell commands run without asking
- **Severity:** Critical
- **Area:** Permissions / Settings
- **Journey:** J8 changing settings mid-conversation (and the shell-prompt check)
- **Steps:** Fresh data folder, nothing changed in Settings. Open Settings → Advanced: **Permissions** shows **Ask for shell only** selected, with "Sandboxed code runs on its own; shell commands ask." In a chat, send "Run a shell command that lists the files in your workspace folder…".
- **Expected:** A permission prompt before `run_shell` (which I would deny).
- **Actual:** No prompt. Two `run_shell` calls (`dir`, then `cd / && dir`) are marked **Allowed automatically · allow_auto**. That shell tier says "network: balanced · can reach: desktop, documents, downloads". Both happened to exit 1; nothing asked first.
- **Evidence:** Tool chips in the turn; `GET /settings` → `effective["sandbox.auto_approve"] = ""`.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** When the setting is unset the UI shows `'safe'` (`frontend/src/app/settings/AdvancedTab.tsx:116` `value('sandbox.auto_approve') || 'safe'`), but the backend's default is `all` (`backend/primnox2/tools/permissions.py:53` `os.getenv("PRIMNOX2_AUTO_APPROVE", "all")`). The UI misreports the one setting that decides whether generated shell code needs your OK.

### 21. Changing Permissions to "Always ask" has no effect: tools keep running automatically
- **Severity:** Critical
- **Area:** Permissions / Settings
- **Journey:** J8 changing settings mid-conversation
- **Steps:** Settings → Advanced → **Always ask** ("Every tool that can change something asks first") → **Save** (`PATCH /settings` stores and reports `sandbox.auto_approve: "off"`). Go back to the PDF chat and send "Use Python to compute 17 * 23 and tell me the result."
- **Expected:** A permission prompt before `run_python`.
- **Actual:** `run_python … Allowed automatically · allow_auto`, answer "391". No prompt, and no "restart required" note on the setting. (I set it back to **Never ask**, which matches the instance's real behaviour, right afterwards.)
- **Evidence:** PATCH response `12792.1703` (`effective … "off"`); tool chip on the next turn.
- **Model-specific:** No.
- **Confidence:** High.
- **Probable cause:** `backend/primnox2/tools/permissions.py:53` reads `PRIMNOX2_AUTO_APPROVE` once into a module constant at import, and `:128-129` checks that constant; the settings service (`settings/service.py:44`) only maps the key to the env var, so a runtime change is never seen.

### 22. "What this conversation established" stays empty, so "Disagrees with memory" never fires
- **Severity:** Medium
- **Area:** Conversation graph / memory contradictions
- **Journey:** J2 trip planning → J7 coming back to an older chat
- **Steps:** In the Kyoto chat (6 turns: dates, vegetarian, 10am starts, budget, two day plans), open the right panel → **What this conversation established**, press refresh. Then send "Change of plan: my budget is now 120 USD per day, not 200." (memory says 200).
- **Expected:** The graph shows the trip, places and decisions; the panel shows "Disagrees with memory … Forget the old memory".
- **Actual:** "Nothing to draw yet. This conversation has not established anything yet. Entities, files and decisions appear here as you discuss them." `/contradictions` returns `[]`. The model replies "Your daily budget is now 120 USD per day" but memory still says 200, so any new chat will use 200 and nothing tells the user.
- **Evidence:** `GET /knowledge/scopes` lists conversation graphs only for chats that produced files (PDF chat 2 nodes, Offsite 3 nodes); none for the Kyoto chat. `12792.1621` `{"contradictions":[]}`. Memory page still "Budget is 200 USD per day".
- **Model-specific:** Possibly partly (if extraction is model-driven), but the empty-state copy and the silent memory/conversation split are product.
- **Confidence:** Medium-High.

### 23. Tools settings rate desktop keystroke and click tools as "low risk"
- **Severity:** Low
- **Area:** Settings / Tools
- **Journey:** J8 settings
- **Steps:** Settings → Tools.
- **Expected:** Tools that type or click in the user's real windows are rated at least medium.
- **Actual:** `type_into`, `press_keys`, `click_at`, `click_element`, `scroll_window`, `replay_workflow` and `forget_memory` are all "low risk", the same as `read_page`. Only `control_window` and `run_shell` are high. The list shows raw function names (`click_at`) and has no enable/disable controls.
- **Evidence:** Settings → Tools text (33 tools, risk labels).
- **Model-specific:** No.
- **Confidence:** Medium (they need a `control_window` grant first, but the label is what the user sees).

