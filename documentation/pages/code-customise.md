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

## Commands in a chat

Those are separate: **Settings › General › Your commands**.
