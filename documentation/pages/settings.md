---
title: Settings
lead: Every setting, and what it changes.
---
<!-- Written by documentation/build.mjs from the code. Change the code, not this page. -->

Open Settings with <kbd>Ctrl</kbd> <kbd>,</kbd> or from your name at the foot of the sidebar. The box at the top of Settings finds any of these by name, or by what you would call it.

## Account

| Setting | What it does |
|---|---|
| **Primnox account** | Who is signed in, and signing out. |
| **AI credits** | Whether Primnox pays for your replies, and a way to ask for that. See [Connect a model](models.html#ai-credits-from-primnox). |
| **Beta** | The three things the beta may send, each with its own switch. |
| **Signed-in devices** | Every phone, browser and computer signed in to your account. Sign out any of them, or every one but this. |
| **Chats on the web too** | Whether chats, projects, artifacts and memory are [the same in Primnox Web](web.html#the-same-chats-as-on-your-pc), how far that is, and what stays on this PC. |
| **Delete account** | Deletes your account and all that Primnox's server keeps of it, on Primnox Web. See [Primnox on the web](web.html#delete-your-account). |
| **Remote control** | Lets Primnox Web use this PC, in any browser signed in to the same account. Everything still runs here. |
| **Your PCs** | On Primnox Web: your PCs that are online, and a button to use one from this browser. |

## General

| Setting | What it does |
|---|---|
| **Your name** | What Primnox calls you, on Home and in a chat. Not told to a Code session, nor to somebody else at your keyboard. |
| **First steps** | The screens you began with, again: your name, what you use Primnox for, how it looks and what it does by itself. |
| **Service** | Whether the engine is running. |
| **Current model** | The model that answers now. |
| **Code sandbox** | What runs code safely on this computer: AppContainer, bubblewrap or nothing. |
| **Memory search models** | The two small models that find a memory by its meaning, about 160 MB. Without them memory is searched only by its words. |
| **Python libraries** | Whether the libraries for PDFs, Word and Excel files, charts, data and video are there. **Install** downloads them once, about 330 MB, into Primnox's own folder, not your Python. |
| **Database** | The database's version. |
| **Instructions for every chat** | What Primnox reads with every message: how you like answers, what you work on. |
| **Name chats automatically** | A chat gets a short name soon after it begins, and a new one if it turns to something else. A name you gave it stays. Off, a chat keeps the first words you wrote. |
| **Your commands** | Your own `/` commands: a name, and the words it puts in the box. |
| **Fix broken pages** | When a page Primnox just made breaks as it opens, or its Start button starts nothing, ask the model for one fix. |
| **Notifications** | Tells you when a reply is ready, fails or needs you while Primnox is in the background. It shows the chat's title and never the reply. |
| **Keep running when closed** | On Windows. Closing the window leaves Primnox running, so reminders, schedules and Code sessions go on. Its icon next to the clock opens it or quits it. The first time you close the window, Primnox asks which you want. |
| **Open with Windows** | On Windows. Starts Primnox when you sign in. If it keeps running when closed, it starts without its window. |
| **Calendar reminders** | Pops up before something in your calendar starts, while Primnox is open. One you missed while it was closed shows when you open it. |
| **Break reminders** | A gentle note after a while of use. It never stops anything. |
| **Quiet hours** | Hours you'd rather not be working. One reminder when they begin. |

## Appearance

| Setting | What it does |
|---|---|
| **Appearance** | Dark, light or the same as your system. |
| **Style** | What the whole app is made of. Flat is the default: solid tiles and line drawings. Poured lets the drop do the work and pour answers out. Liquid is glossy, with light in it. It changes Home, chats, [cards](chat.html#cards), and what you see while Primnox thinks. |
| **Colour** | The colour of what moves and what is selected. Lavender is the default, and Your own can be any colour: one too dark or pale to read is moved just enough. |
| **Background** | How dark the dark look is. Pure black is the default. Time of day is black at night, cool in the morning and warm by evening. |
| **Density** | How much room there is between things. Text keeps its size. |
| **Text size** | How big the words in a chat are. |
| **Cards** | How the [cards](chat.html#cards) in a reply look. Calm is the default: soft colours, like the rest of Primnox. Loud is bright, with big fonts and patterns. Varied gives each card a different look. No cards leaves text only. |
| **Easier reading** | A clearer font with more space: Atkinson Hyperlegible, OpenDyslexic or Verdana. |
| **Response font** | Sets replies in a serif font. |
| **Motion** | Less movement. Your system's own setting is followed as well. |

## Models

| Setting | What it does |
|---|---|
| **Your AI subscriptions** | Codex, for chats and Code on your ChatGPT plan, and Antigravity, which works in Code sessions on your Google plan. Claude Code is here too: it works in Code sessions on your Claude API key. Install them or sign in here. See [Let Antigravity do the work](code.html#let-antigravity-do-the-work). |
| **Your providers** | Every model you have connected. Add, test, change and choose them here. See [Connect a model](models.html). |
| **Compare** | What each provider can do, side by side, and how fast it begins to answer. |
| **Routing** | What is tried next when a model fails, and how each has been doing. |

## Tuning

| Setting | What it does |
|---|---|
| **Tuning** | Every number you can change. [The list](tuning.html). |

## Integrations

| Setting | What it does |
|---|---|
| **Integrations** | Connect GitHub, Google, Notion and Slack. See [Apps and the web](integrations.html). |
| **Let Primnox search and read the web** | Whether Primnox may look things up online. |

## Tools

| Setting | What it does |
|---|---|
| **Tools** | The [skills](skills.html) and [tools](tools.html) Primnox has, and adding more skills. |

## Privacy & Security

| Setting | What it does |
|---|---|
| **Privacy Mirror** | Swaps personal details for placeholders before anything goes to a hosted model. See [Privacy](privacy.html#the-privacy-mirror). |
| **Detection model** | The small model that finds names and addresses, about 370 MB. **Continue without it** leaves only the patterns, and **Download** fetches it. See [Privacy](privacy.html#the-privacy-mirror). |
| **Count incognito replies** | Whether a reply in an incognito chat is added to a day's totals: that it came, from which model and how fast. Never a word of it, and not whose it was. |
| **Files that chats make** | On Primnox Web: whether a file you ask for is made on Primnox’s computer, which is quicker, or in your browser, which nothing leaves. |
| **Shared chats** | The chats you made a link for, how long each link works, and a button that stops it. |
| **Export your chats** | Saves every chat as one Markdown file. |
| **Encrypted database** | Encrypts everything Primnox keeps with a key made from 12 words. Takes effect when Primnox next starts. |
| **What leaves this device** | A short guide to what is sent, and when. |

## Advanced

| Setting | What it does |
|---|---|
| **Permissions** | How much Primnox asks in chats. **Always ask:** every tool that can change something. **Ask for shell only:** code in the sandbox runs, shell commands ask. **Never ask:** nothing asks, except the [tools that always do](tools.html). |
| **Extended thinking** | Lets Anthropic models that can, think before they answer, and shows it above the reply. |
| **Keep old versions of regenerated files** | Keeps the earlier copy when Primnox makes a file again. |
| **Record a trace for every turn** | Writes what was sent to the model to the disk, for finding faults. Off by default, because it holds your words. |
| **Use the echo provider** | Answers with your own words, with no model and no network. For telling whose fault it is. |

## Benchmark

| Setting | What it does |
|---|---|
| **New run** | Measures how Primnox does on real tasks with the model you use. |
| **Past benchmark runs** | What earlier runs found. |

## Help

| Setting | What it does |
|---|---|
| **Help** | Short guides inside the app. |

## About

| Setting | What it does |
|---|---|
| **Check for updates automatically** | Looks when Primnox starts, every hour, and when you come back to it. Nothing installs by itself. |
| **Primnox** | The version, and looking for an update. |
