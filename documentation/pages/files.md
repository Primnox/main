---
title: Files and folders
lead: Everything Primnox writes on your computer, and the files you can write for it.
---
## The data folder

`Documents\Primnox2`, unless `PRIMNOX2_HOME` says otherwise.

| Name | What it is |
|---|---|
| `primnox.db` | Chats, memory, notes, the calendar and settings |
| `primnox.db.vault` | The sealed copy, when the database is encrypted |
| `assets\` | Files you attached and files Primnox made |
| `workspaces\` | Projects of files Primnox wrote in chats |
| `logs\backend.log` | What the engine did: each request, which model was tried, and why another took over. Look here first when something fails. |
| `logs\bridge.log` | The same for the connection to your subscriptions (Claude Code, Codex, Antigravity). |
| `traces\` | What was sent to the model, only if you turned traces on |
| `PRIMNOX.md` | Your own instructions for every Code project |
| `code_settings.json` | Your own rules, hooks and helper model for Code |
| `mcp.json` | Your own MCP servers |
| `agents\` | Your own agents |
| `plugins\` | Installed plugins |

:::warning
Don't edit `primnox.db` while Primnox is open, and don't keep the folder where two computers sync it at once.
:::

Keys aren't in here. They are in Windows Credential Manager, or your system's keychain.

## In a project

| Name | What it is |
|---|---|
| `PRIMNOX.md` | [Instructions](code-instructions.html) |
| `.primnox\settings.json` | [Rules](code-permissions.html) and [hooks](hooks.html) for everyone |
| `.primnox\settings.local.json` | The same, only for you |
| `.primnox\rules\`, `commands\`, `skills\`, `agents\` | [Rules for a part](code-instructions.html#rules-for-part-of-a-project), [commands and skills](code-customise.html), [agents](agents.html) |
| `.mcp.json` | [Servers](mcp.html) |

The same names under `.claude` are read too.
