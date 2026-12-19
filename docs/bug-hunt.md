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

## Worktrees for Code sessions

49. A second session with the same worktree name failed when the first worktree's folder had been deleted: only the folder
    was checked, and its branch `primnox/<name>` was still there. Both are checked now (`coding/project.py::add_worktree`).
50. A repository with no commits failed with git's "invalid reference: HEAD". It says to commit once first.
51. Any other git failure went to the person as git's own stderr line ("fatal: …") after "Couldn't make a worktree:". It is
    a sentence now. `tests/test_worktree_names.py`.

## Answers for a screen already left

Each of these fetched when its session or course changed but never dropped the answer for the one left behind. Switch
while a request was still out and the older answer could land last, showing the other session's or course's data.
`tests/stale-answers.test.tsx`.

52. Code's project settings, Agents tab: another session's agents. It also kept the last session's list (or error) up
    until the new one came; it shows loading instead.
53. The session summary dialog: another session's instruction files, rules count and commands.
54. The command rules dialog: another session's rules.
55. The Changes pane: whether the pull-request button shows was decided by another session's answer.
56. Code's context meter after a model switch: another session's figures.
57. Study, a course's material list: another course's material.
58. Study, the two-second refresh while material is being read: the same, from a timer that outlived its course.

## Errors that were not sentences

59. Restoring a workspace version with a version that isn't a number ("two", null) was an HTTP 500. It says to pick a
    version number, as restoring a file's version already did.
60. Restoring a workspace version rewrote its files on the event loop. It runs on a worker thread.

These sent an OSError's own text as the `detail`, which the person sees as-is: "[Errno 13] Permission denied:
'C:\…\CLAUDE.md'". `coding/routes.py::_said` turns it into a sentence (not allowed, not there any more, or could not read
or write) and passes Primnox's own sentences through. `tests/test_route_errors_are_sentences.py`.

61. Code's "#" remember.
62. Reading the project's or your own instructions file in the memory editor.
63. Saving it.
64. Installing a Code plugin.
65. Updating, turning on or turning off a Code plugin.

## Waits with no end

66. Code's one-shot terminal command, past its two minutes: after taskkill it waited on the output with no limit. A process
    started detached escapes taskkill's /T and keeps the pipe open, so the request and its worker thread waited forever.
    The wait is five seconds now.
67. The taskkill in that same path had no limit either.
68. The review hook (`primnox review`) ran git with no timeout and with prompts allowed, so a git waiting on a lock or a
    credential held the commit behind it forever. It stops after a minute and never prompts.
69. Without git installed the review hook raised FileNotFoundError past the code that handles git failures. It says git
    isn't installed. (The sandbox's own taskkill after ending its job object is bounded too.) `tests/test_bounded_waits.py`.

## "1 rules"

70. Code's doctor said "1 rules, 1 hooks in force." It counts each (`coding/doctor.py::_count`).
71. The doctor's waiting row said "adds 1 rule or hooks". It says "1 rule or hook" or "3 rules or hooks".
72. Mission Control said "1 models offered" for a provider with one model; the benchmark said "0 of 1 tasks".

## Times

73. An artifact's timeline gave a version's day without its year, so a version from last December read "3 Dec", the
    same as one from this December. It names the year when it isn't this one.
74. Projects had its own "ago", which said "in 3 minutes" when this PC's clock was a little behind, "this minute" for a
    change just made, and "340 days ago" where a date can be placed. It uses `lib/ago` like the rest of the app.

## Secrets left behind

Each deletion from the Windows keychain caught every failure as "it was never stored". A locked or unreachable keychain
was swallowed the same way, so the secret stayed on the PC while the app said it was gone. Only "never stored" is ignored
now; a refusal is logged and reported (`settings/models.py::forget_secret`, `tests/test_forget_secret.py`).

75. Removing a model profile's API key: `set_key` returned True. It returns False.
76. Disconnecting an integration (GitHub, Google, Notion, Slack, Reddit, Brave search).
77. Signing out of the GitHub backup.
78. Turning the vault off: its key and its 12-word phrase.

## What a deleted chat leaves

79. Deleting or closing a chat dropped its knowledge graph from memory but not what it had established
    (`cognition/session.py`). The row cascades on disk, but the copy in memory stayed for as long as the app ran: for an
    incognito chat, which should leave nothing, its context outlived it. Both go now. `tests/test_deleted_chat_context.py`.

## Small leaks

80. Building a benchmark report put its scripts folder at the front of `sys.path` again each time, so the path grew by one
    entry per report for as long as the app ran. It is added once. `tests/test_benchmark_scripts_path.py`.
81. The trace dialog's Copy said nothing whether or not it copied, and a refused copy was an unhandled rejection. It
    says "Copied", or that it could not copy. `tests/trace-copy.test.tsx`.
82. Copying a diagram's source: a refused copy was an unhandled rejection, and nothing said it failed.
83. Copying OmniRoute's install command: the same.
84. Setting up the vault derived its key (600,000 rounds of PBKDF2, about a second) and wrote the keychain on the event
    loop, so every reply's stream stopped meanwhile. It runs on a worker thread. `tests/test_routes_off_the_loop.py`.

## Enter while typing with an input method

With a Japanese, Chinese or Korean keyboard, the Enter that confirms a word also reached these boxes, which acted on it:
sent, saved or opened with half a word. The chat and Code composers already checked; these did not. They check now
(`lib/keys.ts::isComposing`, `tests/ime-enter.test.tsx`).

85. Code's quick open: opened the highlighted file.
86. The desktop-control panel's message box: sent.
87. Find in chat: jumped to the next match of half a word.
88. Global search: opened the highlighted result.
89. The knowledge graph's folder box: started indexing.
90. Connecting an integration: submitted the form.
91. A model profile's billing note: saved it.
92. Searching skills in Settings.
93. Setting a goal from the task indicator.
94. The calendar's event form: saved the event.
95. Adding a memory.
96. Editing a memory: saved it.
97. Settings search: opened the highlighted setting.
98. Adding a tag to a skill.
99. Writing on a canvas: ended the text or label.
100. A sheet cell being edited: committed it and moved down.
101. The sheet's go-to box: went to the cell.
102. Renaming a workspace tab: saved the name.

## Checked and found sound

Scans that turned up nothing to fix, so they need not be run again: icon-only buttons without a name outside Code (all
have a tooltip label), timers, listeners and observers left running, `localStorage` read without a guard, IDs and names
put into URLs unencoded, SQL built from request values, path traversal in guides and benchmark reports, list keys that
hand state to the wrong row, links opened without `noopener`, `@fluentui/react-icons` icons. `tests/desk.test.tsx` is
no longer date-bound.
