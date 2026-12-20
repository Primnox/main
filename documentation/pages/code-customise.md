---
title: Commands and skills
lead: Turn something you ask for often into a command.
---
## A command

Make a Markdown file. Its name is the command.

```markdown title=".primnox/commands/fix-issue.md"
---
description: Fix a GitHub issue and add a test
argument-hint: issue number
---
Read issue $ARGUMENTS on GitHub. Find the cause, write a test that fails, fix it,
and show me the change before you commit.
```

Now `/fix-issue 142` sends it. `$ARGUMENTS` is everything after the command; `$0` and `$1` are single words, and quotes keep words together.

| Put it in | And it works in |
|---|---|
| `.primnox/commands/` or `.claude/commands/` | This project |
| A folder inside those: `frontend/component.md` | This project, as `/frontend:component` |
| A [plugin](plugins.html) | Every project |

A command file is sent as text. Shell lines inside it are not run by themselves, so opening someone's project can't run anything.

## A skill

A skill is a folder with a `SKILL.md`, and works as a command as well:

```markdown title=".primnox/skills/release/SKILL.md"
---
name: release
description: Cut a release the way this team does it
---
1. Check that main is green.
2. Bump the version in the three files that hold it.
```

With `user-invocable: false` it stays out of the command list.

## Yours, in every project

Put commands in `commands` and skills in `code-skills`, in Primnox's data folder. A project's own command of the same name wins.

## A status line

A command of your own can write a line under the box: the branch, the time, what the session has cost. Put it in your `code_settings.json`, in Primnox's data folder, the way Claude Code takes it:

```json title="code_settings.json"
{ "statusLine": { "type": "command", "command": "python C:/Users/me/status.py" } }
```

It gets the session as JSON (`cwd`, `model`, `workspace`, `cost`, `effort`) and its first line is shown, asked again when a request ends and every 15 seconds. It must finish in 3 seconds.

Only your own settings are read for this, never a project's: a project's command would run by itself for anyone who opened it.

## How it answers

`/output-style` changes how Primnox talks in this project: **proactive**, **concise**, **explanatory** or **learning**, which leaves small pieces for you to write. It changes no permission.

Write your own in Markdown:

```markdown title=".primnox/output-styles/mentor.md"
---
name: mentor
description: Asks before it tells
---
Ask me one question that leads to the answer before you give it.
```

## Bring it from another app

`/import` finds what you already set up in Claude Code, Codex, Gemini CLI or Cursor: instructions, commands, skills, agents, styles, rules, hooks and MCP servers. Pick what to copy. Their files are not changed, and nothing of yours is replaced.

Hooks and servers run programs by themselves, so those are not ticked for you.

## Commands in a chat

Those are separate: **Settings › General › Your commands**.
