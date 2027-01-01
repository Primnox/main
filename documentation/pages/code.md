---
title: Primnox Code
nav: Overview
lead: Work on a project with Primnox: it reads the code, changes it, runs it and shows you everything.
---
A **Code session** belongs to one folder on your computer. Primnox works on the real files there, with the tools a developer would use: searching, editing, running commands, git, a terminal and a browser.

## Start a session

:::steps
1. Choose **Code** at the top of the sidebar.
2. Say what you want, in your own words. `@` names a file, `/` lists [commands](commands.html).
3. Send it.
:::

You don't need a folder first. Something new gets one of its own, in **Primnox projects** in your home folder, named from what you asked for. To work on files you already have, press **Open a folder…**, or one of the tiles under the box: they are the projects you used last.

Under the box you can also choose the model, how long it thinks, and, under **On this PC**, the branch. **Work in a copy** gives the session a branch and a folder of its own, so what you have open isn't touched.

```text
The date picker is a day off for people west of London. Find out why, fix it, and add a test.
```

## What you see

A request is three things: a line that says what Primnox did ("Read 2 files, changed 3 and ran the tests"), its answer, and a list of the files that changed. The line opens to every step, in the order it happened, and a step opens to the change or the output. To have the steps open from the start, turn on **Show every step** under **⋯**.

**A web page it makes opens beside the session**, and shows each change you ask for by itself. **See the page**, next to the files that changed, opens it again. The page is given an address on your computer only, and nothing in the folder but what a page is made of can be read there. A project that has to be built first, a React app for example, needs starting: ask Primnox to run it, and it opens the same way.

While it works, a second line says what is happening right now, and for how long, with the task list under it. Whatever needs your answer stays in view until you give it. When the steps push your request off the screen, it stays on one line at the top; click it to go back there.

Files you attach show as small pictures of what is in them, in the box and under your request after you send it. Click one to open it.

### The task list

For longer work Primnox keeps a task list, and a step leaves it in two ways only: **done**, or **dropped, with the reason**. It can't finish with steps open and say "Done": it is asked, once, what becomes of each. What has to wait stays under the reply as **Still to do**, and **Carry on** goes on with it. It is still there in your next request, and after a restart.

## Ask about something it wrote

Select words in an answer, in what a command said or in a change, and press **Ask about this**. They go into the box as a quote, and you write your question under it. Chat has the same.

## The rest of the screen

What the session has to offer beyond that is under **⋯**, at the top right. **Changes** and **Preview** stand beside it once there is something to see.

| Part | What it's for | Key |
|---|---|---|
| **Changes** | Every file that changed. Take back one part, comment on a line, switch branch, commit, push, open a pull request. | <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>D</kbd> |
| **Terminal** | Your own shell in the folder, up to six tabs | <kbd>Ctrl</kbd> <kbd>`</kbd> |
| **Browser** | A page beside the session that you and Primnox use together: the app you are building, or any site | <kbd>Ctrl</kbd> <kbd>Shift</kbd> <kbd>B</kbd> |
| **Tasks** | What Primnox is doing, what is done and what is next | `/tasks` |
| **Files** | Find any file by name | <kbd>Ctrl</kbd> <kbd>P</kbd> |

If a terminal loses its connection, it says **Disconnected. Reconnecting…** and comes back by itself.

## The browser you share

Ask Primnox to try what it built, or to look something up on a site, and it opens the page in the browser beside the session. It clicks, types, scrolls and picks from lists there, and reads what came of it: "fill in the form and see that it sends", "watch the demo on our start page and tell me where it stalls".

You see the same page as it happens, with a line that says what Primnox is doing. You can use it yourself at any time: click, type, paste, scroll. Primnox reads what you did the next time it looks.

- **On your own computer**, such as the dev server of your project, Primnox uses the page freely.
- **On any other site** it reads freely, and asks before it clicks or types, whatever the session's mode. **Allow** is for that one step, **Allow on example.com in this session** for the site until the browser closes.
- **Passwords, card numbers and "are you human?" checks** on a site are yours to do, on the page.
- **It starts clean.** None of your sign-ins or cookies are in it, and nothing done in it is kept. Downloads are off, and you hear no sound from it. It closes after 15 minutes without use, and with its session.

### What it makes for you

Ask for a diagram, a plan, a report or a small page about the work, and it opens beside the session as an artifact, stays in your [Library](files-and-library.html), and leaves the project as it is. **⋯ › What it made** lists them. Files that belong to the project are written into the project.

### Videos

Primnox can watch a video on the page and hear what is said in it. Ask "watch this and tell me what they decide", or name a part: "watch 1:20 to 2:00".

It sees and hears it in one go: a picture each time the scene or the slide changes, and beside it what was said meanwhile. Without captions the video is played, half as fast again, and what is said is written down by a small model **on your computer**. That takes about as long as the part itself, three minutes of video at most at a time. Where a video has captions, its own or YouTube's, they are read, and even a long one takes seconds; say "with its sound" to have it listened to as well. The sound is sent nowhere. The model is 60 MB, comes the first time it is needed, and can mishear a name or a number.

A model that can't see pictures gets only the words, and says so where the picture matters.

What it can't watch: films with copy protection, and a video that only shows after a sign-in or an "are you human?" check, until you have done that on the page. YouTube asks for that check now and then. If a site plays its video from another address, Primnox may only see it, not hear it.

In the desktop app, a page you open yourself is a view of your own, which Primnox doesn't see. **Let Primnox use this page**, beside the address, hands it over. <kbd>F6</kbd> takes the keyboard out of the page and back to Primnox.

The browser needs Edge or Chrome on the computer; Windows has Edge. Without one, Primnox reads a page's words, and can't click or type on it. In a normal chat this browser isn't there.

## While it works

Type to steer it: your message reaches Primnox during the same task, without stopping it. Primnox reads it after the step it is on, so a long command finishes first. If the task ends before reading it, your message goes out as the next request. If you stop the task, it comes back into the box for you to change or send. <kbd>Esc</kbd> stops it, wherever you are in the session, unless you are typing in a field or a menu or dialog is open.

When it builds a page, it looks at it: Primnox opens the page in the Edge or Chrome on your computer, out of sight and without your sign-ins, takes pictures at desktop and phone size, and gives them to the model with a list of what is broken, cut off or hard to read. The pictures go to a hosted model like the project's files do. To have it read only the page's words, set `code.look` to 0 in [Tuning](tuning.html).

## Run a command yourself

Start a message with `!` to run it in the project as you typed it, with no model: `!npm test`, `!git log -5`. The output appears in the session and stays in it, so your next request can use it ("fix what failed"). It runs between requests, not during one.

A dev server or a watcher runs in the background, up to four at once. Each one shows above the box with its address, its last lines and a **Stop** button. They end with the session or the app.

## How careful it is

It asks before it edits and before it runs a command, until you say otherwise. <kbd>Shift</kbd> <kbd>Tab</kbd> changes how much it asks. [Modes and permissions](code-permissions.html) has all of it.

## Use Claude Code with your Claude plan

With **Claude Code** installed on the same PC, open the **…** menu at the top of a session and press **Open Claude Code**. The real program opens in a tab of the terminal, in the session's folder. The first time, it asks you to sign in on Anthropic's own page.

It runs there as itself: with its own questions, settings and limits. Primnox doesn't read what you write in it, doesn't lend it your memory, and doesn't show its steps as cards. Its changes to your files do appear under **Changes and Git**.

Not in the menu? Install it from [claude.com/claude-code](https://claude.com/claude-code), then open the menu again. It needs the real terminal, which Primnox has on Windows.

## Let Claude Code do the work, with an API key

With a **Claude API key**, Claude Code can work in a session in Primnox's place, on Primnox's own screens: you see its steps, approve its edits and commands, and undo them as ever.

1. Install Claude Code, in **Settings › Models** if you like, and add **Claude** there with your API key.
2. On Code's start screen, press **Primnox** under the box and choose **Claude Code**.

- **It doesn't use a Claude plan.** Anthropic lets another app do that only with its approval, which Primnox doesn't have. With a plan, use the terminal, as above.
- **Anthropic charges you for what it uses**, on your own key.
- **The commands it runs can't see your key.** A project's own hooks, servers and settings for Claude Code aren't run or used.
- **Say no and it goes on**, and asks what you would like instead. It reads, edits and runs commands; its web search and helpers aren't there.

## Let Antigravity do the work

If you have a Google plan with **Antigravity**, it can work in a session in Primnox's place, as itself: with its own tools, its own Gemini models and your own sign-in. Primnox shows its steps, asks you before it changes anything, and lends it what it remembers about how you work.

1. In **Settings › Models**, install Antigravity or sign in to it. Google's own page opens in your browser; Primnox never sees your login.
2. On Code's start screen, press **Primnox** under the box and choose **Antigravity**. Its own models are in the menu beside it, before your first message and at any time after; a new session begins with the one you had last. The choice holds for that session, and for a new one you start from it.

In the session you choose its model and how hard it thinks, where Primnox's would be. [Modes](code-permissions.html), your project's rules, diffs, **Undo** and notes while it works are the same as ever. Five things to know:

- **Say no and it stops there.** That is how Antigravity takes a no. Tell it what to do instead.
- **A project can bring programs of its own for it**, in a folder called `.agents`: hooks and servers that run as soon as Antigravity starts. Primnox shows you them and asks before any of them runs, and again when they change. Say yes only to a project you trust.
- **It gets your project's instructions.** `AGENTS.md` it reads by itself, and Primnox gives it `PRIMNOX.md` or `CLAUDE.md`.
- **Its own commands work.** `/goal` and `/compact` are Antigravity's in its sessions. Primnox's goal, check after changes, `/btw` and named agents aren't there.
- **Google gets what it works on, as it is**, like any hosted model in Code. Antigravity also keeps its own copy of the conversation, which deleting the session here doesn't remove: `agy conversations` in a terminal lists and cleans them.

Primnox starts it with rules of its own that make it ask first, in a small file beside Antigravity's settings. Your settings there stay as they are, and what you forbade it stays forbidden.

## Next

:::cards
- [Ways to work](code-workflows.html): What to ask for, and how to get a better result.
- [Project instructions](code-instructions.html): Teach Primnox how your project works, once.
- [Keep going until it's done](goals.html): Goals, schedules and races.
- [Primnox in a terminal](cli.html): The same thing from a prompt, or from a script.
:::

## Documents and charts

Ask for a PDF, a Word, Excel or PowerPoint file or a chart and it is made in your project folder. Primnox writes a small script there and runs it with `primnox-python`, its own Python with the libraries that takes, so nothing is installed into yours. The command asks first, as any other does in the session's mode.
