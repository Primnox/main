---
title: Security
lead: What keeps the model, the pages it makes and the sites it reads away from what they shouldn't touch.
---
The model is treated as someone who means well and can be fooled. A web page or a document can contain text written to trick it. So what matters is enforced by code, not by asking the model nicely.

## The sandbox

Code the model writes in a chat runs shut in by the operating system: an **AppContainer** on Windows, **bubblewrap** on Linux. It has no network, sees none of your folders, and has limits on time, memory and disk.

What a run leaves in its folder is all that comes back from it; a link to a file somewhere else isn't followed.

The browser that looks at web pages for a chat (`look_at_page`) is shut in the same way on Windows, in a container of its own. It reaches the public internet and nothing else: not your files, not this computer's other programs, not your network. Each page is opened afresh and nothing of it stays.

Where neither exists, the code isn't run. `PRIMNOX2_ALLOW_UNSANDBOXED=1` overrides that, and you shouldn't need it.

## Asking

Tools that reach your real computer ask every time, whatever the settings say, because no sandbox stands behind them: working a window, starting an app, changing your files, opening something. See [which tools ask](tools.html).

A Code session works on your real files and has no sandbox at all: what runs there runs in your project, as you. There the safety is [modes, rules](code-permissions.html), files that always ask, and [going back](code-rewind.html).

## Pages Primnox makes

An artifact runs in a frame that is cut off from Primnox and has no network, so a page can't send your data anywhere. It can't open a frame of its own inside itself either, which was a way round that. Downloads and saved data go through a narrow door that Primnox watches.

## Reading the web

Primnox opens only public addresses, checks each redirect again, and connects to exactly the address it checked, so a site can't point it at your own network.

## The engine

It listens on `127.0.0.1` only, and answers only Primnox's own window. The app makes a new key each time it starts and sends it with every request; a request without it is refused, so a website you have open can't use the engine, and neither can a command a Code session runs.

The [terminal client](cli.html) reads the key from a file in your data folder that only your account can open. So this doesn't stop a program you run yourself that looks for that file. An engine you start by hand with `python run.py` has no key and asks for none.

## Remote control

A browser reaches your PC only when the PC has [remote control](remote-control.html) on and both are signed in to the same account. What passes between them is encrypted end to end with keys they agree on; the server in between can't read it. Account, encryption, key export and sign-in changes are refused from a browser, by the PC itself.

## Primnox Web

Each account's rows in the database can be read only by that account. Users can't write the tables the server keeps (roles, AI credits and requests for them); only the server writes them. The server answers at most 600 requests a minute per account, and keeps at most about 50 MB of chats for each, so no one account can fill the database for everyone. Attachments are capped at 25 MB, and private to their owner. Deleting an account asks for its email address, and the account itself goes last: if any part couldn't be deleted, it is still there to ask again.

When a reply [makes a file](web.html#files-it-makes), what the model wrote runs in a box of its own. In your browser, that box has no internet and can't reach your chats, your keys or your sign-in, because the browser treats it as a different site. On Primnox's computer, if you chose that, it is a machine at Amazon that serves that one chat and nothing else, without internet and without a log; your browser talks to it directly, so the files don't pass through Primnox's server. Either way it gets the files of that chat it names, and nothing else, and what it wrote is deleted after each file.

If you say yes to [the same chats on the web](web.html#the-same-chats-as-on-your-pc), your PC seals each record with AES-256 before it leaves, bound to what it is, so the server can't swap one for another. The key is in your system's keychain on the PC, and goes when you sign out. A browser using your PC through remote control can't switch this on or off.

## A project you didn't write

Opening a folder runs nothing. Its instructions are read. Programs named in its own git settings (a file watcher, a filter, a diff tool) aren't run when Primnox looks at the project; its git hooks do run when you commit or push, as they would in a terminal. Its allow rules, hooks and servers do nothing until you approve them, and approval is for that exact text.

## Keys

API keys and tokens are in your system's keychain. A key belongs to one host: if a service or an MCP server redirects a request elsewhere, the key is dropped, and if you change a provider's address to another host, the saved key is forgotten and you enter the one for the new address. Programs Primnox starts, such as a Code command, a hook, git or an MCP server, aren't given your model key.

## Report a security problem

Please don't open a public issue. Write to the maintainers privately, through the security page of [the Primnox repository](https://github.com/Primnox/public).
