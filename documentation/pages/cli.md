---
title: Primnox in a terminal
nav: Terminal
lead: The same assistant, memory and tools from a prompt, a pipe or a script.
---
`primnox` talks to the engine on your computer, so Primnox has to be running. It comes with the source code, as `backend\primnox.cmd`; add that folder to your `PATH` to call it from anywhere.

```powershell
primnox
```

```powershell
primnox "make me a 7 slide deck about volcanoes"
```

```powershell
Get-Content notes.txt | primnox "summarise this"
```

## Commands

| Command | What it does |
|---|---|
| `primnox` | A chat. `-c` goes on with the last one, `-s` opens one by name or number. |
| `primnox ask` | One question, then exits |
| `primnox code` | A [Code session](code.html) in the folder you are in |
| `primnox review` | Reviews staged changes, or a branch with `--base main` |
| `primnox sessions` | `list`, `show`, `search`, `export`, `archive`, `delete` |
| `primnox models` | Lists your models; `set NAME` chooses one |
| `primnox memory` | What it remembers, with a word to search for |
| `primnox usage` | Replies, tokens and cost |
| `primnox tools` | Every tool and whether it asks |
| `primnox status`, `primnox doctor` | Whether everything it needs is there |

Useful anywhere: `--json` prints one JSON document, `--model NAME` picks a model, `--incognito` saves nothing, `--yes` answers its questions with "once".

In a chat, type `/help` for what works there. `!dir` runs a command in your own shell and `@report.pdf` attaches a file.

## Code without a person there

```powershell
primnox code "fix the failing test" --mode edits --yes
```

```powershell
primnox code "run the tests, fix what fails" --every 15m --until "ALL PASS" --times 8
```

With nobody to ask and no `--yes`, edits and commands are refused. The project's [rules and hooks](code-permissions.html) apply either way.

:::warning
`--yes` lets it run any command your rules don't deny. Use it where a mistake is cheap: a branch, a copy, a machine made for it.
:::

## Exit codes

| Code | Meaning |
|---|---|
| 0 | It finished |
| 1 | It failed, or a review found something that should stop the commit |
| 2 | The command was written wrongly |
| 3 | Primnox isn't running |
| 130 | You stopped it |
