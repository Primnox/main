---
title: Known limits
lead: What doesn't work, or not well enough, said plainly.
---
## Privacy Mirror

It is off until you [switch it on](privacy.html#the-privacy-mirror). Then Primnox swaps personal details for placeholders before a request goes to a hosted model. It misses some.

- Without its model, which the installer lets you leave out, it finds no names or addresses at all, only what has a fixed form.
- On a test of 560 hard cases, **18 of 633 personal details got through**. Less common names in Indian scripts and names with an ending stuck to them ("Rohitse") are the weak ones.
- In Hindi and Telugu written in Latin letters more names get through than in English, and greetings such as "namaste" are taken for names.
- Pictures can't be checked this way, so while it's on a message with a picture isn't sent to a hosted model. Primnox tells you. Of a PDF or Word file only the words go.
- It also takes ordinary words for personal details, most of all in code: about once in 870 characters of it, as when a colour called `amber` becomes a first name. The reply comes back right, but a model writing code in a chat works with some odd placeholders.
- [Code sessions](code.html) don't use it: what they send to a hosted model goes as it is.

If something must not leave your computer, use a [local model](local-models.html). Then nothing is sent at all.

## The sandbox

- On Windows, code in the sandbox can still read parts of the registry that every program can read.
- The limit on disk space is checked every moment or so, and a very quick burst can go past it.

## Encryption

If you encrypt the database and your computer's keychain loses the key, the app has no screen for getting back in with your 12 words yet. Primnox makes no backup of its own either: [keep a copy](privacy.html#keep-a-copy-yourself) of what matters.

## Using your apps

Letting Primnox work a window is experimental. It does best with ordinary apps and web pages, and worst with games and programs that draw everything themselves.

## Code

- Going back to an earlier point restores files Primnox edited, and those a command deleted in Auto without asking you. What else a **command** changed can't be put back.
- Schedules and goals run only while Primnox is running. On Windows that can be [without its window](settings.html#general).
- A session has one folder. Other folders can't be added to it.

## The workspace

- Charts don't travel: they are left out of a saved Excel file, and left behind when you open one.
- Two people can't edit one file together. A [chat can be shared](chat.html#share-a-chat) by a link, to read; files, artifacts and Code sessions can't.

## Linux and macOS

Chat, the workspace and the parts of Code that don't need a terminal work from source. Missing: desktop control, your-files tools, the built-in terminal, and, on macOS, the sandbox, so code won't run there.

## The same chats on the web

- Files don't go along, only their names.
- A very long message, more than about 500 KB with everything a reply did, stays on the PC.
- Settings, models and keys are set in each place.
- A chat that a model on your PC answered in stays there for good, also if a hosted one goes on with it.

## Remote control

- The PC has to be on, awake, with Primnox open and signed in.
- Anyone who can sign in to your account can use a PC with the switch on; there is no second code.
- Some things can only be done at the PC: see [what stays on the PC](remote-control.html#what-stays-on-the-pc).

## Signing in

The first sign-in needs the internet. After it, Primnox opens and works offline with a local model.
