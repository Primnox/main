---
title: Security
lead: What keeps the model, the pages it makes and the sites it reads away from what they shouldn't touch.
---
The model is treated as someone who means well and can be fooled. A web page or a document can contain text written to trick it. So what matters is enforced by code, not by asking the model nicely.

## The sandbox

Code the model writes in a chat runs shut in by the operating system: an **AppContainer** on Windows, **bubblewrap** on Linux. It has no network, sees none of your folders, and has limits on time, memory and disk.

Where neither exists, the code isn't run. `PRIMNOX2_ALLOW_UNSANDBOXED=1` overrides that, and you shouldn't need it.

## Asking

Tools that reach your real computer ask every time, whatever the settings say, because no sandbox stands behind them: working a window, starting an app, changing your files, opening something. See [which tools ask](tools.html).

A Code session works on your real files without a sandbox. There the safety is [modes, rules](code-permissions.html), files that always ask, and [going back](code-rewind.html).

## Pages Primnox makes

An artifact runs in a frame that is cut off from Primnox and has no network, so a page can't send your data anywhere. Downloads and saved data go through a narrow door that Primnox watches.

## Reading the web

Primnox opens only public addresses, checks each redirect again, and connects to exactly the address it checked, so a site can't point it at your own network.

## The engine

It listens on `127.0.0.1` only. A request that would change something has to come from an origin Primnox knows, so a website you have open can't use it.

## Remote control

A browser reaches your PC only when the PC has [remote control](remote-control.html) on and both are signed in to the same account. What passes between them is encrypted end to end with keys they agree on; the server in between can't read it. Account, backup, encryption, key export and sign-in changes are refused from a browser, by the PC itself.

## Primnox Web

Each account's rows in the database can be read only by that account. Users can't write the tables the server keeps (roles, beta credit, GitHub connections, sync state); only the server writes them. The server answers at most 600 requests a minute per account. Attachments are capped at 25 MB, and private to their owner.

## A project you didn't write

Opening a folder runs nothing. Its instructions are read. Its allow rules, hooks and servers do nothing until you approve them, and approval is for that exact text.

## Keys

API keys and tokens are in your system's keychain. A key belongs to one host: if a service redirects a request elsewhere, the key is dropped.

## Found a hole?

Please don't open a public issue. Write to the maintainers privately, through the security page of [the Primnox repository](https://github.com/Primnox/public).
