---
title: Use your PC from the web
nav: Remote control
lead: Open Primnox Web anywhere and use the Primnox on your PC: its chats, its models, its files and Primnox Code.
---
With remote control on, a browser signed in to [Primnox Web](web.html) can become your PC's own Primnox. Everything you see is the desktop app, and the PC does the work: local models, your files, Code sessions and their terminals.

## Turn it on

:::steps
1. On the PC, sign in to your Primnox account.
2. Open **Settings › Account › Remote control** and turn it on. The PC's name is what your browser will show; change it there if you like.
3. In Primnox Web, open **Settings › Account › Your PCs**. Your PC is listed while it is online. Choose **Use this PC**.
:::

A bar across the top says which PC you are using, and whether it can be reached. **Back to Primnox Web** returns you to the web app.

The PC has to be on, with Primnox running and signed in; on Windows its window may be closed. Quit it, or turn the switch off, and the bar says it isn't online; it picks up again by itself when the PC is back.

## Who can use it

Only you. A browser is linked only to a PC signed in to **the same Primnox account**, so there are no codes to pair. The flip side: anyone who can sign in to your account can use a PC that has remote control on. Keep your password to yourself, and turn the switch off on a PC you don't want reached.

On the PC, **Settings › Account › Remote control** shows how many browsers are using it. **Disconnect them** closes every one at once.

## What the server sees

Nothing it can read. The browser and the PC agree on keys of their own when they connect, and everything between them is encrypted with those keys. The Primnox server only passes the pieces along, and keeps none of them.

## What stays on the PC

A browser using your PC can't change:

- remote control itself
- your account, such as signing out
- the encrypted database and its twelve words
- exporting or importing your model keys
- installing or signing in to Codex or Antigravity
- signing in to Google

Those are hidden in the browser, and the PC refuses them even if asked. Do them at the PC.

Anything that asks before it acts, such as running a command in a Code session, still asks, in the browser.

## The terminal

A Code session's terminal works from the browser. If the connection drops, it says **Disconnected. Reconnecting…** and comes back by itself, with what it printed meanwhile.
