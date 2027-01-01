---
title: Environment variables
lead: What you can set outside the app.
---
<!-- Written by documentation/reference.py from the code. Change the code, not this page. -->

Set these before Primnox starts. Every [tuning](tuning.html) number can be set this way as well.

## Where things are

| Variable | What it does |
|---|---|
| `PRIMNOX2_HOME` | The data folder. Default: `Documents/Primnox2` in your user folder. |
| `PRIMNOX2_MODELS` | Where the models that search memory and hear videos are kept. Default: `Primnox2\models` in your local app data. |
| `PRIMNOX2_PORT` | The port of the installed app's engine. The app itself expects 4109. |
| `PRIMNOX_URL` | Where the [terminal client](cli.html) looks for the engine. |
| `PRIMNOX_SAVE_DIR` | Where the terminal client saves files Primnox makes. |
| `PRIMNOX_PLAIN` | `1` for the terminal client line by line instead of on the whole screen. |

## The model

| Variable | What it does |
|---|---|
| `PRIMNOX_PROVIDER` | `echo` answers with a built-in stand-in: no network, no key. |
| `PRIMNOX_BASE_URL` | The address of the model service. Together with `PRIMNOX_MODEL` it wins over Settings. |
| `PRIMNOX_MODEL` | The model's name. |
| `PRIMNOX_API_KEY` | The key for that service. |
| `PRIMNOX_API_TYPE` | `openai` (the default) or `anthropic`. |
| `PRIMNOX_REPLY_TIMEOUT_S` | How long to wait for a model to start answering. |
| `PRIMNOX2_CHAT_EFFORT` | How hard the model thinks in chats. |

## Safety

| Variable | What it does |
|---|---|
| `PRIMNOX2_AUTO_APPROVE` | What runs without asking: `all`, `safe` or `off`. Tools that always ask still ask. |
| `PRIMNOX2_ALLOW_UNSANDBOXED` | `1` lets code run where no sandbox is available. Off, it is refused. |
| `PRIMNOX2_PRIVACY_MIRROR` | Whether personal details are swapped out before a request leaves: `on` or `off`, which it is by itself. |

## For finding faults

| Variable | What it does |
|---|---|
| `PRIMNOX2_TRACE` | `1` keeps a trace of every turn on disk, with what was sent to the model. |
| `PRIMNOX_COMPUTER_BACKEND` | Which way desktop control reads windows. |

## Remote control

| Variable | What it does |
|---|---|
| `PRIMNOX2_REMOTE_SERVER` | The Primnox Web server whose relay remote control connects to. For testing a relay of your own. |
| `PRIMNOX2_REMOTE_LOCAL` | Where the relayed requests are sent on this PC. Default: `http://127.0.0.1:4109`. |

## Set by Primnox for hooks and plugins

| Variable | What it does |
|---|---|
| `PRIMNOX_PROJECT_DIR` | The session's folder. `CLAUDE_PROJECT_DIR` holds the same. |
| `PRIMNOX_PLUGIN_ROOT` | The plugin's folder, in its hooks and servers. |
