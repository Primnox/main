---
title: Primnox in a terminal
nav: Terminal
lead: The same assistant, memory and tools from a prompt, a pipe or a script.
---
It comes with Primnox. Open any terminal and type its name:

```powershell
primnox
```

In a project's folder, this opens a [Code session](code.html) there:

```powershell
primnox code
```

If Primnox isn't open, it asks whether to open it. A terminal that was open while you installed Primnox doesn't know the word yet: open a new one.

## The screen

Your chats and projects are on the left, the conversation is in the middle, and you write at the bottom. Replies appear as they are written. What Primnox does on the way is a line each, and Enter or a click opens one. When it wants to do something that needs your yes, it shows the change or the command, and you answer with a key.

| Key | What it does |
|---|---|
| Enter | Sends. While a reply is coming, what you send waits its turn |
| Ctrl+J | A new line |
| Esc | Stops the reply |
| Up, Down | What you wrote before |
| `/` | Commands, and your project's own |
| `@` | A file. You can also drop one on the window |
| Ctrl+K | Finds anything: a chat, a model, a command |
| Ctrl+N, Ctrl+O | A new chat, another chat |
| Ctrl+L | Chooses the model |
| Shift+Tab | In a Code session: how much it does without asking |
| Ctrl+G | In a Code session: what has changed, file by file |
| Ctrl+Y | Copies the last reply |
| Ctrl+B | Shows or hides the list |
| F1 | All keys and commands |

`!` in front of a line runs it in your own shell. `/theme` changes the colours, one of them being your terminal's own. Files Primnox makes are saved in `Downloads\Primnox`.

For line by line instead of the whole screen, start it with `--plain`.

## Without the screen

One question, and only the answer comes out, so it fits in a pipe or a script:

```powershell
primnox "make me a 7 slide deck about volcanoes"
```

```powershell
Get-Content notes.txt | primnox "summarise this"
```

## Commands

| Command | What it does |
|---|---|
| `primnox` | The screen, with a new chat. `-c` goes on with the last one, `-s` opens one by name or number. |
| `primnox ask` | One question, then exits |
| `primnox code` | A [Code session](code.html) in the folder you are in |
| `primnox review` | Reviews staged changes, or a branch with `--base main` |
| `primnox sessions` | `list`, `show`, `search`, `export`, `archive`, `delete` |
| `primnox models` | Lists your models; `set NAME` chooses one |
| `primnox memory` | What it remembers, with a word to search for |
| `primnox usage` | Replies, tokens and cost |
| `primnox tools` | Every tool and whether it asks |
| `primnox status`, `primnox doctor` | Whether everything it needs is there |

Useful anywhere: `--json` prints one JSON document, `--model NAME` picks a model, `--incognito` saves nothing, `--yes` answers its questions with "once", `--start` opens Primnox first if it isn't open.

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

## Not found?

The installer adds Primnox's folder to the `PATH` of your Windows account. If you take it out there, updates leave it out. From the source code, `backend\primnox.cmd` is the same program.
