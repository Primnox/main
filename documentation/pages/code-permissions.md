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

Primnox works through the task by itself. It still stops for a command that:

- deletes files, or throws away work or changes the history in git
- sends something out: `git push`, `npm publish`, a deploy, `ssh`, looking up a name with `ping` or `nslookup`
- reaches the internet with `curl` and the like, or downloads something from an address: `git clone`, a package from a URL, `npx` with a program your project doesn't have (installing a package by name goes ahead)
- has code written into it that opens a connection or starts another program, such as `python -c` or `node -e`
- talks to Primnox itself
- changes the computer: programs, services, the registry, global installs
- may show a password or key
- reaches outside the project folder, or makes a link that could lead there
- hides what it runs or opens, such as a name put together from pieces, or may change a file that runs by itself later

It says which of these it was. Your project's `deny` and `ask` rules hold as well.

This reads the command, not what a script does once it is running. A script Primnox writes and then starts can do more than its command says, so use Auto in a project you trust and have in git. A session starts in **Auto** only if you pick it.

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

Outside a Code session, Primnox runs code in a [sandbox](security.html#the-sandbox) that can't see your files. How much it asks there is in **Settings › Advanced › Permissions**.
