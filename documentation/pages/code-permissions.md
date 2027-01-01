---
title: Modes and permissions
lead: What Primnox may do in a project without asking, and what it never may.
---
## Modes

<kbd>Shift</kbd> <kbd>Tab</kbd> goes round the four. Each session has its own.

| Mode | Reading | Editing | Commands |
|---|---|---|---|
| **Ask before edits** | goes ahead | asks, showing the change | ask |
| **Edit automatically** | goes ahead | goes ahead | ask |
| **Auto** | goes ahead | goes ahead | go ahead, with the stops below |
| **Plan mode** | goes ahead | not possible | only to look |

When it asks, you see the exact change or the exact command, and a warning on commands that delete, publish or reach outside the project. If you say **no**, Primnox goes on without it. Tell it what to do instead in your next message.

**Always allow** on a command remembers it for that session. `/permissions` lists those and takes them back.

## Auto

Primnox works through the task by itself, to its end, and asks only where it matters. A command that needs your yes doesn't hold up the rest: Primnox leaves it for later, goes on with everything that can be done without it, and asks at the end, if the task still needs it. So you can walk away, and when you come back the work is done but for that. The step is marked "left for later", with the reason.

It looks at files and folders anywhere on the PC and downloads files without asking. These go ahead too:

- **What a build makes again.** `dist`, `node_modules` and the like, a file Primnox made in this session, a file git has as it is, a dev server's port freed or the server ended.
- **Looking for something.** Searching your files for "token" or "password", as long as no file with keys lies where it looks; which version of a library is there; whether a variable is set, yes or no; what a git setting is.
- **What can be brought back.** When a command deletes files in the project, or has git throw changes away, Primnox keeps a copy first, and [Rewind](code-rewind.html) on that request puts them back. That holds for up to 300 files and 20 MB in one command, none over 2 MB, and never for `.env` files and keys: past that it asks. Commits and branches stay in git's own log.
- **What everybody uses.** `npx` with a package that is downloaded more than 10,000 times a week (Primnox asks npm; a misspelled or made-up name isn't), developer tools such as Python, Node, Git or ffmpeg with `winget`, `choco`, `scoop` or `brew`, and packages for all your projects.
- **A branch of its own.** `git push` to your project's remote, as long as it isn't `main` or another branch things are built from, and you haven't said not to push. It can be deleted again.
- **What you asked for in that message.** "Fix it and push" pushes, to `main` as well. The same goes for "open a pull request", "merge it", "make a release", "deploy it", a tool you name to install, or a pull request you name by its number.

A command needs your yes when it:

- shows a password or key: what is in a `.env` file, all environment variables at once, keys kept by a cloud service
- posts, publishes or deploys something you didn't ask for; and always for `npm publish`, a push by force that isn't on a branch of its own, `ssh`, or changing what runs in your cloud
- sends anything with a web request, asks an address on your own network, or uses an address that is only worked out as it runs
- deletes more than Rewind could bring back, or the data Docker keeps for your project
- fetches a package or program hardly anybody uses, or a package from an address you didn't give
- runs what it downloaded or cloned by itself, the first time it does something with it
- changes the computer: other programs, services, the registry, your PATH
- changes something outside the project folder. Making a new folder there, and saving or unpacking a download into a new place, go ahead
- has code written into it that opens a connection or starts a program that would ask itself
- reads Primnox's own data (your chats, account and keys), or a file on another computer on your network
- makes a link, which could lead out of the project folder
- hides what it runs or opens, such as a name put together from pieces, or may change a file that runs by itself later

It says which of these it was. Your project's `deny` and `ask` rules hold as well, and an `ask` rule asks at once. So do Antigravity and Claude Code in a session, which wait for their answer. Opening something in another app or your browser asks, unless it is one of the project's own files or a page on this computer, and adding a folder to the session always asks. A folder you added counts as part of the project from then on.

This reads the command, not what a script does once it is running. A script Primnox writes and then starts can do more than its command says, so use Auto in a project you trust and have in git. What Primnox reads anywhere on the PC goes to the model you chose, so for private files use a local model or another mode. A session starts in **Auto** only if you pick it.

### On other people's sites

In the [browser beside the session](code.html), Primnox asks before it clicks, types, presses a key or picks from a list on a site that isn't on this computer. That holds in every mode, Auto too: what a site is told can't be taken back, and what stands on it may be written to steer a model. Reading a page, or watching a video on it, asks nothing. An address on your own network asks before it is opened. Primnox's own address is never opened, and a site can't send the browser to anything on your computer, but back to your app after a sign-in.

A rule on a site covers both: `"deny": ["WebFetch(domain:example.com)"]`.

### When something is taken apart

[REA](reverse-engineering.html) reads files in the session's folder and the page in the session's browser without a question. A file elsewhere on your computer that you didn't name, and one that can hold keys, asks once in a session. Starting a program, watching one and reaching a phone ask every time, in Auto too.

## Rules for a project

Write rules in `.primnox/settings.json` in the project, or in your own `code_settings.json` for every project. Primnox reads `.claude/settings.json` as well, so rules you already have work.

```json title=".primnox/settings.json"
{
  "permissions": {
    "allow": ["Bash(npm test:*)", "Bash(git status)"],
    "ask":   ["Bash(git push:*)"],
    "deny":  ["Read(.env)", "Edit(migrations/**)", "Bash(rm:*)"]
  }
}
```

| List | What it does |
|---|---|
| `deny` | Refused, always. Nothing overrides it. |
| `ask` | Asks every time, whatever the mode, an allow rule or a hook says. |
| `allow` | Goes ahead without asking. |

They are looked at in that order: deny, then ask, then allow.

### How to write one

| Rule | Covers |
|---|---|
| `Bash` | Every command |
| `Bash(npm test:*)` | `npm test` and anything after it, but not `npm testing` |
| `Bash(git status)` | Exactly that |
| `Edit(src/**)` | Changing files under `src` |
| `Read(.env)` | Reading any file named `.env`, in any folder |
| `mcp__github` | Every tool of the `github` [server](mcp.html) |

Tools go by their names here (`code_run`, `code_edit`) or by Claude Code's (`Bash`, `Edit`, `Write`, `Read`, `Grep`, `Glob`).

A command joined to another (`npm test; rm -rf x`) is never covered by an allow rule, while a deny or ask rule sees every part of it.

### Rules that come with a project

Deny and ask rules in a project's files apply at once, because they only make Primnox more careful. **Allow** rules wait for you: the session shows them, and they do nothing until you approve them. If the file changes, they wait again.

## Files that always ask

Some files can run code or hold secrets. Changing one asks every time, in every mode: `.git`, `.env` files, keys and certificates, `.npmrc`, `.mcp.json`, agents, GitHub workflows, VS Code's tasks and settings, and the permission files themselves.

Adding a folder outside the session asks every time too, in every mode. See [Work across two folders](code-workflows.html#work-across-two-folders).

## Commands from a chat

A Code session has no sandbox: its commands run in your project, and the modes and rules on this page are what stands before them. Outside a Code session, Primnox runs code in a [sandbox](security.html#the-sandbox) that can't see your files. How much it asks there is in **Settings › Advanced › Permissions**.
