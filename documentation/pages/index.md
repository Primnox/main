---
title: Primnox overview
nav: Overview
lead: Primnox is an AI app for your own computer. It chats, remembers, makes documents, writes code in your folders and works your apps, and your data stays with you.
---
Everything you say to Primnox, and everything it remembers, is in one database on your machine. It can use a model running on your own computer, with nothing sent anywhere, or a hosted one, with names and other personal details swapped out first.

:::warning
Primnox is in alpha: 2.0.0-alpha.4, and the work since that isn't in a download yet. These docs describe the code as it is today, and [Known limits](known-limits.html) lists what doesn't work well enough yet.
:::

## Where you can use it

:::tabs
== Desktop app
The whole of Primnox: chat, files, the workspace, Code, desktop control and local models. Windows is the main target. See [Install](install.html).

== Terminal
The same assistant, memory and tools, from a prompt. It talks to the desktop app's engine, so that has to be running.

```powershell
primnox "summarise this week's changes"
```

See [Primnox in a terminal](cli.html).

== Web
Chat and the workspace in a browser, with your chats encrypted before they leave the page. No Code, no desktop control and no local models. See [Primnox Web](web.html).
:::

## What you can do

:::cards
- [Chat](chat.html): Ask, attach files, branch, go back, and keep chats in folders and projects.
- [Work beside the chat](workspace.html): Documents, sheets, slides, designs and whiteboards you and Primnox both edit.
- [Code in your folders](code.html): Read, change and run a project, with your say over every step.
- [Remember](memory.html): Facts about you that last across chats, which you can see and delete.
- [Learn something](study.html): Lessons that are drawn as they are explained.
- [Use your apps](computer-control.html): Let Primnox work a window for you, and take it back with Esc.
:::

## Where to go next

- New here? [Install](install.html), then the [Quickstart](quickstart.html).
- Choosing a model? [Connect a model](models.html).
- Want to know what leaves your computer? [Privacy](privacy.html).
- Building on it? [How a reply is made](architecture.html) and [Build from source](build-from-source.html).
