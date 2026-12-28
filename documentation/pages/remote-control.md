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

The PC has to be on, with Primnox open and signed in. Close it, or turn the switch off, and the bar says it isn't online; it picks up again by itself when the PC is back.

A connection that drops comes back by itself too, after the PC sleeps, the Wi-Fi changes or Primnox's server is updated. What you do in the browser meanwhile waits up to 20 seconds for it.

## Who can use it

Only you. A browser is linked only to a PC signed in to **the same Primnox account**, so there are no codes to pair. The flip side: anyone who can sign in to your account can use a PC that has remote control on. Keep your password to yourself, and turn the switch off on a PC you don't want reached.

### See who is using your PC

On the PC, **Settings › Account › Remote control** lists every browser that is using it, such as **Chrome on Android**, and since when. Each open tab is a line of its own.

**Disconnect** sends one off, and **Disconnect all** every one. A tab you disconnect stays off, also when it is reloaded, until somebody presses **Connect again** in it.

:::warning
Disconnecting doesn't lock anyone out: whoever is signed in to your account can connect again. To keep a phone or browser out, sign it out under **Settings › Account › Signed-in devices**, or turn remote control off.
:::

## What the server sees

Nothing it can read. The browser and the PC agree on keys of their own when they connect, and everything between them is encrypted with those keys. The Primnox server only passes the pieces along, and keeps none of them.

## What stays on the PC

A browser using your PC can't change:

- remote control itself
- your account: signing out, backup, GitHub
- the encrypted database and its twelve words
- exporting or importing your model keys
- installing or signing in to Codex or Antigravity
- signing in to Google

Those are hidden in the browser, and the PC refuses them even if asked. Do them at the PC.

Anything that asks before it acts, such as running a command in a Code session, still asks, in the browser.

## The terminal

A Code session's terminal works from the browser. If the connection drops, it says **Disconnected. Reconnecting…** and comes back by itself, with what it printed meanwhile.

## If it won't connect

Look at **Settings › Account › Remote control** on the PC first. The line under the switch says what is wrong:

| It says | What to do |
|---|---|
| **On. Open Primnox Web, signed in to this account, to use this PC.** | The PC is ready. In the browser, check that you are signed in to the same account. |
| **Sign in to your Primnox account on this PC to use it from Primnox Web.** | Sign in on the PC. It connects within a few seconds. |
| **This PC's sign-in has ended.** | Sign out in **Settings › Account**, then sign in again. |
| **Primnox's sign-in service can't be reached.** or **Primnox Web's server can't be reached.** | Check the PC's internet connection. It keeps trying, so there is nothing to press. |
| **Another copy of Primnox on this PC is using remote control.** | Close one of the two. The other takes over in about a minute. |

If the browser can't reach Primnox's server, or the server turned it away, **Your PCs** and the bar at the top say so. A tab opened while the PC is off waits for it, and **Back to Primnox Web** is there meanwhile.
