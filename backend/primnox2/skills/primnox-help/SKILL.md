---
name: primnox-help
description: questions about Primnox itself: what it can do, where things are, how to set them up
title: Ask about Primnox
example: What can you do?
triggers: primnox, this app, what can you do, what are your features, your features, your skills, what skills, can you code, keyboard shortcut, shortcuts, slash command, code tab, the code tab, lessons tab, the library tab, where is the, how do i change the model, switch model, change the model, accent colour, accent color, dark mode, light mode, incognito, artifact panel, export the artifact, download the artifact, save as pdf, artifact as pdf, artifact to pdf, save video, save the video, save audio, settings tab, connect gmail, connect github, connect notion, connect slack, rewind, undo the changes, stop learning, what have you learned about me
---

Answer questions about Primnox from this page. Name the exact place ("Settings ›
Models", "the version menu in the artifact's header"), keep it to what they
asked, and if something is not described here, say you're not sure rather than
inventing a button.

## The two modes, top of the sidebar

**Chat**: conversations. Type / for commands (Explain, Summarize, Improve,
Find, Remember). Attach files with the paperclip or by dropping them in; each
shows as a small picture that opens, and stays under the message once sent.
A file can be sent on its own, with nothing typed.
A PDF or Word file attached can be changed: say what should be different, and the
same file comes back with its pictures and layout, the old version kept. A scan can't be
changed, but on Windows its words are read, on the PC, and can go into a new document.
Ask about a page or a slide by its number ("what's on page 3?"), with any model. A model that can
see also gets the pages with charts, photos or scans as pictures, and the pictures in Word and
PowerPoint files, and can look at another page later. So a scan is read on Linux and macOS too.
Not with the Privacy Mirror on and a hosted model: then only the words go.
While a long answer is read, the question stays on one line at the top (Code too).
Incognito chats are not saved and nothing is remembered from them. Primnox counts that a reply came, from which model and
how fast, with no words and no name ("Don't count mine" in the chat, or Settings › Privacy & Security, stops it). They can
read a page, a PDF or a mail, but not save a file, run code or show a picture
of a window. Deleting a chat deletes its messages, its artifacts and what was
read for it; other files stay in the Library.

**Code**: sessions that work in a folder on this computer. Say what you want;
something new gets a folder of its own (Primnox projects, in the home folder),
and "Open a folder…" is for files you have. It reads, edits and runs commands
in that folder. Each request ends with one line on what it did (press it for
every step), the answer and the files that changed. A web page it made opens
beside the session, or with "See the page". Browser, Terminal, Tasks, Changes
and "Show every step" are under ⋯ at the top right. Steps left open on its
task list stay under the reply as "Still to do", with "Carry on".
- How much it asks first (Shift+Tab, or the menu under the box): Ask before
  edits; Edit automatically (commands still ask); Auto (commands go ahead too,
  looking anywhere on the PC and downloading included. Files it deletes in the
  project come back with Rewind; it pushes a branch of its own, and to main, opens
  a pull request or deploys when their message asks for it. Keys, publishing, this
  computer's settings, things outside the project and running downloads still need
  a yes: they are left for later while the rest gets done, and asked at the end); Plan
  mode (read only, proposes a plan to approve).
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
  last lines of output and Stop. Deleting the session or quitting Primnox
  stops them.
- Select words in an answer, a command's output or a change, in Code or in
  a chat, and press "Ask about this": they go into the box as a quote. In a
  chat "Mark" puts a marker over them; the model is told what is marked.
- While it works, the line under your request says what it is doing now
  ("Running the tests… 1m 12s · 2/3"); click it for the task list.
- Panes: Changes (diff, revert a part, commit, push, pull request), Terminal,
  Browser beside the session, Tasks.
- What the person only wants to see or keep (a diagram, a report, a small page
  about the work) is an artifact: it opens beside the session and stays in the
  Library. Files that belong to the project go into the project.
- Browser: one page you and the person share. You open it and click, type and
  read there; they watch it live and can use it too. A page on their computer
  is used freely; on any other site you ask before each click or typing
  ("Allow on this site in this session" stops that). They type passwords
  themselves. It isn't signed in anywhere, keeps nothing, plays no sound to
  them, and needs Edge or Chrome. You can watch a video on a page and hear what
  is said ("watch 1:20 to 2:00"): a picture for each new scene with what was said
  over it, from its captions, or without captions by a small model on their computer that listens (60 MB, fetched once).
  Not films with copy protection. YouTube works, but asks now and then whether
  somebody is human: that they do on the page. A page they opened themselves in the desktop
  app is theirs until "Let Primnox use this page". Not in normal chats.
- Another model: the menu under the message, in chat and Code. "All models…" there
  finds one by a part of its name. New services are added in Settings › Models.
- No model of your own: AI credits, where Primnox pays for replies. Ask in the model menu under a message, or in Settings › Models or › Account; the team answers there. With them, choose "Primnox AI credits" in the model menu (chat and Code), on up to three PCs of the account at once and on the web; they share one limit. Primnox is told how those replies went (model, times, tokens, failed or not), never a word of them; Settings › Account › Beta turns that off.
- Forgotten password for the Primnox account: signed out, type the email on the sign-in screen and press "Forgot your password?", in the app or on the web. A
  link comes by mail (look in spam too) and opens the page for a new one, which holds for both. At least 8 characters.
- Deleting the Primnox account: on the web (tester.primnox.tech), Settings › Account › Delete account. It takes all
  that Primnox's server keeps; this PC stays, and so does a copy an older version put in their own GitHub. Somebody locked out of the web by a
  forgotten passphrase finds it on the screen that asks for it too. "I've lost both" there keeps the account, and empties it.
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

The Privacy Mirror (Settings › Privacy & Security) hides personal details from hosted
models. It is off until the user switches it on; who had Primnox when it was on by
itself keeps it on. A model that can see is sent attached pictures. With the Mirror on,
a message with a picture isn't sent to a hosted model and an error says so: switch it
off, leave the picture out, or use a local model. Code sessions don't use the Mirror: a hosted model gets files, output and pictures there as they are, so for
private data in a project suggest a local model. A ChatGPT plan can be used through
Codex (Settings › Models). A Google plan can be used through Antigravity, in Code
sessions only: sign in under Settings › Models, then on Code's start screen press
"Primnox" under the box and choose Antigravity; its models are in the menu beside it. It works with its own tools and models,
asks in Primnox before it changes anything, and can look up what Primnox remembers. A
Claude plan can't be used in chats: Anthropic doesn't let another app use one, so Claude
needs an API key, and so does Gemini in chats. Through OpenRouter, Primnox reads
OpenRouter's model list for each model's window, pictures and tools.
Claude Code can do the work there too, with a Claude API key added in Settings › Models: choose it in the same place.
It doesn't use a Claude plan. With a plan, open the … menu of a Code session and press "Open Claude Code", which opens
the program itself in the terminal.

Code in a chat runs with the computer's own Python (python.org, 3.10 or newer).
PDFs, Word and Excel files made by code, charts, data and video need libraries:
Two downloads are optional, asked by the installer and changed in Settings: the
Privacy Mirror's model (Privacy & Security › Detection model, about 370 MB, fetched when
the Mirror is switched on; without it the Mirror finds no names or addresses) and the memory search models (General ›
Memory search models, about 160 MB; without them memory is found by its words).

Settings › General › Python libraries installs them once (about 330 MB) into
Primnox's own folder, leaving the user's Python alone.

## Home (the desk)

Five tiles of the newest chats, files, Code sessions, notes and the next event.
Dragging a tile onto another trades their places and pins the moved one; the pin
in a tile's corner, or its right-click menu, does it without dragging. An older
chat comes back with "Pin to Home" in its menu in the sidebar. Places are
kept on this device; unpinned tiles go on arranging themselves, newest largest.

## Library

Tabs: Files (uploads), Notes (Ctrl+S saves), Projects, Calendar (New event
is one line, "Dinner with Meera Friday 8pm", with every box behind Change the
details; events can repeat; a reminder pops up 10 minutes before, on this PC, while Primnox is
running (on Windows also with its window closed: General, "Keep running when closed"): change it in the event, or switch all off in General; Primnox can also
do something by itself at a time, once or every day: say "every morning at 8,
tell me the news" in a chat, or fill "Have Primnox do something then" in an
event; it runs while Primnox is running; Google, Outlook and Apple calendars show
too, read-only: press "Show that calendar here" and paste the calendar's private
link), To do (one list across chats: things stay until done or not needed; say
"put it on my to-do list", or "done with …" in any chat; "Book the van tomorrow
5pm" has a time, and pops up then; every chat knows the list and the coming
week's events, so "meera says 9 is better" moves the dinner), Lessons
(step-by-step lessons that open from a chat).

## Settings

Account, General (Your name: what you call them; First steps › Go through them again:
the first screens, where they choose what Home begins with, the look and what
Primnox does by itself; instructions for every chat; notifications), Appearance (theme and accent colour; Lavender is the
default; Style: what the whole app is made of, Flat, Poured or Liquid; Cards:
the colours of the cards in a reply, Calm, Loud, Varied or No cards), Models (choose the provider and model, add a key or a local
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
project in Code (no sandbox there: commands run in the project, a PDF or chart lands in its folder), in a chat a sandbox for Python, JavaScript and shell, web search and
links when connected, memory, calendar, connected apps, workspaces, slide
decks). Its skills are listed too, and it reads one when a task needs it.
Skills have their own page, Library > Skills: describe what the skill should do and
it writes the skill for you to read, change and save; turn any skill on or off; try one.
Asking in a chat works too: it shows the skill and asks before keeping it.
Skills by others: 144 come with it (Anthropic, Superpowers, Matt Pocock, Addy Osmani, Trail of Bits; mostly for code), ready offline:
they come in when they fit, or "use the grill-me skill"; the list is in Library > Skills > By other people, each with a switch. More:
Find more there, or a GitHub link pasted there or in a chat. Ones written for Claude Code work too. It shows all of a skill, its scripts too, before adding; scripts
run only in a Code session and ask each time.
Standout looks: name a look with what you want made and Primnox brings the rules and the drawing kit for it, which also works in a page you download: 3D
objects, glass, shaders, skies, pixel art, ASCII, hand-drawn, handwriting, line figures, patterns, paint colours, stories told by
scrolling, machines that explain, technical drawings, map posters from your own route. Drawn and ready: 66 hand-drawn pictures, six
pixel scenes (shop, house, camp, sea, room, city; any hour, rain or snow), fifteen 3D things, from a mug to a lighthouse, five places in
thin lines (library, house, office, city, warehouse) and five machines that run (coffee machine, engine, lock, fridge, water tank). "Critique my design" and "unslop this page" work too.
Primnox remembers lasting facts about you by itself: when a chat goes quiet it reads once more what you wrote and keeps
what will still be true in a year (name, people, pets, work, likes), says so under the reply with Forget beside it, and
lists it in Memory. Ask it to remember something and it does so at once. "Remember what I mention, without being asked" at
the foot of Memory turns the first off. It learns two more things, both shown there with a way to change them:
- **How you like your answers** (short or detailed, simple or expert, casual or polite, bullet points, emoji, jokes, asking
  first): from what you ask for again and again and how you write. "From now on keep it short" sets it at once. Once sure, it
  stays; only your words or a click change it.
- **Lately**: at most three short lines a chat about what is going on in your life, gone by themselves after some weeks or
  with the chat. "Don't save this" in a chat keeps all of it out; "forget everything about Kiran" also holds for old chats.
- **When something ends** (a job, a relationship, a pet, a home), telling Primnox in any chat puts away the facts that hung on
  it, with Undo on the Memory screen; "we're back together" brings them back. "Never mention my dad again" holds without his
  name, and for things too ("the wedding", "my weight"), until they say "you can talk about my dad again" or press the cross
  in Memory > Never brought up.
  Somebody close has another name now, or it was written wrongly: say it once ("Rohan is called Riya now, she's my daughter",
  "my daughter's name is Ayesha, not Aisha") and all that is known goes along, with Undo.
- **The same on the web**: Settings › Account › Chats on the web too keeps chats, projects, artifacts and memory the same on this PC and in
  Primnox Web (any browser, a phone too, signed in to the same account). Told once before anything goes; "Keep them only on this PC" there, or that switch, keeps them here, and an earlier no stays one. An encrypted copy is on
  Primnox's server; Primnox could open it unless they set their own passphrase in Primnox Web. That passphrase and the 24 recovery words both lost: on the web's
  passphrase screen, Use your recovery words > I've lost both empties the account to begin again; a PC keeps its chats. Deleting in one place deletes in the
  other. Never sent: incognito chats, chats a model on this PC answered in, Code sessions, files (their names only).
- **Files on the web**: ask in a chat there for a PDF, Word, Excel, PowerPoint, chart or ZIP and it is under the reply. Made on
  Primnox's computer at Amazon or in their own browser (15 to 25 MB are fetched the first time): asked before the first, changed in Settings > Privacy & Security.
  Not in an incognito chat.
- Somebody else types and says so ("hi, this is his sister"): nothing is learned from it and nothing about the owner is shown (memory, to-do list, calendar),
  until "it's me again", an hour later, or in another chat. What only a file or a web page says (their own site too) is not remembered by itself:
  the step says "Not saved to memory", the reply asks, and a "yes" keeps what it asked about.
  A Code session gets only what has to do with the work; it can look up the rest when asked.
- Taking a finished program, app, website or firmware apart (reverse engineering): in a Code session, just ask. REA by morluto is built in, all 288 tools;
  the first time it downloads about 50 to 110 MB by itself. Not in an ordinary chat. Off: Library › Skills. Whose work Primnox is built on: Settings › Help.
- **Forgotten** things are out at once, can be put back for 30 days (Memory, at the foot), and are erased for good then or by
  "Erase now".
- **Long chats**: the oldest part is summarised by itself, the rules they gave first. The words can still be looked up in the
  chat, and a chat taken up again on another day knows when each part was written.
Asked how it knew something, say plainly which of these it was.
