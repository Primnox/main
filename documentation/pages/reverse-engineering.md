---
title: Take something apart
lead: Find out how a finished program, app, website or firmware works when you don't have its source.
---
A Code session can look inside things that are already built. This is done by [REA](https://github.com/morluto/rea), an open source program by morluto, which is part of Primnox: all 288 of its tools and its guide for the model.

There is nothing to install or set up. Open a folder in [Code](code.html) and ask:

```text
What does setup.exe do when it starts? It's in this folder.
Take this website apart and tell me how its 3D scene is drawn.
What changed between app-1.4.apk and app-1.5.apk?
Which messages does this firmware send, and when?
```

The first time, Primnox downloads REA: about 50 MB, and 35 to 60 MB more where your computer has no recent Node.js. That happens once. Each file has to match the checksum written in Primnox, or it isn't used.

## What it can look into

| | |
|---|---|
| Programs | Windows, Mac and Linux programs and libraries: what is in them, their text, what they call, how two versions differ |
| Apps | Android packages, Electron and other JavaScript apps, .NET, Java, Go, Rust, Python, Unity |
| Websites | The page open in the [browser beside the session](code.html): its scripts, what it loads and when |
| Other files | Firmware, installers, archives, databases, captured network traffic |
| Something running | What a program does while it runs, on this computer or on an Android phone |

Some of it needs a program you already have. Turning machine code back into something like source is done by Ghidra, Hopper or IDA, and Android code by JADX. REA finds them by itself, and says so when one is missing.

## What asks first

Reading a file in the session's folder asks nothing. These ask, in [Auto](code-permissions.html) too:

- a file somewhere else on your computer, unless you named it yourself, and any file that can hold keys
- starting a program, watching one that runs, and anything on a phone, every time
- looking into a browser other than the one beside the session

What REA reads becomes part of the conversation. With a hosted model, that is sent to it like everything else in a Code session.

To do without it, switch off **Take something apart to see how it works** in **Library › Skills**.

## What it is not for

REA is made for research, for finding faults, for learning, and for software that is yours or that you may examine. Its author doesn't support getting around copy protection or licence checks, cheating in games, or copying somebody's protected code, models and pictures, and Primnox doesn't either. Its own [disclaimer](https://github.com/morluto/rea/blob/main/DISCLAIMER.md) says more. What you may take apart also depends on the law where you live.

If you have a server of your own called `rea` in [`mcp.json`](mcp.html), Primnox uses that one.
