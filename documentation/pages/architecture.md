---
title: How a reply is made
nav: How it works
lead: The parts of Primnox, and what happens between Enter and the last word.
---
## The parts

| Part | What it is | Where |
|---|---|---|
| The window | Tauri, in Rust: windows, updates, the built-in browser | `frontend/src-tauri` |
| The interface | React and Fluent UI | `frontend/src`, `packages/ui` |
| The engine | Python and FastAPI on `127.0.0.1:4109` | `backend/primnox2` |
| The data | One SQLite database | [the data folder](files.html) |

The window starts the engine and shows the interface. The interface asks the engine over HTTP and hears what happens over one socket.

## From Enter to an answer

:::steps
1. **Your message is written down.** The answer to the request is a turn's id, before any model is asked. If the app closes now, the message isn't lost.
2. **The context is gathered.** Your message comes first, then as much of the rest as fits: the rules, the tools, the skills this needs, memory, what your documents say about it, and the conversation, newest first.
3. **Personal details are swapped out,** if the Privacy Mirror is on and the model isn't on this computer.
4. **The model writes.** Words are stored, then sent to the screen.
5. **If it asks for a tool,** the request is checked, you are asked if need be, the tool runs, and the result goes back to the model. This repeats until it has an answer.
6. **The reply is checked.** If it says something was saved and nothing was, the model is told to do it or to say that it didn't.
7. **The turn ends** as completed, failed or cancelled, and says why.
:::

Afterwards, out of your way, the chat gets its name, long conversations are summarised and new facts are filed.

## States

```text
queued → building_context → thinking → streaming → completed
                               ↕ tool_running, awaiting_input
                                                  → failed, cancelled
```

Three replies can be written at once. One conversation writes one at a time.

## Events

Everything that happens is an event with a number, kept in the database and then sent. If the window loses the connection, it asks for everything after the last number it saw. That's why a reply goes on where it was after a reload, with nothing missing or doubled.

## The engine's folders

| Folder | What's in it |
|---|---|
| `kernel` | Turns, workers, events, failures |
| `context` | What the model is sent, and summaries |
| `models` | Services, choosing between them, the Privacy Mirror's gate |
| `tools` | Every [tool](tools.html), and asking |
| `coding` | Code sessions, hooks, goals, schedules, rewind |
| `mcp` | MCP servers |
| `memory`, `knowledge` | Facts about you; the map of your documents |
| `artifacts`, `workspaces`, `assets` | What you and Primnox make and keep |
| `sandbox` | Running code shut in |
| `computer` | Reading and working windows |
| `agenda`, `todos` | The calendar, its reminders and what Primnox does by itself; the to-do list |
| `study` | Lessons and the code that draws them |
| `storage`, `account` | The database, encryption, signing in |
| `sync` | The same chats and memory on the PC and in Primnox Web |

## The small models inside

Three small models run on your computer whatever model you chat with. All are read with numpy; Primnox doesn't need PyTorch.

| What for | When it loads | Memory |
|---|---|---|
| Finding a name in a message, for the Privacy Mirror | With the first message to a hosted model | about 400 MB |
| Finding memories by meaning | As Primnox starts | part of the 250 MB Primnox takes at rest |
| Finding them better | With the first search of memory | about 190 MB |

Measured on Linux on 25 December 2026.

The full rules a turn follows are in `docs/CONVERSATION_RUNTIME_SPEC.md` in the source.
