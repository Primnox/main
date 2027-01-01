---
title: Tools
lead: Everything the model can ask Primnox to do, and which of it asks you first.
---
<!-- Written by documentation/reference.py from the code. Change the code, not this page. -->

Primnox has 95 tools on Windows. The model asks for one, the app checks the request, asks you if it has to, runs it and hands back the result.

Under **Takes**, a `?` marks what can be left out. Under **Asks**: *every time* can't be switched off in Settings; *when set to* follows **Settings › Advanced › Permissions**; *on some sites* asks [where the page isn't on your computer](code-permissions.html), and can't be switched off either; *no* only reads, or changes something inside Primnox that you can undo.

:::note
In a [Code session](code-permissions.html) the session's mode and the project's rules decide for the `code_` tools. Tools an [MCP server](mcp.html) adds are named `mcp__server__tool`.
:::

## Code sessions

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `code_map` | Shows every source file with the classes and functions in it | `path`?, `pattern`? | no |
| `code_list` | Lists a folder, or finds files by pattern | `path`?, `pattern`? | no |
| `code_search` | Searches inside files | `pattern`, `path`?, `glob`?, `ignore_case`? | no |
| `code_read` | Reads a file, with line numbers | `path`, `offset`?, `limit`? | no |
| `code_edit` | Replaces exact text in a file | `path`, `old_text`, `new_text`, `replace_all`? | when set to |
| `code_write` | Makes a file, or replaces a whole one | `path`, `content` | when set to |
| `code_run` | Runs a command in the project folder, or starts one in the background | `command`, `description`?, `background`? | every time |
| `code_output` | Reads what a background command printed since last time | `id`, `wait`? | no |
| `code_stop` | Stops a background command it started | `id` | no |
| `code_add_folder` | Asks you to add a folder outside the project to the session, so it can work there too | `folder`, `reason`? | every time |
| `code_batch` | Splits one large change into parts done at the same time. You see the parts first | `goal`, `parts` | every time |
| `code_check` | Runs the check you set for the project | nothing | no |
| `code_plan` | Shows and updates the task list | `steps` | no |
| `code_agent` | Runs up to three read-only helpers at once | `tasks` | no |
| `code_browser` | Opens a page in the browser beside the session. One on your computer it also looks at, at desktop and phone size | `url` | on some sites |
| `code_page` | Clicks, types and reads on that page while you watch, and watches and hears a video on it. On other people's sites it asks before it clicks or types | `do`, `on`?, `text`?, `enter`? | on some sites |
| `code_schedule` | Runs a prompt again later, or when files change | `prompt`, `every`?, `watch`?, `until`?, `times`? | when set to |

## Running code

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `run_python` | Runs Python in the sandbox | `code` | when set to |
| `run_node` | Runs JavaScript with Node in the sandbox | `code` | when set to |
| `run_shell` | Runs a command in the sandbox | `command` | when set to |
| `save_tool` | Keeps a working script as a tool of its own for later chats | `name`, `description`, `code`, `parameters`, `test_args` | when set to |
| `list_my_tools` | Lists the tools it has saved | nothing | no |
| `delete_my_tool` | Deletes a saved tool | `name` | when set to |

## Artifacts and documents

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `artifact_create` | Makes a page, document, sheet, deck, board, design, diagram or code file in the panel | `title`, `kind`, `content`, `language`? | no |
| `artifact_read` | Reads one back | `id`, `start_line`? | no |
| `artifact_update` | Changes one, as a new version | `id`, `edits`?, `content`?, `summary`? | no |
| `create_workspace` | Makes a project of files, with versions | `kind`, `title`, `files` | no |
| `read_workspace` | Reads a project's files | `workspace_id`, `path`?, `find`?, `start_line`? | no |
| `update_workspace` | Changes a project's files | `workspace_id`, `edits`?, `files`?, `summary`? | no |
| `run_workspace_script` | Runs a script kept in a project, in the sandbox | `workspace_id`?, `file`? | when set to |
| `render_slide_json` | Turns a slide layout into a PowerPoint file | `spec`, `filename`?, `theme`? | no |
| `open_study` | Opens a lesson with steps and questions | `topic` | no |

## Your files

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `list_folder` | Lists a folder in Desktop, Documents, Downloads, Pictures, Music or Videos | `path`, `find`? | no |
| `search_files` | Finds files there by name or by what is in them | `path`?, `text`?, `name`? | no |
| `read_file` | Reads one: text, code, CSV, PDF, Word, Excel and more | `path`, `start_line`? | no |
| `change_files` | Makes, moves, renames or deletes files, as one plan you see in full | `steps` | every time |
| `open_item` | Opens a file, a folder or a web address on your screen | `target` | every time |

## Your apps

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `list_apps` | Finds installed programs | `query`? | no |
| `launch_app` | Starts one, and can ask for its window in the same question | `name`, `control`?, `reason`? | every time |
| `list_windows` | Lists the open windows | `query`? | no |
| `control_window` | Asks to read or control one window; nothing below works until you say yes. The window then comes up right behind Primnox, so you can watch | `window`, `reason`, `mode`? | every time |
| `end_control` | Lets go of a window | `window`?, `all`?, `reason`? | no |
| `read_window` | Reads a window's controls and text. With `screenshot` the model sees a picture of it too, if it can see, and you find it in the chat | `window`?, `only_actionable`?, `full`?, `find`?, `screenshot`? | no |
| `read_page` | Reads the web page in a controlled browser window | `window`?, `full`?, `find`? | no |
| `click_element` | Uses a control it read | `window`?, `ref`, `button`?, `action`? | no |
| `click_at` | Clicks a point | `window`?, `x`, `y`, `button`?, `double`? | no |
| `type_into` | Fills in a field | `window`?, `text`, `ref`?, `append`?, `take_focus`? | no |
| `press_keys` | Presses keys | `window`?, `keys`, `take_focus`? | no |
| `scroll_window` | Scrolls | `window`?, `clicks`? | no |
| `drag_element` | Drags one thing on a page onto another | `window`?, `ref`, `to_ref` | no |
| `drag_at` | Drags with the real mouse | `window`?, `strokes` | every time |
| `draw` | Draws shapes in Paint | `window`?, `shapes` | every time |
| `wait_for` | Waits for something to appear or change | `window`?, `condition`, `what`?, `role`?, `timeout_s`? | no |
| `run_steps` | Does several steps in one go | `window`?, `steps` | no |
| `undo_last` | Takes back its last change, where that is possible | `window`? | no |
| `record_workflow` | Records what it does, to do again later | `window`?, `action`, `name`? | no |
| `replay_workflow` | Does a recorded workflow again | `window`?, `workflow` | no |
| `system_info` | Reads memory, processor, disk and battery | `parts`? | no |

## Memory and this conversation

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `remember` | Saves a lasting fact about you | `text`, `category`?, `asked_by_user`? | no |
| `recall_memory` | Looks up what it remembers | `query`?, `limit`?, `when`?, `as_of`? | no |
| `forget_memory` | Forgets a fact | `query`, `limit`? | no |
| `search_past_chats` | Searches your earlier chats | `query` | no |
| `recall_conversation` | Looks up what this conversation has settled | `query`? | no |
| `session_note` | Keeps track of this chat's goal, open questions and assumptions | `kind`, `text`?, `confidence`?, `scope`?, `state`? | no |
| `ask_user` | Asks you a question, with answers to pick from | `question`, `options` | no |
| `read_result` | Reads an earlier tool result again in full | `result_id`, `find`?, `lines`? | no |

## Library and knowledge

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `search_assets` | Finds documents in your Library | `query`, `limit`? | no |
| `read_asset` | Reads one | `asset_id`, `start_line`?, `find`?, `page`? | no |
| `graph_query` | Asks the knowledge graph over your documents and code | `question`, `depth`?, `relation`?, `scope`?, `token_budget`? | no |

## Calendar

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `todo` | Puts things on your to-do list, and takes off what is done or not needed | `add`?, `done`?, `due`?, `drop`? | no |
| `calendar_events` | Lists events, those of your other calendars too | `from`?, `to`?, `query`? | no |
| `calendar_add` | Adds an event or a reminder, once or repeating | `title`, `start`, `end`?, `all_day`?, `location`?, `notes`?, `remind_minutes`?, `repeat`?, `repeat_until`? | no |
| `schedule_task` | Does something by itself later, once or every day | `prompt`, `start`, `title`?, `repeat`?, `repeat_until`? | every time |
| `calendar_update` | Changes one, or every one of an event that repeats | `event_id`, `all`?, `title`?, `start`?, `end`?, `all_day`?, `location`?, `notes`?, `remind_minutes`?, `repeat`?, `repeat_until`? | no |
| `calendar_delete` | Deletes one, or every one of an event that repeats | `event_id`, `all`? | when set to |

## Web and connected apps

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `web_search` | Searches the web | `query`, `limit`? | no |
| `fetch_url` | Reads a page, a PDF or a feed | `url`, `find`? | no |
| `look_at_page` | Opens a page in a small browser and shows a picture of it, in the chat and to the model | `url`, `part`?, `find`? | no |
| `github_search` | Searches GitHub | `query`, `kind`?, `limit`? | no |
| `github_repo` | Reads a repository, a folder or a file | `repo`, `path`?, `ref`? | no |
| `github_issue` | Reads an issue or a pull request | `repo`, `number` | no |
| `github_activity` | Lists recent issues, pull requests, commits or releases | `repo`, `kind`?, `state`?, `limit`? | no |
| `gmail_search` | Searches your Gmail | `query`, `limit`? | no |
| `gmail_read` | Reads one email | `message_id` | no |
| `drive_search` | Searches your Google Drive | `query`, `limit`? | no |
| `drive_read` | Reads a file from it | `file_id` | no |
| `notion_search` | Searches the Notion pages you shared with Primnox | `query`, `limit`? | no |
| `notion_read` | Reads a page or a database | `page_id` | no |
| `slack_channels` | Lists the channels it can see | `limit`? | no |
| `slack_search` | Searches messages | `query`, `limit`? | no |
| `slack_read` | Reads a channel or a thread | `channel`, `limit`?, `thread`? | no |

## Skills

| Tool | What it does | Takes | Asks |
|---|---|---|---|
| `read_skill` | Reads a skill's instructions | `name`, `file`? | no |
| `find_skill` | Looks for a skill among those by other people that came with Primnox, in public collections, or behind a GitHub link you gave | `query` | no |
| `install_skill` | Adds one it found, after showing you all of it | `url` | every time |
| `make_skill` | Keeps one it wrote for you | `title`, `description`, `triggers`, `example`?, `instructions` | every time |
| `remove_skill` | Removes one you made or added | `name` | when set to |
