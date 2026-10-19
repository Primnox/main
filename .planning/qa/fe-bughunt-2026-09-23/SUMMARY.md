# Front-end bug hunt: merged results (stopped 2026-09-24 19:15 IST)

Four Claude testers drove the app through the Browser pane only. Each had a different local model behind it:

| Tester | Model | Focus | Raw findings |
|---|---|---|---|
| Opus 5.5 | huihui qwen3.5 9B | End-to-end tasks | 23 |
| Opus 5.5 | qwen3.5 0.8B | Edge cases, a11y, responsive | 24 |
| Sonnet 5 | huihui qwen3.5 9B | Chat core | 10 |
| Haiku 4.5 | gemma4 26B | Everything outside chat | 5 |

**Result:** 62 raw findings became 43 real bugs after merging 8 duplicates. The rest:
- 3 are missing features;
- 3 are unconfirmed;
- 5 were rejected as test-setup artifacts or not reproducible.

The target was about 50 per tester; the real yield was 5–24.

Source references are to the `test/fe-eval` worktree, which matches `feature/primnox-new-ui` apart from two harness patches (`crs.ts` `?api=` and `app.py` extra origins).

**What "verified" means below:**
- "Source-confirmed": I checked the cited line myself.
- "Re-run": I reproduced it in my own tab.


## Status (2026-09-25): all 43 fixed on `fix/fe-bughunt`, which is unmerged

The fixes are on branch `fix/fe-bughunt` (worktree `.worktrees/fe-bughunt`), which is stacked on `fix/chat-bughunt`.
- Commits: 5372514 (backend), 08787d0 (frontend) and 5fb5374 (test).
- Tests:
  - `backend/tests/test_fe_hunt.py`: 15 tests.
  - `frontend/tests/fe-hunt.test.tsx`: 18 tests.
  - The existing chat-hunt suite: 16 tests, still passing.
  - I broke four fixes on purpose (prices, drafts, the tool-made file announcement, and the name rule), and their tests failed each time.
- Full backend suite: 1,510 passed. The 6 failures are all known and not from this work:
  - corpus label;
  - graph-reaches-prompt;
  - the three PDF upload tests, which are the worker-ordering flake fixed on `fix/graph-dot-path` and pass when run alone;
  - the name-sentence test, which was mine and is now fixed.
- **Checked live** in the running app (9B model):
  - prices render as text;
  - Reasoning survives a reload;
  - focus stays in the composer after the first send;
  - no list warnings;
  - layout at 375px, 800px and 1004px.

**Partial:**
- **#14:** documents now open in Notes and download. Editing is on `feature/integrations`, also unmerged.
- **#6:** was fixed on `fix/chat-bughunt`, which this branch includes.
- **#42:** "Read a web page" now appears only when `fetch_url` exists. The Agent Reach work will provide it.

## Critical

1. **Settings says "Ask for shell only", but shell commands never ask.**
   - `run_shell` ran with "Allowed automatically · allow_auto" on a fresh install.
   - Cause:
     - the UI shows `'safe'` when nothing is stored (`frontend/src/app/settings/AdvancedTab.tsx:116`);
     - the backend's default is `"all"` (`backend/primnox2/tools/permissions.py:53`).
   - Found by: Opus-9B #20 and Opus-tiny #1. Source-confirmed.
2. **Changing Permissions to "Always ask" does nothing until a restart,** although the page says "Saved. Applies from the next message."
   - `AUTO_APPROVE` is read once at import (`permissions.py:53`) and checked at `:128`.
   - Together with #1, the user can't turn on prompts at all without restarting.
   - Found by: Opus-9B #21 and Opus-tiny #2. Source-confirmed.

## High

3. **Incognito isn't incognito.**
   - The "Incognito" chat stays in the rail, survives a reload, and the home "Pick up where you left off" card offers it, with the name, email and phone in it.
   - Nothing ends it when you navigate away. `App.tsx:114` doesn't skip incognito chats.
   - Found by: Opus-9B #16. Source-confirmed at `:114`.
4. **The composer draft follows you to other chats, including from Incognito into a saved chat.** Pressing Enter sends it to the wrong conversation.
   - `ChatView.tsx:224` has `useState('')` with no `key` on `<ChatView>` (`App.tsx:155`).
   - Found by: Opus-tiny #20. Source-confirmed.
5. **Two dollar amounts in one paragraph render as KaTeX math.** "$12/user/mo), Pro ($20" becomes italic letters, with the spaces and `$` signs gone.
   - `MarkdownMessage.tsx:180` uses `remarkMath` with its default `singleDollarTextMath: true` (from 3efb5d0).
   - Found by: Opus-9B #12 and Opus-tiny #8. Source-confirmed.
6. **Every user is greeted as "Aniketh",** and the rail shows "Aniketh Pani — Connected".
   - `App.tsx:132` and `:165` pass the literal `accountName="Aniketh Pani"`.
   - Found by: Opus-9B #1. Source-confirmed.
7. **Narrow windows squeeze the chat.** The rail and context panel never collapse:
   - at 800 px (half-screen snap), the transcript is about 200 px wide and the rail's chat list is 0 px tall;
   - at 375 px, the transcript is 79 px wide.
   - Found by: Opus-9B #15 and Opus-tiny #17.

## Medium

8. **A turn that hits the tool-step cap gives no answer.**
   - It shows only the bare text `[Stopped: too many tool steps in one turn.]`.
   - It's stored as `completed`, and there's no Retry.
   - Found by: Opus-9B #6 and Opus-tiny #5.
9. **Identical repeated tool calls aren't caught.** The 0.8B model created 7 identical workspaces and ran the same Python 8 times. Only the step cap stopped it. Found by: Opus-tiny #4.
10. **Incognito still offers `remember`.** The model retried it 8 times, then hit the cap, with no explanation. Found by: Opus-9B #17.
11. **Every "New chat" click creates another empty "New Chat" row.**
    - Rows persist and pile up.
    - "Pick up where you left off" then points at an empty chat (`App.tsx:114` has no `turn_count` filter).
    - Found by: Opus-9B #2 and #3, and Opus-tiny #3.
12. **Tool steps vanish when you reopen a chat,** including the "saved to memory" chips. `/executions` returns `[]`. Found by: Opus-9B #5.
13. **"Reasoning" sections vanish after a page reload.** Switching chats in the app keeps them. Found by: Sonnet #9.
14. **Documents written in chat can't be opened, edited or downloaded.**
    - The card isn't clickable.
    - Notes shows no Edit or Download button.
    - The reply promises both.
    - Found by: Opus-9B #8.
15. **Older turns redraw their document card at the latest version.** The transcript rewrites what earlier turns produced. Found by: Opus-9B #10.
16. **Files a tool creates don't appear** on the reply or in the Files panel until you leave the chat and come back. Found by: Opus-9B #14.
17. **Global search matches only titles,** though it says it searches chats and documents (`GlobalSearch.tsx:128-140`). Found by: Opus-9B #13.
18. **"What this conversation established" stays empty,** so the "Disagrees with memory" warning never fires. The budget changed in chat while memory kept the old one. Found by: Opus-9B #22.
19. **Single newlines collapse.** "One per line" lists render as one paragraph because `remark-breaks` is missing. Found by: Opus-tiny #6.
20. **The permission card flattens code onto one line.** The Python indentation is lost, and the footer shows the raw id `allow_auto` (`packages/ui/src/components/FluentTurnBlocks.tsx:124`). Found by: Opus-tiny #7.
21. **Ctrl+K results can't be chosen with the keyboard.** The arrow keys and Enter do nothing. Found by: Opus-tiny #10.
22. **A chat archived in another tab keeps receiving messages in hidden state,** and the header flips to "New Chat". Found by: Opus-tiny #14.
23. **The Tools menu and starter cards mishandle focus and your draft.**
    - Focus stays on the button, so typed text lands before the template (once, the URL was lost from the sent message).
    - Starter cards replace what you had typed (`ChatView.tsx:601` vs `:450`).
    - Found by: Opus-9B #11 and Opus-tiny #21.
24. **At ≤375 px, the header's theme and panel toggles, and the panel's Close button, are off-screen.** Found by: Opus-tiny #18.
25. **Rename pre-fills the title truncated with a literal "…",** because the title is truncated in the stored data. Pressing Enter saves the truncation. Found by: Sonnet #4.
26. **At about 1000 px, the top-bar search button is unclickable** because the context panel covers it.
    - Button at x 772–912; panel at x 700–1000.
    - `elementFromPoint` hits the panel.
    - Found by: Sonnet #6. Re-run.

## Low

27. **Date handling:** "Today" means the last 24 hours (`RecentsPanel.tsx:129` `dayGroup`), and message times have no date. `packages/ui/src/lib/groupByDay.ts` already does this right. Found by: Opus-9B #4.
28. **The context panel's memory list doesn't update** when a turn saves memories. Found by: Opus-9B #7.
29. **An internal marker leaks into the stored reply text:** `[workspace ws_… (markdown, v2) — 1 file stored]`. Found by: Opus-9B #9.
30. **At 1180–1300 px, the home greeting overlaps the caption** (`ChatHome.tsx:190`). Found by: Opus-9B #18.
31. **Mission control shows "100% Finished" next to "Stopped 1".** Found by: Opus-9B #19.
32. **The desktop typing and clicking tools are rated "low risk".** Found by: Opus-9B #23.
33. **Right-to-left text is laid out left-to-right,** and truncated RTL titles lose their first words. Found by: Opus-tiny #9.
34. **The Ctrl+K dialog has no accessible name,** and its input is unlabelled. Found by: Opus-tiny #11.
35. **Closing Ctrl+K drops focus to `<body>`.** Found by: Opus-tiny #12.
36. **The Ctrl+K search box fills only 40% of the dialog,** and its placeholder is cut off. Found by: Opus-tiny #13.
37. **A reply cut short with Stop has no "stopped" marker.** Found by: Opus-tiny #15.
38. **An empty local-model reply is blamed on "a rate limit".** Found by: Opus-tiny #16.
39. **On load, the app flashes an empty "New Chat" screen with a disabled composer** before restoring the last chat. Found by: Opus-tiny #19.
40. **Sending the first message from home drops focus to `<body>`.** Found by: Opus-tiny #22.
41. **The slash-command menu has no ARIA,** so screen readers don't see it. Found by: Opus-tiny #23.
42. **Tools → "Read a web page" is offered, but no tool can fetch a URL.** Found by: Opus-tiny #24.
43. **Fluent List grid-role warnings (82+ in the console):** rows have no `gridcell`. Found by: Haiku #2, and seen by Sonnet.

## Missing features (not bugs)

- No way to edit a sent message or regenerate a good reply; only failed turns get Retry (Sonnet #3).
- No `@` mention menu (Sonnet #7).
- No "jump to latest" button (Sonnet #10).

## Unconfirmed

- **The table and task list were drawn twice in one reply** (Sonnet #2). This is probably the 9B model repeating itself: the same session produced 20 copies of one sentence.
- **A quick second message echoed the first reply** (Sonnet #8). It might be a race, or the model riffing on its previous answer. It wasn't reproduced cleanly.
- **The Rename dialog ignored Cancel for about 5 clicks** (Sonnet #5). This matches the known Browser-pane stalled exit animation. It wasn't re-run.
- **A lead, not checked:** Sonnet saw "hundreds" of `/tasks`, `/models`, `/settings` and `/health` polls within minutes.

## Rejected

The testers shared one Browser pane. Haiku's clicks landed in Sonnet's tab, which was on backend 4111, not Haiku's own 4112. The evidence:
- Haiku's "Python basics PDF" chat turned up on 4111.
- Sonnet saw Settings, Calendar and Library open by themselves, and those are exactly the pages Haiku was testing.
- A tab opened with `?api=…4112` shows 4112 correctly (I re-ran it).

That accounts for these five:
- **Sonnet #1, "the composer loses focus and the app navigates away" (reported as Critical):** another tester's clicks.
- **Haiku #3, "Settings shows the wrong backend":** another tester's tab.
- **Haiku #1, "the Appearance tab closes Settings":** I re-ran it, and it switches tabs fine.
- **Haiku #5, "Projects does nothing":** I re-ran it, and it opens Projects.
- **Haiku #4, "memory shows personal data unscrubbed":** by design. It's the user's own data, stored on the device.
