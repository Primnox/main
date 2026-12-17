---
title: Commands
lead: The 51 commands in a Code session, and the ones in a chat.
---
<!-- Written by documentation/build.mjs from the code. Change the code, not this page. -->

Type `/` in the box to see them and keep typing to narrow the list. Words after a command go with it: `/test only the API`.

## Change how it works

| Command | What it does |
|---|---|
| `/plan` | Switch to plan mode: look first, propose a plan |
| `/auto` | Edits apply without asking |
| `/ask` | Ask before every edit |
| `/import` | Bring your setup from Claude Code, Codex, Gemini CLI or Cursor |
| `/fewer-permission-prompts` | Stop being asked about commands you always allow |
| `/output-style` | Change how Primnox answers: shorter, explaining, teaching |
| `/check` | A command Primnox runs after it changes files |
| `/model` | Choose the model |
| `/effort` | Choose how hard the model thinks |
| `/permissions` | Commands that run without asking |
| `/hooks` | Permission rules and hooks for this project |
| `/mcp` | MCP servers and their tools |
| `/agents` | Named agents Primnox can hand work to |
| `/plugins` | Install and turn on plugins |
| `/memory` | Edit the project’s or your own instructions |

## Keep going by itself

| Command | What it does |
|---|---|
| `/batch` | Split one big change into parts done at the same time: /batch move every form to the new input |
| `/goal` | Keep working until something is true: /goal all tests pass |
| `/loop` | Run a prompt again by itself: /loop 15m run the tests |
| `/race` | Give the same request to 2–4 models and keep the best |
| `/schedules` | What runs by itself in this session |

## Work on the code

| Command | What it does |
|---|---|
| `/review` | Review changes, a branch or a commit for bugs |
| `/test` | Run the tests and fix what fails |
| `/commit` | Commit the current changes with a good message |
| `/init` | Write a PRIMNOX.md with how this project works |
| `/explain` | Explain how this project is laid out |
| `/security-review` | Look for security problems in what changed |
| `/simplify` | Clean up what changed, without changing what it does |
| `/run` | Start the app and check that a change works |
| `/handoff` | Write a summary another session can carry on from |

## Look at something

| Command | What it does |
|---|---|
| `/doctor` | Check that everything Code needs is working |
| `/insights` | How you used Code lately, and what would help |
| `/focus` | Show only requests and answers, or everything again |
| `/btw` | Ask on the side; nothing is added to the session |
| `/recap` | Where this session is, in a sentence or two |
| `/context` | What fills the model’s window |
| `/files` | Find a file to preview or mention |
| `/changes` or `/diff` | Show what changed |
| `/terminal` | Open the terminal |
| `/tasks` | Show the task list |
| `/browser` | Open the browser beside the session |
| `/status` | Folder, branch, context and instructions in use |
| `/usage` | Tokens and requests in this session |

## This session

| Command | What it does |
|---|---|
| `/add-dir` | Let this session work in another folder too: /add-dir ../library |
| `/rewind` | Put files or the conversation back to before a request |
| `/rename` | Name this session: /rename login fix |
| `/copy` | Copy the last reply |
| `/export` | Save this session as Markdown |
| `/compact` | Summarise, then continue in a fresh session |
| `/fork` | Copy this conversation into a new session |
| `/new` or `/clear` | New session in this folder |
| `/worktree` | Merge or remove this session’s worktree |

## The project's own

Files in `.primnox/commands`, `.claude/commands` and the skills folders show in the same list. See [Commands and skills](code-customise.html).

## Add to the instructions

A line that starts with `# ` is added to the project’s instructions file, and not sent: `# use pnpm, not npm`.

## In a chat

| Command | What it does |
|---|---|
| `/explain` | Explain this in detail |
| `/summarize` | Make a concise summary |
| `/improve` | Rewrite and improve |
| `/find` | Search my files and chats |
| `/research` | A thorough report with sources |
| `/remember` | Save to memory |

Make your own in **Settings › General › Your commands**: a name, and the words it puts in the box. Up to 30.
