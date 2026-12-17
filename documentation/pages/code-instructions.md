---
title: Project instructions
lead: Write down how your project works, and every session starts knowing it.
---
Put a `PRIMNOX.md` in the project's folder. Primnox reads it at the start of every request.

```markdown title="PRIMNOX.md"
# Shop

- Use pnpm, never npm.
- Run `pnpm test` before you finish. One file: `pnpm test cart`.
- Prices are whole cents. Never use floats for money.
- `legacy/` is being removed: don't add to it.
```

`/init` writes a first one from what is in the project. `# use pnpm, not npm` in the message box adds a line to it. `/memory` opens it for editing.

## Where Primnox looks

| File | For |
|---|---|
| `PRIMNOX.md`, or else `CLAUDE.md`, `.claude/CLAUDE.md`, `AGENTS.md` | The project. The first one found is used. |
| `PRIMNOX.local.md`, `CLAUDE.local.md` | You, in this project. Keep them out of git. |
| `.primnox/rules/*.md`, `.claude/rules/*.md` | One subject each |
| `PRIMNOX.md` in [the data folder](files.html) | You, in every project |

`/status` lists what was read and how long it is. Altogether the first 16,000 characters are used, so shorter is better.

## Rules for part of a project

```markdown title=".primnox/rules/api.md"
---
paths: src/api/**
---
Every route checks the session first. Errors are sentences a person can act on.
```

Primnox is told which files the rule is for, and applies it when it works on them.

## Bring in another file

`@docs/style.md` in an instructions file adds that file. It has to be inside the project.

## What belongs in it

Write what the code can't say: which command to use, what not to touch, why something odd is the way it is. Leave out what anyone would see by reading the code. A line that is wrong does more harm than one that is missing.
