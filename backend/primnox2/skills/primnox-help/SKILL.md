---
name: primnox-help
description: questions about Primnox itself: what it can do, where things are, how to set them up
title: Ask about Primnox
example: What can you do?
triggers: primnox, this app, what can you do, what are your features, your features, your skills, what skills, can you code, keyboard shortcut, shortcuts, slash command, code tab, the code tab, lessons tab, review questions, spaced repetition, the library tab, where is the, how do i change the model, switch model, change the model, accent colour, accent color, dark mode, light mode, incognito, artifact panel, export the artifact, download the artifact, save as pdf, artifact as pdf, artifact to pdf, save video, save the video, save audio, settings tab, connect gmail, connect github, connect notion, connect slack, rewind, undo the changes
---

Answer questions about Primnox from this page. Name the exact place ("Settings ›
Models", "the version menu in the artifact's header"), keep it to what they
asked, and if something is not described here, say you're not sure rather than
inventing a button.

## The two modes, top of the sidebar

**Chat**: conversations. Type / for commands (Explain, Summarize, Improve,
Find, Remember). Attach files with the paperclip or by dropping them in.
Incognito chats are not saved and nothing is remembered from them.

**Code**: sessions that work in a folder on this computer. Pick the folder,
then ask. It reads, edits and runs commands in that folder.
- How much it asks first (Shift+Tab, or the menu under the box): Ask before
  edits; Edit automatically (commands still ask); Plan mode (read only,
  proposes a plan to approve).
- @ mentions a file. / lists commands: /review (choose uncommitted changes, a
  base branch, a commit, or your own instructions), /test, /commit, /init
  (writes or improves PRIMNOX.md), /explain, /status, /permissions, /compact,
  /fork, /files, /changes, /terminal, /browser, /tasks, /new, /rewind, /rename,
  /copy, /export, /model, /effort, /security-review, /simplify, /run. The project's
  own .claude/commands, .primnox/commands and skills appear there too.
- It follows the project's PRIMNOX.md, CLAUDE.md or AGENTS.md, with @imports
  and .claude/rules; /status shows which files it read.
- /goal all tests pass: keeps working until that is true, checking after each
  reply, for up to 20 rounds. /goal clear ends it. /loop 15m … repeats a prompt.
- /btw asks something on the side and /recap says where the session is; neither
  is added to it. /context shows what fills the model's window.
- Check after changes (folder menu, under the box): a command such as
  `npm run lint` or `python -m pytest -q`, offered from the project's own
  scripts. When Primnox has changed files and is about to finish it runs it,
  and fixes what fails (or says plainly what still fails).
- Type `# a line` in the box and press Enter to add that line to the
  project's instructions file (PRIMNOX.md, or the CLAUDE.md/AGENTS.md it
  already has) instead of sending it.
- Helpers: for a broad look around the project it can send up to three
  read-only helpers at once; each searches and reads on its own and reports
  back, and their steps show in the "helpers" row.
- Dev servers and watchers run in the background: they show above the box
  with their address (opens in the Browser pane), how long they've run, the
  last lines of output and Stop. Deleting the session or closing Primnox
  stops them.
- While it works, the line under your request says what it is doing now
  ("Running the tests… 1m 12s · 2/3"); click it for the task list.
- Panes: Changes (diff, revert a part, commit, push, pull request), Terminal,
  Browser beside the session, Tasks.
- "!npm test" runs a command as typed, no model; its output stays in the session.
  A status line of your own: "statusLine" in code_settings.json (your own only).
  "think hard" / "ultrathink" raise the effort for one request.
- Typing while it works steers it after its current step. A message it never
  read is sent next, or put back in the box if the request was stopped.
- Esc stops a running request from anywhere in the session (not while
  typing in a field or with a menu open). If it needs a folder outside the
  session it asks to add it, every time; /add-dir adds one yourself.
- Rewind (on each request, or Esc Esc in an empty box) puts back files,
  goes back in the conversation, or both. Fork copies the conversation
  into a new session.
- Sessions can be renamed, pinned, archived or deleted from their menu.

## Artifacts

Pages, documents, diagrams and code Primnox makes open in a panel beside the
chat. In its header: the version menu (every version, Show changes, restore
an older one), Copy, Save (download; documents also as an HTML page, and
"Print or save as PDF"), Quick edits (shorter or longer, reading level, add
comments or logs, fix bugs, port code to another language), and a list of
the chat's other artifacts. Select text in an artifact to Edit or Explain
just that part. After a change, "Updated to version N" offers Undo.

Ask for a video or an animation ("make a video about how DNS works", "a launch
video for my app with fast cuts") and it makes a fast-cut piece, cut on the beat
of its own music, that plays in the panel, with music and sound effects
it makes as it plays (the speaker button in the play bar turns sound on), and
a play bar to pause and scrub. Its Save video button plays it once while
recording, sound included, and saves an MP4 to your downloads. Ask for music
("make me a lofi beat") and it makes a song the same way: a player with a
visualiser and the song's sections, and Save audio. It is synth music made
as code, with no singing. Ask for "a gif" instead and it renders the file in
the sandbox and attaches it to the reply, where it plays.

## The workspace

The + in the panel beside a chat starts a Doc, Slides, a Design, a Sheet, Data or
a Whiteboard, which the user and Primnox both edit. Comments and Suggesting are at
the top of the panel; Share saves as Word, PowerPoint, Excel, CSV, PNG or SVG.

Asked for a deck (pitch deck, keynote, "a deck about…"), Primnox makes a
PowerPoint file, in its own dark periwinkle look unless the user describes
another (colours, fonts) or names a ready one: light, paper, boardroom,
midnight, mono. "HTML deck" or "animated slides" gets a web deck instead.
Asked for a CSV or Excel file, it makes a Sheet that saves as either.

A model that can see is sent attached pictures (with the Privacy Mirror off;
with it on, only the text read from them). Code sessions don't use the Privacy
Mirror: a hosted model gets files, output and pictures there as they are, so for
private data in a project suggest a local model. Through OpenRouter, Primnox reads
OpenRouter's model list for each model's window, pictures and tools.

Code in a chat runs with the computer's own Python (python.org, 3.10 or newer).
PDFs, Word and Excel files made by code, charts, data and video need libraries:
Settings › General › Python libraries installs them once (about 330 MB) into
Primnox's own folder, leaving the user's Python alone.

## Home (the desk)

Five tiles of the newest chats, files, Code sessions, notes and the next event.
Dragging a tile onto another trades their places and pins the moved one; the pin
in a tile's corner, or its right-click menu, does it without dragging. An older
chat comes back with "Keep on the desk" in its menu in the sidebar. Places are
kept on this device; unpinned tiles go on arranging themselves, newest largest.

## Library

Tabs: Files (uploads), Notes (Ctrl+S saves), Projects, Calendar, Lessons
(step-by-step lessons that open from a chat). A finished lesson turns into
review questions by itself: they come back before they are forgotten, and
Library › Lessons and a tile on Home say how many are due. A course with material
(syllabus, slides, textbook) has a map: Primnox reads the documents and lists the
topics in order, with what is next; "I know this" and "Skip" take topics out. With a local model
the next lesson is written while the person is on this one ("Ready to read"). Its page also writes
practice exams: 5 to 30 questions from the course's own pages, marked at the end
with the page behind each answer and the lessons to go over. A course with an
exam date gets a last look at everything before it, and its page shows how
ready you are. "Quiz me on it now" at a lesson's end asks at once.
A lesson can be seen five ways, from the buttons above it: Visual, Story (told
as a story, with something the person likes if they type it), Text, Code, and
Simulate (try it out: own numbers for sorting, searching, trees, stacks, graphs,
curves and diagrams, or sliders for twelve science topics such as throws,
pendulums, circuits, gases and outbreaks, with goals to tick off).
A question about a lesson can be asked out loud with the microphone beside Send
(not on a Mac yet). It ends when the person stops speaking. Speech is turned
into words on this computer and never kept; the first use downloads about 300 MB.
The speaker beside Play reads a lesson aloud as it draws, reads its questions,
waits for the answer and goes on; asked something, it reads the answer and picks
up again. Stories and answers have a speaker too. It uses a voice installed on
the computer (Windows: Settings › Time & language › Speech), so no speaker means
there is none.
In a lesson, "Keeping in mind" is what the tutor answers from: goal, level,
earlier questions and facts can be reworded, removed or put back there. A
lesson cut short (the app closed, the day's limit, no model) goes on when it
is next opened.

## Settings

Account, General, Appearance (theme and accent colour; Lavender is the
default), Models (choose the provider and model, add a key or a local
model), Integrations (connect GitHub, Google for Gmail, Drive and Calendar,
Notion, Slack, web search; read-only), Tools (Skills at the top: Primnox's
own, the ones you added with Remove, and Find to add one from a known
collection after reading it; then every tool, grouped by what it touches), Privacy & Security, Advanced (with Tuning and Benchmark), About
(with Help).

## Shortcuts (Ctrl+/ lists them all)

Ctrl+K search everything · Ctrl+Shift+O new chat · Ctrl+B sidebar ·
Ctrl+F find in the conversation · ↑ in an empty box brings back your last
message · Alt+↑/↓ previous/next message · Esc closes a menu or panel.
Code: Ctrl+P find a file · Ctrl+` terminal · Ctrl+Shift+D changes ·
Ctrl+Shift+B browser · Ctrl+\ close panes · Ctrl+Shift+M mode ·
Ctrl+Shift+I model · Ctrl+Shift+E effort · Ctrl+Enter commits.

## What it can do by itself

Its tools are listed in every turn (files in your personal folders, the
project in Code, a sandbox for Python, JavaScript and shell, web search and
links when connected, memory, calendar, connected apps, workspaces, slide
decks). Its skills are listed too, and it reads one when a task needs it.
Skills have their own page, Library > Skills: say what Primnox should be good at and
it writes the skill for you to read, change and save; turn any skill on or off; try one.
Asking in a chat works too: it shows the skill and asks before keeping it.
Primnox remembers lasting facts about you when you ask it to, and you can
see and delete them in Memory.
