# Bug hunt (2026-12-18)

Bugs found across Primnox (backend, desktop app, Code, Chat, models), numbered in the order found, each with what was
done. The Code UI sweep of the same day is separate: `docs/code-ui-sweep.md`.

## The context window and the model

1. A reply that names its own model (a chat's model, a race's models) had its prompt sized for the active model's window
   whatever it ran on: a DeepSeek (64K) reply was packed as for Gemini (1M), and the reverse left most of a large window
   unused. `context.build` and `budget_for_model` take the reply's `model_profile` (`context/service.py`, the scheduler).
2. The `context.used` event said where the window figure came from ("provider" or "estimate") for the active model, not the
   reply's. It names the reply's.
3. Code's context meter showed the last reply's window, so after switching to a model with another window it stayed on
   the old one until the next reply. A switch reads the window again (`MODEL_CHANGED` from the model picker), and the
   meter says what the next request would use.
4. The model picker let a failed switch become an unhandled rejection: nothing on screen, and the check stayed on the model
   you chose though it was not in use. The list is read again, so it shows the model actually in use.

## Usage limits

5. Antigravity's weekly and five-hour limits were shown nowhere: Primnox never asked `agy usage`, so hitting one was the
   first sign. The usage panel shows what is left of each and when it refills (`GET /limits`,
   `cli_connections.quota`).
6. Asking takes as long as agy's start-up (7 s), which would have held the panel. The answer is kept two minutes, an older
   one is given at once while a newer one is asked for in the background, and it is read at launch when Antigravity is
   the model in use.
7. Today's spend for paid models, against its limit, was only in Settings › Models. The usage panel shows it with the
   subscriptions' limits.

## Slow work on the event loop

Each of these routes was `async def` and never awaited, so its work ran on the event loop and every reply's stream and
every other request waited for it (CLAUDE.md: slow work off the event loop). Each is a plain `def` now, which FastAPI runs
on a worker thread; `tests/test_routes_off_the_loop.py` keeps them there.

8. `health`: /health: its first call runs icacls over the whole Python folder (supervisor.available_backend).
9. `list_conversations`: the chat list.
10. `search`: search through every message (a LIKE over all of them).
11. `history`: a conversation's whole history with its files and artifacts.
12. `list_assets`: the file list.
13. `benchmark_report`: a benchmark report read from disk.
14. `list_tools`: the tool list, which asks each tool whether it is available.
15. `model_health`: model health, which scores the whole routing chain.
16. `model_capabilities`: model capabilities for every saved profile.
17. `list_memories`: the memory list and search.
18. `recheck_memories`: the memory recheck over every live memory.
19. `apply_memory_recheck`: applying that recheck.
20. `delete_all_memories`: deleting every memory.
21. `vault_disable`: turning the vault off (keychain calls).
22. `knowledge_scopes`: knowledge scopes, which list every conversation.
23. `knowledge_graph`: the knowledge graph.
24. `session_events`: a Code session's event log (up to its cap of rows, each parsed).
25. `session_checkpoints`: a Code session's checkpoints.
26. `session_instructions`: a project's instruction files, read from disk.
27. `delete_event`: deleting a calendar event.

## Failures that looked like success

These swallowed their failure (`.catch(() => undefined)`): what the person did had not happened, and nothing said so.
They now raise a line at the foot of the window with what failed and why (`lib/notice.ts`, `NoticeHost`).

28. Ending an incognito chat.
29. Deleting the open chat from its menu.
30. Unpinning an artifact from the pinned list.
31. Pinning or unpinning a chat in Recents.
32. Moving a chat to a folder from its menu.
33. Deleting several chats at once: each failure was dropped, so a chat still listed looked missed. It says how many could
    not be deleted.
34. Archiving several at once: the same. It says how many could not be archived.
35. Dragging a chat into a folder.
36. "Load again" on the chat list.
37. Refreshing the list after bringing an archived chat back.
38. Deleting a chat from Recents after confirming.
39. Removing a skill.
40. Leaving a file being edited: the save of its changes could fail with nothing said, and the changes were lost.
41. Taking a queued message out of the queue.
42. Deleting a Study course took it off the screen even when the delete failed, so it came back later. It leaves only
    once it is gone.
43. Deleting the failed lesson after starting it again.
44. Removing a branch from a lesson was shown at once and not put back when it failed. It is put back.
45. Deleting a note from a lesson: the same.
46. Deleting a lesson left the screen even when the delete failed. It leaves only once it is gone.
47. Changing what a lesson keeps.

## Text encoding

48. The slide extractor skill (`skills/frontend-slides/scripts/extract-pptx.py`) printed slide titles to stdout. Run from a
    Code session, where Python on Windows writes a pipe in cp1252, a title with an emoji or non-Latin text raised
    UnicodeEncodeError after the work was done. Its output is UTF-8.

## Where this stopped

The hunt was stopped at 48 on request. Not yet done: the full backend and frontend test runs, and the remaining scans
(frontend error wording, unhandled promise rejections in non-action code, date-bound tests such as `tests/desk.test.tsx`).
