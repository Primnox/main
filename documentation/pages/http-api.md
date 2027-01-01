---
title: HTTP API
lead: Every route the local engine answers.
---
<!-- Written by documentation/reference.py from the code. Change the code, not this page. -->

The backend answers on `http://127.0.0.1:4109` and nowhere else. These are its 341 routes, read from the source.

:::warning
This is how the app talks to its own engine, not a public API: routes change between versions without notice. The installed app's engine answers only a request that carries the key the app made when it started, in `X-Primnox-Key`; `/health` is open to all. One you started with `python run.py` has no key, and then a request that changes something must come from an origin Primnox knows, or with none at all.
:::

Errors come back as `{"detail": "a sentence for a person"}`. Replies stream over the socket at `/ws`: see [How a reply is made](architecture.html).

## account

| Route | What it does |
|---|---|
| `GET` `/account` | Get account. |
| `POST` `/account/beta` | The beta switches. |
| `POST` `/account/former-backup/dismiss` | Former backup dismiss. |
| `POST` `/account/former-backup/open` | Open one of two GitHub pages in the user's own browser, where they are signed in to GitHub. |
| `GET` `/account/oauth/callback` | Where the browser lands after GitHub, via Supabase. |
| `POST` `/account/signin/cancel` | Signin cancel. |
| `POST` `/account/signin/forgot` | Mail a link to choose a new password. |
| `POST` `/account/signin/github` | Signin github. |
| `POST` `/account/signin/password` | Signin password. |
| `POST` `/account/signout` | Signout. |
| `POST` `/account/signup/password` | Signup password. |

## artifacts

| Route | What it does |
|---|---|
| `GET` `/artifacts` | List all. |
| `DELETE` `/artifacts/{artifact_id}` | Delete. |
| `GET` `/artifacts/{artifact_id}` | Get artifact. |
| `PATCH` `/artifacts/{artifact_id}` | A new name, a pin, or both. |
| `PUT` `/artifacts/{artifact_id}/content` | The person typed the change themselves (an editable document). |
| `GET` `/artifacts/{artifact_id}/data` | Get data. |
| `PUT` `/artifacts/{artifact_id}/data` | Put data. |
| `POST` `/artifacts/{artifact_id}/duplicate` | Duplicate. |
| `GET` `/artifacts/{artifact_id}/export` | The current version of a document artifact as a .docx or .pptx file. |
| `POST` `/artifacts/{artifact_id}/restore` | Restore. |
| `GET` `/artifacts/{artifact_id}/versions/{version}` | Get version. |

## assets

| Route | What it does |
|---|---|
| `GET` `/assets` | List assets. |
| `POST` `/assets` | Hash and register, then return. |
| `POST` `/assets/reprocess` | One-time catch-up for assets uploaded before Office document extraction existed — see assets/service.py::reprocess_unsupported()'s own docstring. |
| `DELETE` `/assets/{asset_id}` | Remove an upload that was attached to a composer and then removed before the message was ever sent — see assets.delete()'s docstring for why "not referenced by any turn" is the exact, sufficient… |
| `GET` `/assets/{asset_id}` | Get asset. |
| `GET` `/assets/{asset_id}/download` | Serve the bytes, so a generated file is one click away. |
| `POST` `/assets/{asset_id}/edited` | Keep a Word, Excel, PowerPoint or CSV file changed in the viewer, as a new version. |
| `GET` `/assets/{asset_id}/preview` | A read-only description of an asset, shaped for display. |
| `POST` `/assets/{asset_id}/revert` | Restore an earlier version by appending it as a new one. |
| `GET` `/assets/{asset_id}/slide-image/{ref}` | One picture out of a deck, by the index its preview handed out. |
| `GET` `/assets/{asset_id}/versions` | Version history for a generated asset. |

## benchmark

| Route | What it does |
|---|---|
| `GET` `/benchmark` | Benchmark status. |
| `POST` `/benchmark/guard` | Benchmark guard. |
| `POST` `/benchmark/release` | Benchmark release. |
| `POST` `/benchmark/runs` | Start a run. |
| `GET` `/benchmark/runs/{run_id}` | Benchmark run. |
| `GET` `/benchmark/runs/{run_id}/report` | Benchmark report. |
| `POST` `/benchmark/stop` | Stop benchmark. |

## calendar

| Route | What it does |
|---|---|
| `GET` `/calendar/events` | Calendar events. |
| `POST` `/calendar/events` | Create event. |
| `DELETE` `/calendar/events/{event_id}` | `all`: every one of an event that repeats, where the id names one day of it. |
| `PATCH` `/calendar/events/{event_id}` | Update event. |
| `POST` `/calendar/links` | Another calendar, by its link ({"url"}) or from a file ({"text"}). |
| `DELETE` `/calendar/links/{link_id}` | Remove calendar. |
| `POST` `/calendar/ready/{event_id}` | The person knows how a scheduled task went: {"turn": which run, "state": what they were told}. |
| `GET` `/calendar/reminders` | The reminders to show now, when the next one is (agenda/rules.py), and what Primnox did by itself and hasn't said yet (agenda/doing.py). |
| `POST` `/calendar/reminders/{event_id}` | The person has seen one: {"for": its start}, and "snooze": minutes to be told again. |

## chat-offers

| Route | What it does |
|---|---|
| `POST` `/chat-offers/{conversation_id}/accept` | The person opened a lesson a chat offered: offers keep coming. |
| `POST` `/chat-offers/{conversation_id}/decline` | "Not now" on a chat's lesson offer. |

## code

| Route | What it does |
|---|---|
| `POST` `/code/batches/{batch_id}/discard` | {conversation_id}: throw one part away. |
| `POST` `/code/batches/{batch_id}/merge` | {conversation_id}: keep one finished part. |
| `GET` `/code/engines` | The agents that can work in a Code session besides Primnox itself, and whether each is installed and signed in. |
| `POST` `/code/engines/{engine}/install` | A terminal window running its maker's installer. |
| `GET` `/code/engines/{engine}/options` | The models and thinking levels it offers, before there is a session. |
| `POST` `/code/engines/{engine}/sign-in` | The agent opens its maker's own sign-in page. |
| `GET` `/code/folder-branches` | A folder's branches before a session exists (the start screen's Branch menu). |
| `GET` `/code/import` | What other coding apps on this PC have that Primnox can use. |
| `POST` `/code/import` | {ids}: copy these. |
| `GET` `/code/insights` | How Code was used lately, counted on this machine. |
| `POST` `/code/new-project` | Start from scratch: a new empty folder to work in. |
| `POST` `/code/pick-folder` | Blocks until the person chooses or cancels; null when they cancel. |
| `GET` `/code/plugins` | Code plugins. |
| `POST` `/code/plugins` | {source: a git URL (…#branch) or a folder, subdir?}. |
| `DELETE` `/code/plugins/{name}` | Remove code plugin. |
| `PATCH` `/code/plugins/{name}` | Update code plugin. |
| `GET` `/code/race` | List races. |
| `POST` `/code/race` | {folder, prompt, models: [2-4 model profiles], mode?}: each model gets a worktree session of its own and the same request. |
| `DELETE` `/code/race/{race_id}` | Discard race. |
| `GET` `/code/race/{race_id}` | Each attempt: its state and how much it changed. |
| `POST` `/code/race/{race_id}/pick` | Pick race. |
| `DELETE` `/code/schedules/{task_id}` | Delete schedule. |
| `PATCH` `/code/schedules/{task_id}` | Update schedule. |
| `GET` `/code/sessions` | List code sessions. |
| `POST` `/code/sessions` | Create code session. |
| `GET` `/code/sessions/archived` | List archived code sessions. |
| `GET` `/code/sessions/search` | Sessions whose requests or replies mention every word of q. |
| `PATCH` `/code/sessions/{conversation_id}` | The session's own settings: its mode (ask / edits / plan) and effort (auto / low / medium / high). |
| `GET` `/code/sessions/{conversation_id}/agents` | The named agents this project's sessions can hand a task to. |
| `GET` `/code/sessions/{conversation_id}/allow` | Commands approved by hand again and again here, and the ones already always allowed. |
| `PUT` `/code/sessions/{conversation_id}/allow` | {rules}: the whole list the person always allows in this project. |
| `POST` `/code/sessions/{conversation_id}/aside` | /btw and /recap: an answer about the session that is not kept in it (aside.py). |
| `GET` `/code/sessions/{conversation_id}/background` | Commands Code left running in this session (background.py), newest first. |
| `DELETE` `/code/sessions/{conversation_id}/background/{job_id}` | Stop one; with forget, also take it off the list. |
| `GET` `/code/sessions/{conversation_id}/batches` | The batches this session started, with how each part is doing. |
| `GET` `/code/sessions/{conversation_id}/browser` | Whether there is one to have on this computer, and what is open in it. |
| `POST` `/code/sessions/{conversation_id}/browser` | The bar above the page: an address, back, forward, reload, an answer to what the page asks, or close. |
| `POST` `/code/sessions/{conversation_id}/browser/hands` | The person's own clicks and keys on the page, in order. |
| `GET` `/code/sessions/{conversation_id}/browser/live` | What it shows in a pane of this size: answered as soon as something is different from `after`, with the picture when it isn't the one the pane has. |
| `GET` `/code/sessions/{conversation_id}/check` | The command that checks this project after changes, and ones it already has. |
| `PUT` `/code/sessions/{conversation_id}/check` | Set it (for the folder, so every session there uses it); empty turns it off. |
| `GET` `/code/sessions/{conversation_id}/checkpoints` | Which requests changed files that can be rewound. |
| `GET` `/code/sessions/{conversation_id}/commands` | The project's own slash commands (.claude/commands, skills; see coding/commands.py). |
| `GET` `/code/sessions/{conversation_id}/context` | What fills the model's window in the next request, part by part. |
| `DELETE` `/code/sessions/{conversation_id}/dirs` | Remove session dir. |
| `GET` `/code/sessions/{conversation_id}/dirs` | The other folders this session may read and change. |
| `POST` `/code/sessions/{conversation_id}/dirs` | {folder}: let this session work there too. |
| `GET` `/code/sessions/{conversation_id}/doctor` | What is wrong with this session's setup, and what to do about it. |
| `GET` `/code/sessions/{conversation_id}/engine` | Who works in this session, with the models and thinking levels it offers. |
| `PATCH` `/code/sessions/{conversation_id}/engine` | Choose its model or thinking level: {"option": "model", "value": "…"}. |
| `GET` `/code/sessions/{conversation_id}/events` | The session's stored events, for drawing it again on reopen. |
| `GET` `/code/sessions/{conversation_id}/file` | One file's text, for the preview (read-only). |
| `GET` `/code/sessions/{conversation_id}/files` | Files in the folder matching `q`, for quick open and @-mentions. |
| `POST` `/code/sessions/{conversation_id}/fork` | A new session carrying this one's conversation, up to a request or all of it. |
| `GET` `/code/sessions/{conversation_id}/git` | Branch and uncommitted files of the session's folder (read-only). |
| `GET` `/code/sessions/{conversation_id}/git/branches` | Session branches. |
| `POST` `/code/sessions/{conversation_id}/git/checkout` | Session checkout. |
| `POST` `/code/sessions/{conversation_id}/git/commit` | Session commit. |
| `GET` `/code/sessions/{conversation_id}/git/commits` | Session commits. |
| `GET` `/code/sessions/{conversation_id}/git/diff` | One file's uncommitted change, as a unified diff. |
| `POST` `/code/sessions/{conversation_id}/git/draft-message` | A commit message for the uncommitted change (coding/commit_message.py). |
| `POST` `/code/sessions/{conversation_id}/git/draft-pr` | A pull request title and description for the branch (coding/pr_message.py). |
| `POST` `/code/sessions/{conversation_id}/git/init` | Session git init. |
| `POST` `/code/sessions/{conversation_id}/git/pr` | Session pr. |
| `POST` `/code/sessions/{conversation_id}/git/push` | Session push. |
| `POST` `/code/sessions/{conversation_id}/git/revert-hunk` | Reject one hunk of a file's uncommitted change (tracker 9.4). |
| `DELETE` `/code/sessions/{conversation_id}/goal` | Clear session goal. |
| `GET` `/code/sessions/{conversation_id}/goal` | What the session keeps working towards (goals.py), or null. |
| `PUT` `/code/sessions/{conversation_id}/goal` | {condition} sets one; {resume: true} goes on with one that paused. |
| `GET` `/code/sessions/{conversation_id}/hooks` | The permission rules and hooks in force for this project, and any from its own files that wait for the person's approval. |
| `DELETE` `/code/sessions/{conversation_id}/hooks/trust` | Revoke session hooks. |
| `POST` `/code/sessions/{conversation_id}/hooks/trust` | Approve what the project's settings files currently add. |
| `GET` `/code/sessions/{conversation_id}/instructions` | Which instructions file the folder gives Primnox, if any. |
| `GET` `/code/sessions/{conversation_id}/mcp` | The session's MCP servers: each one's state and tools, and the project's own servers that wait for the person's approval. |
| `DELETE` `/code/sessions/{conversation_id}/mcp/trust` | Revoke session mcp. |
| `POST` `/code/sessions/{conversation_id}/mcp/trust` | Approve the servers the project's .mcp.json names, as it is now. |
| `POST` `/code/sessions/{conversation_id}/mcp/{name}/restart` | Restart session mcp. |
| `GET` `/code/sessions/{conversation_id}/memory` | The instructions file "#" writes to (scope=project), or the person's own file for every project (scope=user), whole, for the memory editor. |
| `PUT` `/code/sessions/{conversation_id}/memory` | Set session memory. |
| `POST` `/code/sessions/{conversation_id}/open` | Open the session's folder in File Explorer or VS Code on this PC. |
| `POST` `/code/sessions/{conversation_id}/open-file` | Open a file of the folder in VS Code at a line. |
| `POST` `/code/sessions/{conversation_id}/page` | An address on this PC for a web page in the folder, to look at beside the session. |
| `WS` `/code/sessions/{conversation_id}/pty` | The session's terminal (coding/pty.py), as a websocket. |
| `POST` `/code/sessions/{conversation_id}/remember` | "# use pnpm, not npm": one line added to the project's instructions file. |
| `GET` `/code/sessions/{conversation_id}/rewind` | What rewinding to `turn_id` would restore, and which files changed since. |
| `POST` `/code/sessions/{conversation_id}/rewind` | Put the files Primnox changed at and after a request back as they were. |
| `DELETE` `/code/sessions/{conversation_id}/rules` | Delete session rule. |
| `GET` `/code/sessions/{conversation_id}/rules` | Commands this session runs without asking. |
| `GET` `/code/sessions/{conversation_id}/schedules` | Session schedules. |
| `POST` `/code/sessions/{conversation_id}/schedules` | {prompt, every: "10m"} or {prompt, watch: "src/**"}, with optional until (words that end it) and times. |
| `POST` `/code/sessions/{conversation_id}/shell` | Session shell. |
| `GET` `/code/sessions/{conversation_id}/status-line` | The person's own status line for this session (coding/status_line.py). |
| `GET` `/code/sessions/{conversation_id}/style` | How Primnox answers here, and the styles there are. |
| `PUT` `/code/sessions/{conversation_id}/style` | Set session style. |
| `POST` `/code/sessions/{conversation_id}/terminal` | Run a command the person typed in the session's folder. |
| `GET` `/code/sessions/{conversation_id}/terminals` | The session's terminal tabs that exist now (running or exited). |
| `DELETE` `/code/sessions/{conversation_id}/terminals/{tab}` | Stop one terminal tab and whatever runs in it. |
| `GET` `/code/sessions/{conversation_id}/usage` | What the session has cost so far: tokens, model and tool calls, models. |
| `DELETE` `/code/sessions/{conversation_id}/worktree` | Remove the worktree (and its branch, when asked). |
| `GET` `/code/sessions/{conversation_id}/worktree` | For a session in a worktree: its branch, the main folder, how far apart. |
| `POST` `/code/sessions/{conversation_id}/worktree/merge` | Merge session worktree. |
| `GET` `/code/terminal` | Whether this machine can run the real terminal (pywinpty), and open Claude Code in it. |

## computer

| Route | What it does |
|---|---|
| `POST` `/computer/release` | Let go of every window, for every conversation — the desktop shell calls this just before it stops the backend (quitting, or installing an update). |
| `POST` `/computer/shell` | The desktop shell says which window is Primnox, so an action that had to take the foreground can hand it back to Primnox and a borrowed-mouse gesture can step around its panel (computer/presence.py). |

## conversations

| Route | What it does |
|---|---|
| `GET` `/conversations` | List conversations. |
| `POST` `/conversations` | Create conversation. |
| `GET` `/conversations/waiting` | Chats with a reply parked on the person: a permission to answer or a question to reply to. |
| `DELETE` `/conversations/{conversation_id}` | Permanent, and only when asked for permanently. |
| `PATCH` `/conversations/{conversation_id}` | Rename, pin, file or archive. |
| `GET` `/conversations/{conversation_id}/artifacts` | List for conversation. |
| `POST` `/conversations/{conversation_id}/artifacts` | The person saved something a reply drew (a diagram, a chart) as an artifact of this chat, to keep, edit and download like any other. |
| `DELETE` `/conversations/{conversation_id}/computer` | The "Take back control" button on a window's timeline: every window this conversation controls is let go at once — the screen stops glowing, the cursor goes — and the model is told the user took… |
| `GET` `/conversations/{conversation_id}/contradictions` | The standing form of the Context Priority check — see cognition/session.py::SessionContext.contradictions()'s own docstring for why this exists as a callable endpoint and not only as a side effect… |
| `GET` `/conversations/{conversation_id}/established` | What this conversation has settled so far, in words. |
| `GET` `/conversations/{conversation_id}/feedback` | Get feedback. |
| `GET` `/conversations/{conversation_id}/history` | History. |
| `GET` `/conversations/{conversation_id}/margin-notes` | What the person wrote beside the replies of a chat, in reading order. |
| `GET` `/conversations/{conversation_id}/remembered` | What was saved to memory from a chat and is still there, with the reply it came from. |
| `POST` `/conversations/{conversation_id}/name` | "Auto rename": the chat's model gives it a name, whoever gave the one it has, and keeps it up from then on. |
| `POST` `/conversations/{conversation_id}/tile` | The chat's desk tile, designed by the model now if it has none yet (chat/tiles.py): the desk asks for one for a chat from before tiles were designed. |
| `POST` `/conversations/{conversation_id}/turns` | Create turn. |
| `POST` `/conversations/{conversation_id}/writing` | Somebody has begun a message in this chat. |

## courses

| Route | What it does |
|---|---|
| `GET` `/courses` | List courses. |
| `POST` `/courses` | Create course. |
| `DELETE` `/courses/{course_id}` | Delete course. |
| `POST` `/courses/{course_id}` | Update course. |
| `GET` `/courses/{course_id}/sources` | List course sources. |
| `POST` `/courses/{course_id}/sources` | Plain def: reading the document starts on a thread, and this returns with it still `reading`. |
| `DELETE` `/courses/{course_id}/sources/{asset_id}` | The document leaves the course; it stays in the Library. |

## drafts

| Route | What it does |
|---|---|
| `GET` `/drafts` | Unsent composer text by conversation, kept across restarts (chat/drafts.py). |
| `PUT` `/drafts/{conversation_id}` | Store or clear one draft. |

## drift

| Route | What it does |
|---|---|
| `GET` `/drift/summary` | How the anti-drift checks have come out over the last `days`: for each check, how many passed, failed, and were not judged (the local model did not answer). |

## folders

| Route | What it does |
|---|---|
| `GET` `/folders` | List folders. |
| `POST` `/folders` | Create folder. |
| `DELETE` `/folders/{folder_id}` | The folder goes; its conversations return to the top level. |
| `PATCH` `/folders/{folder_id}` | Rename folder. |

## guides

| Route | What it does |
|---|---|
| `GET` `/guides` | Titles and summaries, without the bodies — the index is a menu. |
| `GET` `/guides/{slug}` | Read guide. |

## health

| Route | What it does |
|---|---|
| `GET` `/health` | Health. |

## integrations

| Route | What it does |
|---|---|
| `GET` `/integrations` | List integrations. |
| `POST` `/integrations/google/authorize` | Google authorize. |
| `GET` `/integrations/google/callback` | Google callback. |
| `DELETE` `/integrations/{integration_id}` | Disconnect integration. |
| `POST` `/integrations/{integration_id}/connect` | Connect integration. |
| `POST` `/integrations/{integration_id}/test` | Test integration. |

## knowledge

| Route | What it does |
|---|---|
| `POST` `/knowledge/flowchart` | Render a mermaid flowchart through Graphify's viewer. |
| `GET` `/knowledge/graph` | Knowledge graph. |
| `POST` `/knowledge/index` | Queue an index build over a directory. |
| `GET` `/knowledge/scopes` | What can be viewed, with the user's own knowledge FIRST. |
| `GET` `/knowledge/view` | Graphify's own viewer, rendered from our tables. |

## lessons

| Route | What it does |
|---|---|
| `GET` `/lessons` | List lessons. |
| `POST` `/lessons` | Create lesson. |
| `DELETE` `/lessons/{lesson_id}` | Delete lesson. |
| `GET` `/lessons/{lesson_id}` | Get lesson. |
| `POST` `/lessons/{lesson_id}/ask` | Plain def on purpose: the model call takes seconds and runs on the thread pool, so the socket streaming a chat reply never waits on it. |
| `DELETE` `/lessons/{lesson_id}/branches/{branch_id}` | Delete branch. |
| `POST` `/lessons/{lesson_id}/course` | Set lesson course. |
| `POST` `/lessons/{lesson_id}/insert` | Try value. |
| `POST` `/lessons/{lesson_id}/objects` | Save objects. |
| `DELETE` `/lessons/{lesson_id}/objects/{object_id}` | Delete object. |
| `POST` `/lessons/{lesson_id}/predict` | Predict. |
| `POST` `/lessons/{lesson_id}/settings` | Set settings. |
| `GET` `/lessons/{lesson_id}/state` | Get state. |
| `POST` `/lessons/{lesson_id}/state/edit` | Edit state. |
| `POST` `/lessons/{lesson_id}/state/remove` | Remove state. |
| `POST` `/lessons/{lesson_id}/state/restore` | Restore state. |
| `POST` `/lessons/{lesson_id}/step` | Set step. |

## margin-notes

| Route | What it does |
|---|---|
| `DELETE` `/margin-notes/{note_id}` | Delete a margin note. |
| `PATCH` `/margin-notes/{note_id}` | Change what a margin note says: {"text"}. |

## memories

| Route | What it does |
|---|---|
| `DELETE` `/memories` | Delete all memories. |
| `GET` `/memories` | List memories. |
| `POST` `/memories` | Create memory. |
| `DELETE` `/memories/forgotten` | Erase all that was forgotten, now. |
| `GET` `/memories/forgotten` | What was forgotten in the last month and can still be put back, with the day it is erased. |
| `DELETE` `/memories/forgotten/{memory_id}` | Erase one of them now. |
| `GET` `/memories/lately` | What is going on in the person's life lately, as noted from their chats, newest first. |
| `DELETE` `/memories/lately/{line_id}` | Forget lately. |
| `GET` `/memories/likes` | How the person likes to be answered: each choice, what was learned and why. |
| `DELETE` `/memories/likes/{trait}` | Forget what was learned about one of them, and start learning it again. |
| `PUT` `/memories/likes/{trait}` | Choose it by hand: a "side" from the list, or null for no wish either way. |
| `GET` `/memories/organised` | What the memory organiser changed lately, in words, newest first, each with whether it can still be undone. |
| `POST` `/memories/organised/{action_id}/undo` | Undo organised. |
| `GET` `/memories/quiet` | What the person asked never to be reminded of ("never mention my dad again"), one line each. |
| `DELETE` `/memories/quiet/{wish_id}` | It may be spoken of again, as after "you can talk about my dad again". |
| `GET` `/memories/recheck` | Which standing memories today's conflict rules would retire. |
| `POST` `/memories/recheck` | Apply memory recheck. |
| `DELETE` `/memories/{memory_id}` | Delete memory. |
| `PATCH` `/memories/{memory_id}` | Edit memory. |

## models

| Route | What it does |
|---|---|
| `GET` `/models` | List model profiles. |
| `POST` `/models` | Save model profile. |
| `GET` `/models/capabilities` | What each configured provider can actually do, side by side. |
| `GET` `/models/clis` | Codex, the subscription Primnox can use: installed, signed in, or neither. |
| `POST` `/models/clis/{cli_id}/disconnect` | Disconnect subscription cli. |
| `POST` `/models/clis/{cli_id}/install` | Install subscription cli. |
| `POST` `/models/clis/{cli_id}/sign-in` | Sign in subscription cli. |
| `POST` `/models/clis/{cli_id}/use` | Bridge up, one test message, then the profile becomes the active model. |
| `POST` `/models/discover-all` | Refresh every saved profile's model list in one pass. |
| `GET` `/models/export` | Profiles as portable JSON, deliberately WITHOUT keys — an export is a file that gets mailed, committed by accident, or attached to a bug report. |
| `GET` `/models/health` | What routing currently believes about every endpoint it has called. |
| `POST` `/models/health/reset` | Forget what routing believes — for someone who has just fixed the thing a breaker is waiting out and does not want to wait for the cooldown. |
| `POST` `/models/import` | Import model profiles. |
| `GET` `/models/telemetry` | The header of Mission Control. |
| `POST` `/models/test` | Try an endpoint and key BEFORE committing them to a profile. |
| `POST` `/models/test-all` | Test all model profiles. |
| `DELETE` `/models/{name}` | Delete model profile. |
| `POST` `/models/{name}/activate` | Activate model profile. |
| `POST` `/models/{name}/discover` | Ask the provider what it offers. |
| `POST` `/models/{name}/favourite` | Favourite model profile. |
| `POST` `/models/{name}/model` | Choose model. |
| `POST` `/models/{name}/note` | A line of the user's own — which account it bills to, why it was added. |
| `POST` `/models/{name}/test` | Probe a saved profile with its stored key. |

## parts

| Route | What it does |
|---|---|
| `GET` `/parts` | The optional downloads (models/parts.py): the Privacy Mirror's model and the ones that search memory. |
| `POST` `/parts/{part}` | Get one, or go without it. |

## permissions

| Route | What it does |
|---|---|
| `POST` `/permissions/{request_id}` | The answer to a `permission.request`. |

## remote

| Route | What it does |
|---|---|
| `GET` `/remote` | Remote control on this PC: whether it is on, its name, whether the relay is reached, and how many browsers are using it. |
| `POST` `/remote/disable` | Turn remote control off; every browser using this PC is cut off. |
| `POST` `/remote/disconnect` | Close every browser's link now. |
| `POST` `/remote/enable` | Turn remote control on and connect to the relay. |
| `POST` `/remote/name` | Rename this PC as browsers see it (an empty name goes back to the computer's own). |

## sandbox

| Route | What it does |
|---|---|
| `GET` `/sandbox/libraries` | Which of the document, chart, data and video libraries the sandbox's Python has, and the install started from Settings (sandbox/pylibs.py). |
| `POST` `/sandbox/libraries/install` | Download the libraries into Primnox's own folder, never the user's Python. |

## search

| Route | What it does |
|---|---|
| `GET` `/search` | Chats, documents, files, the calendar and the to-do list by what they SAY, not only by their titles. |
| `GET` `/search/messages` | Every message that matches, counted, a page at a time, with the filters Search has (from:, in:, has:, before:…). |

## settings

| Route | What it does |
|---|---|
| `GET` `/settings` | Read settings. |
| `PATCH` `/settings` | Write settings. |

## skills

| Route | What it does |
|---|---|
| `GET` `/skills` | Primnox's own skills and the ones the user added (skills/finder.py). |
| `POST` `/skills/design` | The model writes a skill for what the user asked. |
| `POST` `/skills/install` | Install skill. |
| `POST` `/skills/mine` | Keep a skill the user made, or their changes to it (`name`). |
| `POST` `/skills/preview` | What adding would save: the user reads this before Add. |
| `GET` `/skills/search` | Skills in the known collections, or those in the repository `q` is a link to. |
| `DELETE` `/skills/{name}` | Remove skill. |
| `GET` `/skills/{name}` | Read one skill. |
| `POST` `/skills/{name}/switch` | Switch skill. |

## sync

| Route | What it does |
|---|---|
| `GET` `/sync` | The same chats and memory on this PC and on Primnox Web: whether it is on, how far it is, and how much is there. |
| `POST` `/sync/gone` | Many chats were deleted on the web at once: delete them here too, or keep them and put them back there. |
| `POST` `/sync/now` | Look now. |
| `POST` `/sync/off` | Keep them on this PC only, from now on. |
| `POST` `/sync/on` | Keep chats and memory the same on this PC and on Primnox Web, from now on. |
| `POST` `/sync/unlock` | Open the account's store with the passphrase that was set on Primnox Web, or with its 24 recovery words. |

## todos

| Route | What it does |
|---|---|
| `GET` `/todos` | List todos. |
| `POST` `/todos` | {"text"}: one thing, or several on lines of their own, as a pasted list is. |
| `DELETE` `/todos/{todo_id}` | Delete todo. |
| `PATCH` `/todos/{todo_id}` | Change todo. |

## tools

| Route | What it does |
|---|---|
| `GET` `/tools` | List tools. |

## tunables

| Route | What it does |
|---|---|
| `GET` `/tunables` | Read tunables. |
| `PATCH` `/tunables` | Write tunables. |
| `POST` `/tunables/reset` | Reset tunables. |

## turns

| Route | What it does |
|---|---|
| `DELETE` `/turns/{turn_id}` | Cancel turn. |
| `POST` `/turns/{turn_id}/branch` | An edit of an older message: a new chat up to that point, asking the new words. |
| `GET` `/turns/{turn_id}/executions` | Turn executions. |
| `PUT` `/turns/{turn_id}/feedback` | Thumbs up (1), down (-1) or cleared (null) on a finished reply, with an optional reason for a thumbs down (chat/feedback.py). |
| `POST` `/turns/{turn_id}/fork` | "Continue in a new chat": everything up to and including this reply, in a chat of its own. |
| `POST` `/turns/{turn_id}/margin-notes` | A note beside some words of a saved reply: {"at", "size", "of", "text"}. |
| `POST` `/turns/{turn_id}/notes` | A correction typed while a turn is working, delivered into that turn with its next tool result (kernel/steering.py). |
| `POST` `/turns/{turn_id}/retry` | CRS §5.2.3 — retry makes a new turn, it never reopens the failed one. |
| `POST` `/turns/{turn_id}/retry-focused` | The same question again, held to what was asked (cognition/drift.py). |
| `GET` `/turns/{turn_id}/trace` | The Replay Recorder's dump — what actually happened, in order. |
| `POST` `/turns/{turn_id}/trace` | Watch turn. |

## usage

| Route | What it does |
|---|---|
| `GET` `/usage` | Tokens, replies and known cost, by model and by chat (chat/usage.py). |

## vault

| Route | What it does |
|---|---|
| `GET` `/vault` | Vault status. |
| `POST` `/vault/disable` | Vault disable. |
| `POST` `/vault/phrase` | A phrase to show, with nothing switched on yet. |
| `POST` `/vault/setup` | Vault setup. |

## web

| Route | What it does |
|---|---|
| `PUT` `/web/admin/controls` | Show everybody a sentence, and let sync or AI credits rest. |
| `POST` `/web/admin/docs` | Admin docs. |
| `POST` `/web/admin/invite` | Admin invite. |
| `GET` `/web/admin/log` | Admin log. |
| `GET` `/web/admin/me` | Admin me. |
| `GET` `/web/admin/overview` | Admin overview. |
| `GET` `/web/admin/trends` | How it goes day by day over `days` (7, 30 or 90), and over as many days before. |
| `GET` `/web/admin/people` | Admin people. |
| `GET` `/web/admin/people/{email}` | Admin person. |
| `PUT` `/web/admin/people/{email}` | Admin set role. |
| `GET` `/web/admin/people/{email}/chats` | Admin chats. |
| `PUT` `/web/admin/people/{email}/credit` | Admin set credit. |
| `POST` `/web/admin/people/{email}/fresh-key` | Admin fresh key. |
| `GET` `/web/admin/requests` | Admin requests. |
| `POST` `/web/admin/requests/{request_id}` | Admin answer. |
| `GET` `/web/admin/server` | How Primnox's server is: each time it started, its memory, and what went wrong in it. |
| `PUT` `/web/admin/shares/{share_id}` | A shared chat somebody reported: taken down, or left. |
| `GET` `/web/beta-credit` | Whether this account has AI credits, when a break ends, and what became of a request for them. |
| `POST` `/web/beta-credit/request` | Ask for credit. |
| `POST` `/web/beta-credit/use` | A key of this PC's own, kept in its keychain like any other, and never handed to a screen. |
| `GET` `/web/beta/notice` | Whether to say what is noted about replies on AI credits (reply_stats.py, BetaNotice.tsx). |
| `POST` `/web/beta/notice` | Beta notice seen. |
| `GET` `/web/controls` | What the people who run Primnox say to everybody: a sentence to show, and which parts rest for now. |
| `GET` `/web/devices` | Devices. |
| `POST` `/web/devices/sign-out-others` | Devices sign out others. |
| `DELETE` `/web/devices/{session_id}` | Device sign out. |
| `GET` `/web/shares` | The links that work now, each with its key if this PC made it. |
| `POST` `/web/shares` | Keep a sealed copy of a chat for whoever has the link. |
| `DELETE` `/web/shares/of/{conversation_id}` | Stop every link of one chat. |
| `DELETE` `/web/shares/{share_id}` | Stop a link. |
| `PUT` `/web/shares/{share_id}` | Put a newer copy of the chat behind the same link. |

## workspaces

| Route | What it does |
|---|---|
| `GET` `/workspaces` | The newest documents. |
| `POST` `/workspaces` | Create note. |
| `GET` `/workspaces/{workspace_id}` | Get workspace. |
| `GET` `/workspaces/{workspace_id}/diff` | Diff workspace. |
| `POST` `/workspaces/{workspace_id}/files` | Save workspace files. |
| `POST` `/workspaces/{workspace_id}/revert` | Revert workspace. |

## ws

| Route | What it does |
|---|---|
| `WS` `/ws` | Ws endpoint. |
