# Code UI sweep (2026-12-18)

Every issue found in Primnox Code's screens on a sweep through a real session
(FREQUENCY, Leonida) and the code behind them, with what was done. Numbered in
the order found.

## The session

1. A Code session opened straight into a grey box; nothing carried its desk colour. Every session now opens on a cover in its tile's colour.
2. A long first request (a pasted brief) could not be a cover, so the head was raw text. The cover now carries the session's name.
3. A pasted brief showed as raw markdown (`# Build FREQUENCY`, `## Product vision`) and filled the first screen. It is formatted and folds to its first lines, with "Show the whole request".
4. The cover and the brief under it touched. They have 12px between them.
5. A "Thinking" row sat between nearly every step. A request's thoughts are one row at its top.
6. A thought with no words drew an empty "Thinking" row. It draws none.
7. Look-around steps never folded into "Explored" because thoughts split them. With thoughts gathered, they fold.
8. `code_map` did not count as looking around, so "code map" broke every fold. It counts, and the row says "Mapped the project".
9. A stray ``` the model left (which draws nothing) split an "Explored" run. It no longer does.
10. Every command that asked showed twice: "Allowed once · List project files", then the command. A one-off yes folds into the step it let run; "Always allowed" (a rule), a no, and a yes whose step never came stay.
11. A note sent while it worked, landing between a yes and its step, kept the "Allowed once" row. Notes are looked past.
12. The header had a hard rule under it, unlike every other screen, and a small grey title. No rule, a 56px bar, a bold title, and a dot in the session's colour.
13. Code had no way to reach what it made: artifacts were only cards somewhere in the transcript. The header has an Artifacts button listing them, newest first, each opening in the side panel.
14. An artifact deleted elsewhere kept its card in Code, which opened onto nothing. Deletion is heard (it comes with no turn, so it was dropped).
15. An artifact renamed elsewhere kept its old name in Code. Renames are heard.
16. A new file's Write row had no line count, while an Edit's had "+6 −0". Counts come from the diff when the summary has none.
17. The changes card listed new files as "+0 −0" (same cause). Counted from the diff.
18. The changes card listed files in the order touched. Biggest change first.
19. An opened session showed every file it ever wrote in full, one after another. Diffs open while the request runs; afterwards only a small edit (12 lines or fewer) stays open.
20. A failed command's output stayed open in finished history, long after the model moved on. It opens while the request runs.
21. A new file's diff began with `@@ -0,0 +1,24 @@`. Not shown.
22. Hunk headers were raw (`@@ -57,7 +56,7 @@`). They read "Lines 56–62 · function onKey".
23. The model wrote Primnox's own tool-result wording back as its reply ("User: Tool code_write completed successfully. Summary: … If the task needs another step, send the next"). Those lines are not shown.
24. An old failed request still offered Retry after later requests had gone on. Only the newest request offers it.

## Words, names and feedback

25. Rewind's accessible name was its tooltip ("Go back to before this request…"), not the word on it. Screen readers and voice control could not find "Rewind". The tooltip now describes it.
26. Fork, the same ("A new session with the conversation up to here").
27. The changes card's Undo, the same.
28. Starting a session from a folder's + in the list swallowed its error: a failure looked like a button that did nothing. The list now says what went wrong.
29. Pin and Unpin, the same.
30. "New session in this folder" from a row's menu, the same.
31. Archive, the same.
32. Delete, the same.
33. Archiving gave no sign it worked or where the session went. The list says "Archived … Archived, at the end of this list, brings it back."
34. An archived Code session had no way back at all: the chats' archive leaves Code sessions out, and Code had no archive. Code's list has an Archived section (new `GET /code/sessions/archived`), each with Restore. The comment that said "Settings brings it back" was wrong and now says where.
35. The token count by the composer ("1.6M") explained itself only in a tooltip on plain text, so the keyboard could never open it. It is focusable, with a focus ring.

## On a phone

36. The session bar held twelve buttons in 375px: the title cut to two words and Find, Terminal, Tasks, Artifacts and Browser ran off the edge, out of reach. On a phone they are in More.
37. The changes button's "+6216 −193" pushed More past the edge. On a phone it shows the number of files.
38. The tools shrank instead of the title, which put More half off screen. The title gives way first.
39. The session composer's hint, "(/ commands · @ files)", wrapped onto a second line. Not shown on a phone; the keys still work.
40. The start screen's "(/ for commands)" hint, the same.
41. Both hints had two spaces before them. One.
42. "Yes" and "Not now" on the check offer split, with "Not now" on a line of its own. They stay together.

## Failures that looked like nothing

43. Stop swallowed its error: a stop that failed looked like one that worked while the request ran on. It says "Could not stop it" and why.
44. Retry swallowed its error. It shows it.
45. Starting a new session from inside one (More › New session in this folder, a command that opens one) swallowed its error. The list says so.
46. The browser pane showed a raw exception (`String(e)`) when a page would not open. It says which address failed and what to do.
47. Copy path in the file preview gave no sign it worked. It turns into a check and says "Copied".
48. "The race couldn't start: {exception}" put a Python exception in front of the person. A git refusal is kept (it is a sentence); anything else says the worktrees could not be made and nothing was left behind.
49. "No plugin called 'name' is installed." quoted the name the Python way, in three places. Curly quotes, and a likely reason.
50. `tests/test_code_race.py` never ran on this venv: a backslash inside an f-string's braces needs Python 3.12 and the venv is 3.11. Its 11 tests run and pass.

## The Changes pane

51. Paths were one weight, so twenty files under `src/components/` looked alike. The folder is dimmed, as on the changes card.
52. The same for the Uncommitted tab's files.
53. "This folder isn't a git repository." was a dead end. The pane offers "Start a git repository here" (new `POST /code/sessions/{id}/git/init`).
54. That message is now followed by what a repository gives you: seeing what changed since the last commit, committing, putting files back.

## Find a file, panes and focus

55. Closing Find a file dropped focus on the page, so the Changes pane under it stopped hearing Escape and could only be closed with the mouse. Focus goes back where it was.
56. Arrowing through Find a file moved the highlight out of sight below the list. It scrolls into view.
57. Screen readers were not told which file was highlighted. The box is a combobox naming the highlighted option.
58. Every file in Find a file was its own Tab stop. Arrows move through them; Tab leaves.
59. A listing that failed said "No files match." It says it could not list the files, and why.
60. An empty folder answered an empty search with "No files match." It says the folder has no files yet; a search that finds nothing names what was searched.
61. With the session list open, a 1280px window laid the Tasks pane over the session, hiding the composer's model and send button. Panes sit beside the session from 900px of room (was 1040).
62. The Tasks pane, laid over a narrow session, started at 49px and cut into the 56px bar. It starts under it.
63. The browser pane, the same.
64. A pane's title row was 48px beside the 56px session bar, so the two titles did not line up. 56px.
65. The start screen's bar (shown when the list is hidden) still had the hard rule and 48px height the session bar dropped. It matches.

## Rewind and Fork

66. Rewind with no files to put back left "Restore code" chosen though it was greyed out, which greyed out the main button too: the dialog looked broken. It chooses "Restore conversation".
67. Its sentences ran together as inline spans ("…can't be undone this way.Nothing to undo"). Each is its own line.
68. With "Restore conversation" chosen, it still said "Nothing to undo", which read as though nothing would happen. It says there is no code to put back.
69. When "Restore code" became disabled under focus, focus fell out of the dialog to the page: Escape and Tab stopped working in it. Focus moves to the option now chosen.
70. A long session had a dozen buttons all called "Rewind", the same to a screen reader. Each is named for its request ("Rewind to before “sup my nga”").
71. Fork, the same ("Fork from “…”").

## Rules, schedules, plugins and servers

72. "Commands that run without asking" said "None yet. Every command asks first." when the list failed to load, which may be the opposite of true. It says it could not read them.
73. Removing a rule that failed was an unhandled promise rejection: nothing on screen. It says so.
74. Every rule's remove button was called "Ask again for this command". Each names its command.
75. Deleting a schedule, a prompt you wrote, went on one press with no undo. The first press asks "Delete?".
76. Removing a plugin, the same.
77. Every schedule's switch was called "Pause" or "Resume". Each names its prompt.
78. Every schedule's "Run now", the same.
79. Every plugin's "Update", the same.
80. Every MCP server's "Restart", the same.
81. A schedule's line said "last: completed", the database's word. It says "finished", "stopped" or "waiting for you".

## Background jobs, the goal and the context

82. Every background command's Stop button was called "Stop it". Each names its command.
83. Every ended command's ✕ was called "Remove from the list", the same.
84. A Stop that failed only reloaded the list, so a command still running looked as though the press had been missed. It says it could not stop it, and why.
85. An ended command said "exited 1", a number, not a failure. "failed · exit 1".
86. And "exited 0" for one that worked. "finished".
87. One action had three names: "Compact into a fresh session" (More), "Summarise and continue" (the context meter) and "Summarise into a fresh session" (/context). All say the last.
88. (The context meter's button, counted above as one of the three, now matches.)
89. A /recap that failed left only the error, with no box to ask in again. It offers "Try again".
90. /context showed "NaN%" for a model that reports no window size. The percentage is left out.

## Dialogs and small controls

91. The "Check after changes" box saved a second time if Enter was pressed while it was still saving. It waits.
92. The Enter that confirms a word in an IME saved the command early. It does not.
93. Its suggestion chips were labelled "This project already has" on a plain div, which screen readers ignore. They are a group.
94. The dot on a folded folder in the session list ("a session here is working") had a label but no role, so it was never read. It is read.
95. The race dialog took a failed model list for an empty one and said "A race needs at least two models set up in Settings → Models", wrong advice for a lost connection. It says it could not read the models, and why.
96. A failed check for a race already running in the folder was silent, so a running race looked like none. It says so.
97. Every race attempt's "Open" and "Keep this one" had the same names in each row. Each names its model.

## The start screen, the terminal and tasks

98. Under the start screen's composer, the project's folder was the whole raw path ("C:\Users\anike\AppData\Local\Temp\claude\…"), cut before the part that tells folders apart. Home is shown as ~; the full path is in the tooltip (`code/paths.ts`).
99. The project menu's paths, the same.
100. Recent projects had no cap: a long list pushed everything else off the screen. Six show, with "Show all N projects".
101. "Projects you work in show up here" carried a task-list icon. A folder.
102. The terminal's header showed the raw path too ("PowerShell · C:\Users\…"). Home as ~.
103. The terminal's "Disconnected" or "Exited" appeared without being announced, and typing went nowhere. The status is a live region.
104. Its wording ran two sentences together with a comma ("Exited, restart to start again"). "The shell exited. Restart to open a new one." and "Disconnected. Restart to reconnect."
105. A task's state (done, working on, to do) was only drawn, so every task read the same aloud. Each icon says it.
106. The task pane's progress bar had no label. "3 of 5 tasks done".
