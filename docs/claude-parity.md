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
| Sidebar rows 34px, 14px text (report: 32px) | Left, within 2px |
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

## Known gaps
- The report suggests a ~32px new-chat greeting; Primnox uses 50px by the user's own choice.
- `tests/hunt2.test.tsx` (h02) and one or two others fail only in full-suite runs under load; each passes alone.
- Backend: `test_code_race.py` and `test_sandbox_bubblewrap.py` do not collect on Windows;
  `test_context_used.py` and `test_v2_scenarios.py::test_27` (context budget, compaction) fail with or without
  the incognito change to `context/service.py`; not yet checked against the untouched base commit.
- Full backend run (4895 passed): `test_study_lessons` (1) and `test_terminal_tabs` (3) failed once, but pass when
  rerun together (102 passed). They look order- or load-dependent and sit in code the parity work did not touch.
  The two context-budget tests above also passed in that full run, so they are intermittent.
