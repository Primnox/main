# Claude parity: what the "Claude in full depth" report asked for, and where Primnox stands

Source: `Claude in full depth.md` (8,258 lines). Branch `feature/speed-and-polish`.
"Done" means built, tested and committed. "Already there" means Primnox did it before this pass.
"Not applicable" means it describes Anthropic's servers, billing or MCP, which a local app does not have.

## Composer and chat
| Item | Status |
|---|---|
| Ctrl/Cmd+Enter stops the reply and sends now; queued "Send now" | Done |
| Ctrl/Cmd+Up (and Up) brings back the last message | Done |
| Ctrl+, opens Settings | Done |
| 20-file cap per message, with a notice | Done |
| Text fields at least 16px on touch screens (no iOS zoom) | Done |
| Phone composer keeps attach, tools, model and Send on one row | Done |
| Streaming markdown: open bold, code and strike closed while drawing | Done |
| Continue button on a reply cut off by length | Already there |
| Continue button on the tool-step limit | Done |
| "Nothing new for N seconds" notice | Done |
| IME-safe Enter, queued follow-ups, draft restore, slash menu | Already there |

## Memory and privacy
| Item | Status |
|---|---|
| Never save card/bank numbers, government IDs, criminal history, immigration status | Done |
| Sensitive topics (health, religion, politics, orientation) only when opted in | Done |
| Pause memory (kept, not used, not added to) | Done |
| Memory off for a single chat, chosen before the first message | Done |
| Incognito neither reads nor writes memory | Done |
| Search and reference chats switch; scoped to the project | Done |
| Delete dialogs say remembered facts stay in Memory | Done |
| Web fetch refuses URLs carrying a username or password | Done |
| Fetch refuses private and loopback addresses, checks every redirect | Already there |

## Screens
| Item | Status |
|---|---|
| Library: 48px rows, times on repeated names, PowerPoint icon | Done |
| Settings: centred column, serif replies, reduce motion, break reminders, notifications switch | Done |
| Sidebar: Show all / last 7 days / last day (remembered) | Done |
| Sidebar rows 32px, 14px text | Done |
| Sidebar account row shows the first name; wordmark spacing 0.14em | Done |
| Rail folds to icons while Settings is open; toggle and Ctrl+B still work | Done |
| Library image files show a thumbnail | Done |
| Context-overflow message says what to do next | Done |
| Retry the newest reply with another saved model | Done (backend route reads `model_profile`) |
| Export all chats as one Markdown file (Privacy & Security); Memory Export button | Done |
| Long code blocks: Copy code at the bottom too | Done |
| A turn stopped before any reply offers Try again | Done |
| Easier reading: Atkinson Hyperlegible, OpenDyslexic or Verdana | Done (both fonts bundled, loaded on demand) |
| Page and panel motion shortened; reduced-motion honoured | Done |
| Calendar rejects an end before the start | Done |
| Approval card keys (Ctrl+Enter allows, Esc denies) | Done |
| Search boxes without a label now have one | Done |
| Artifact Duplicate | Done |
| Faster first load (lazy views), chat history preloaded on hover | Done |

## Not applicable (Anthropic servers, billing, MCP)
Usage windows and plan limits, usage credits, API retries and 4xx/5xx tables, prompt caching prices,
Files API, MCP connectors and their permission prompts, computer use API, sandbox internals,
organization retention settings, image resizing and token costs (Primnox reads images with local OCR).

## Part-by-part audit (second pass)
Checked against the code or the running app. "Matches" means every concrete behaviour I could test is there.

| Report part | Result |
|---|---|
| FE 1 Composer: shortcuts, drafts, long paste, attach limits, Esc order, queued sends | Matches |
| FE 1.8-1.9 Dictation and voice mode | Partly: a lesson's questions can be asked out loud, turned into words on this computer (`voice/hearing.py`, one 300 MB download). The chat composer has no microphone yet, and there is no voice mode |
| FE 2 Chat screen: thinking timer, streaming, jump button, message actions, branches, math, feedback, read aloud | Matches |
| FE 2 "A dismissed notice stays dismissed" | Fixed (was missing) |
| FE 3 Artifacts: panel, versions, Duplicate, error fix-up | Matches. Publishing and sharing roles are Anthropic-server features and not applicable |
| FE 4 Sidebar, search, projects, incognito | Matches, except the project memory switch, which is now added. Pinned list now caps at 20 with "Show more" |
| FE 5 Settings: appearance, memory controls, wellbeing | Matches. Fonts: Atkinson Hyperlegible and OpenDyslexic are bundled for easier reading, plus a serif option for replies |
| FE 6 Notifications | Matches (finish notices, scheduled-task failures, wellbeing) |
| FE 7 Error banners | Usage-limit banners not applicable. The "too long" wording is not reproduced |
| FE 8 Phone and desktop | Matches for layout; widgets, Siri and Watch are not applicable |
| FE 9 Accessibility: finish announcer, landmarks, labels | Matches. High-contrast stylesheet was missing and is now added |
| BE 1-14 (receiving, context, streaming, stop reasons, retries, stop, reconnect, saving, titles) | Primnox has its own equivalents: failure classification, Retry-After waits, a stall watchdog, fallback models, auto titles |
| BE 15-26 (compaction, memory, search, projects, skills, incognito, deletion) | Matches after the memory work above |
| Tools 1-6, 10-12 | Matches (tool loop, web search and fetch, citations, sandbox, file creation, memory, injection guard, uploads) |
| Tools 9 Research | **Added** as a skill and a /Research command; it plans, searches each question, checks and writes with sources, but it is one agent, not a team |
| Tools 7, 8, 13-16 MCP, computer-use API, vision tokens, Files API | Not applicable |
| Servers (Part 4 of the report) | Describes Anthropic's infrastructure; not applicable |

Not verified line by line: the report is 8,258 lines and large parts of it describe Anthropic's servers,
billing and plans. I checked every part that names a behaviour a local app can have.

## Known gaps
- The new-chat greeting is now 32px, as the report measures it (it was 50px).
- `tests/hunt2.test.tsx` (h02) and one or two others fail only in full-suite runs under load; each passes alone.
- Backend: `test_code_race.py` and `test_sandbox_bubblewrap.py` do not collect on Windows;
  `test_context_used.py` and `test_v2_scenarios.py::test_27` (context budget, compaction) fail with or without
  the incognito change to `context/service.py`; not yet checked against the untouched base commit.
- Full backend run (4895 passed): `test_study_lessons` (1) and `test_terminal_tabs` (3) failed once, but pass when
  rerun together (102 passed). They look order- or load-dependent and sit in code the parity work did not touch.
  The two context-budget tests above also passed in that full run, so they are intermittent.
