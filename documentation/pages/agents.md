---
title: Agents
lead: Helpers with a job, their own instructions and only the tools you give them.
---
When a question needs a lot of reading, Primnox can send **helpers**: up to three at once, each reading on its own and reporting back. Your session gets the answer and not the twenty files.

A **named agent** is a helper you describe.

```markdown title=".primnox/agents/reviewer.md"
---
name: reviewer
description: Reviews a change for bugs and missing tests
tools: Read, Grep, Glob, Bash
model: My fast model
---
You review code. Report each problem with the file and line, what goes wrong,
and how sure you are. Say so when you find nothing.
```

Primnox picks one by its description, or when you name it: "have the reviewer look at this".

| Line | What it does |
|---|---|
| `description` | When to use it. Write this one carefully: it is how Primnox chooses. |
| `tools` | What it may use. Without this line it can only look. |
| `model` | One of your saved models. Without it, the session's. |

Put agents in `.primnox/agents` or `.claude/agents` in a project, or in `agents` in [the data folder](files.html) for every project. `/agents` lists them.

## What they may do

An agent that can edit or run commands asks exactly as the session would, and follows the same rules and hooks. In plan mode it can't edit either.

## A cheaper model for looking around

`"helperModel": "My fast model"` in your own `code_settings.json` uses that model for ordinary helpers.
