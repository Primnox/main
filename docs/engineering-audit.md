# Primnox Engineering Audit

2026-12-22. What is under Primnox, read in the source, measured running, and run beside Claude Code on the same
model. **Measured** means a number from this audit; **Read** means seen in the code, not measured; **Not checked**
means exactly that. Anyone can repeat the numbers:

```bash
python -m scripts.engine_bench                          # the engine, with a stand-in model; free, about 4 minutes
OPENROUTER_API_KEY=… python -m scripts.agent_bench --yes # Primnox and Claude Code on the same tasks; about 5 cents
```

Machine: 4 cores, Linux, no GPU. Model: `deepseek/deepseek-v4.1-flash-1214` through OpenRouter.

## In short

- **The runtime is sound.** 40 to 60 ms of its own before the model is asked, nothing leaked in 300 turns, a kill in the
  middle of a reply loses nothing already written, Stop reaches the model in 25 ms.
- **The prompt cache is handled as well as it can be.** Every request begins with exactly the one before it.
- **The agent works as well as Claude Code and takes more steps to do it.** Both did 10 of 10 tasks. Primnox took 8.7
  model calls a task against 5.5; after this audit's changes 5.6 against 5.3, with fewer tokens than Claude Code.
- **The Privacy Mirror was nearly all of Primnox's own time**: 13.3 of 13.8 seconds in three Code tasks. It is
  still the first thing to make faster.
- **The largest gaps are around the code, not in it**: no automatic test run (CI) at all, 33 of 38 Python packages with
  no version set, and one 941-line function at the centre.

## Scorecards

My judgement from the evidence below, out of 10, with the weights proposed. Not a measurement.

| Scorecard | Weight | Score | Why |
|---|---|---|---|
| Architecture and code quality | 25% | 7 | 254 modules, no import-time cycles; but 77 of them depend on each other in a ring once late imports count, and `_run_chat` is 941 lines with 201 paths through it |
| Runtime and performance | 20% | 7 | Very low overhead and no leaks; 820 MB at rest (about 250 MB since 25 December: no PyTorch), and the Mirror's cost on new text |
| Agent intelligence | 25% | 7 | Same results as Claude Code on the same model, in about as many calls, on small tasks; on 16 hard ones 15 done against 16, and quicker on nine |
| Reliability and security | 20% | 8 | Survives a kill, a cut line, a refused model; 5,655 tests pass. Until today most dropped connections weren't recognised |
| Developer experience | 10% | 5 | Unusually good comments and tests; no CI, unpinned builds |
| **Weighted** | | **7.0** | |

## Beside Claude Code: same model, same tasks

Five small projects, twice each, judged by tests neither agent saw (`scripts/agent_bench/tasks.py`).

| | Primnox before | First changes | Now (two rounds) | Claude Code (three rounds) |
|---|---|---|---|---|
| Tasks done | 10 of 10 | 10 of 10 | 20 of 20 | 30 of 30 |
| Model calls a task | 8.7 | 6.7 | **5.5 and 5.7** | 5.5, 5.3 and 5.3 |
| Tokens in a task | 138,513 | 105,983 | **51,692 and 57,757** | 78,205, 75,066 and 75,184 |
| Cost a task | $0.00257 | $0.00213 | **$0.00160 and $0.00155** | $0.00180, $0.00167 and $0.00166 |
| Seconds, median | 17.7 | 15.8 | 15.2 | 8.7, 9.8 and 11.0 |

The second round of "now" shared the machine with the test suite, so its seconds aren't given.

Read the seconds with care: the model's own speed varied from 5 to 42 seconds on the same task, for both. The calls and
tokens are the firmer numbers. Ten small tasks say nothing about long jobs in large projects.

Why Primnox took more steps, from its traces, and what was done:

| Cause | Now |
|---|---|
| Edits ran one per model call: a rename in five files was 7 calls | They go together, in order, and stop at the first that fails, where edits need no approval |
| The project map arrived as a reference, fetched again in the next call, every time | Arrives whole |
| `code_check` was offered with no check set, called, and failed | Offered only where there is one |
| After each edit the diff, or the whole new file, was sent back to the model that wrote it | "Exactly as sent"; the person still sees the diff |
| A search gave line numbers, and the next call read those files | It shows the code around each match, a small file whole |
| Every tool was described twice in each request, and 14 a Code session seldom needs were among them | Once, and those by name until asked about: 46,615 characters before any code, now 26,745 |
| **Still open:** Primnox is slower for the same number of calls | Not yet explained |

### Hard tasks, in large projects

The small tasks are solved every time by both, so they can't say which is better. Ten more (`scripts/agent_bench/hard.py`):
bugs planted far from where they show, a real bug in Werkzeug 3.1.9, a slow job and four wide features, in SQLGlot, NetworkX
and Werkzeug (239,000 lines). Once each, 15 minutes at most, judged by hidden checks and the project's own tests.

| Task | Primnox, first run | Primnox, after the changes below | Claude Code |
|---|---|---|---|
| Wrong rows from a query | 580 s | 250 s (106 s in another run) | 121 s |
| A new SQL dialect | **not done**, nothing written | 606 s | 424 s |
| An optimiser rule | done, but still going at 15 minutes, with a test file of 27,857 lines | 218 s | 221 s |
| Wrong minimum cut | 86 s | 58 s | 39 s |
| NaN weights in every path function | 195 s | 221 s | 249 s |
| A job that became slow | 77 s | 80 s | 24 s |
| The wrong column replaced | 150 s | **not counted**: it downloaded the original and copied the lines | 177 s |
| Hidden edges listed | 83 s | 44 s | 27 s |
| Uploads damaged at the end | 110 s | **not done**: broke one of the project's tests | 356 s |
| Several byte ranges | 645 s | 696 s, 305 of them one test suite that hangs here | 142 s |
| **Done** | **9 of 10** | **8 of 10** | **10 of 10** |

One run each says little about a single task: the same bug took Primnox 150 s and 16 calls, then 826 s and 185 calls. What
holds across them: Claude Code did every task and was faster on eight of ten. The problems were found on these same tasks, so
the second column flatters. The first run was already without the Privacy Mirror. Claude Code had no web tool; Primnox has.

What was wrong in Primnox, from its traces:

| Found | Now |
|---|---|
| The model was stopped at 30,000 characters of planning, 12 times in one task, and its plan thrown away | 90,000, and the plan is kept |
| Each step started without what the last one had thought | It goes back with the reply (models through OpenRouter) |
| One command grew to 409,306 characters and took 415 s | A call past 120,000 characters, or going in circles, is stopped |
| Temperature 0, measured on a very small local model, was sent to every model | A hosted model keeps its own in Code |
| Five identical listings ended the request after nine seconds | It is told once first |
| 16 of 69 commands in one task were written for another shell, not PowerShell | The answer shows the form that works |
| A limit of $0.25 a day is used up by about six large tasks | Unchanged: the person's to set |

#### After a second round of changes

One run each. Claude Code's times for the first ten are the ones above, from earlier the same day; the last six were run side
by side. Those six (`--fresh`) were written after the changes, and neither had seen them.

| Task | Primnox | Claude Code | |
|---|---|---|---|
| Wrong rows from a query | 49 s | 121 s | Primnox |
| A new SQL dialect | 359 s | 424 s | Primnox |
| An optimiser rule | 112 s | 221 s | Primnox |
| Wrong minimum cut | 87 s | 39 s | Claude Code |
| NaN weights in every path function | 143 s | 249 s | Primnox |
| A job that became slow | 16 s | 24 s | Primnox |
| The wrong column replaced | 567 s | 177 s | Claude Code |
| Hidden edges listed | 25 s | 27 s | about even |
| Uploads damaged at the end | **not done**: right for one kind of line ending, wrong for the other | 356 s | Claude Code |
| Several byte ranges | 112 s | 142 s | Primnox |
| *New:* a cycle that isn't there | 18 s | 40 s | Primnox |
| *New:* resumed downloads broken | 25 s | 42 s | Primnox |
| *New:* empty keys joined | 99 s | 74 s | Claude Code |
| *New:* many small groups slow | 44 s | 13 s | Claude Code |
| *New:* compressed request bodies | 130 s | 328 s | Primnox |
| *New:* earliest arrival | 44 s | 38 s | Claude Code |
| **Done** | **15 of 16** | **16 of 16** | |
| **Middle time** | **93 s** | 98 s | |

On the six new ones Primnox took 60 s and $0.0087 a task, Claude Code 89 s and $0.0127. Part of the speed is the company that
runs the model: Primnox now asks OpenRouter for a quick one, and Claude Code took what it was given. Primnox's bad cases are
worse than Claude Code's. One run a task: a second round of both, side by side, has not been made.

| Found | Now |
|---|---|
| Steps went back to the model as text in our own form while it called in its own: 62 of 2,259 calls came mixed up | They go back as calls and answers; none of the calls since came mixed up |
| The company running the model was left to chance: 108 to 356 tokens a second | The quickest at about the usual price (`models.speed`) |
| An edit sent twice refused the command sent with it, and ended the request | The edit is passed over and the command runs |
| A hung command was waited for until the limit, and what it had started was left running outside Windows | Stopped after a minute of doing nothing, with all it started |
| Nothing asked the model to step back | After 30 calls with nothing changed it is, and after 60 it asks helpers |

**Still open:** a request the model misreads is followed down the wrong path for minutes: asking it to step back did not help in the
one case seen, and sending helpers has not been measured. And finding callers and definitions (5 below) would shorten the looking around.

### Pages people look at

Three short requests (a landing page, a coffee shop's dashboard, a kanban board), one try each, the same model. Before the
changes the first ones were scored without knowing whose was whose, and Claude Code's were preferred all three times; one of
Primnox's had a table row fallen apart. Afterwards a neutral judge (the model itself, shown the pairs unlabelled, both ways
round, six times each) gave:

| | Primnox before | Primnox now | Claude Code | Now, votes |
|---|---|---|---|---|
| Landing page | 8.3 | **8.6** | 8.1 | 4 of 6 |
| Dashboard | 7.3 | **9.1** | 7.8 | 6 of 6 |
| Kanban board | 6.3 | 7.7 | **8.6** | 1 of 6 |

What changed: Code sees the pages it builds, in pictures and with a list of what is broken (`coding/look.py`); the design guide
asks for something drawn, for the features people expect, and for a second pass; and a model that was stopped for planning gets
less room to plan again. It is slower than it was: 4 to 10 minutes a page against 3 to 5. Claude Code hadn't finished any of
the three at 10 minutes. The landing page was still being polished at 10.

Three stranger ideas, thirteen minutes at most (a museum of lost sounds that makes its sounds in code, the ocean as one scroll, a
baker's page that changes with the hour): Primnox wrote one of three, stopped by its own limits: a call of 120,426 characters, a
reply of more than three minutes, and three rounds of planning. With those put right it wrote the other two, in one more try each;
every play button of the museum makes a sound. Claude Code wrote two of three in one try each, its ocean ending at 78 metres when
the time was up, and never got to the museum.

Codex, Cursor, Aider and OpenHands were **not run**. Cursor and Codex can't be pointed at the same model here; Aider and
OpenHands could be, and `scripts/agent_bench` takes another agent in about thirty lines.

## What was found and mended

| Found | Evidence | Now |
|---|---|---|
| 10 of 13 ordinary connection failures weren't recognised (the rules knew Node's names for them), so none was retried or moved to another provider | Each error put through `failures.from_exception` | Known by the kind of error |
| One 500 from the model ended the reply; two paused the provider for 30 s | Bench `cut` | Asked again, up to twice |
| Three replies at a time; the last of 8 chats waited 4.3 s before its question was sent | Bench `many` | 8 at a time: 0.39 s. Background work held to 3 |
| Privacy Mirror: a 300-line file read again after one change took 9.4 s | Timed | 0.6 s: the same text is read once |
| Privacy Mirror: the hosted model's own replies were read again before going back to it | Profiler | Only the known values are swapped |
| `PRIMNOX2_PRIVACY_MIRROR=off` did nothing | Read, then tested | Works |
| A model given by environment variable held on the first start only | Bench `crash` | Holds on every start |
| A summary the model can't write was asked for after every message | Bench `long` | Tried less and less |
| A script in the sandbox could leave a link to a file outside and be handed its contents | Shown working | Links aren't followed |
| Code run without a sandbox was given the model key | Shown working | It isn't |
| Edits were written in place: a crash half way cut the person's file short | Read | Written beside, then swapped in |
| Deleting a chat read the whole event log: 80 ms at 800,000 events | Timed | 2 ms, with the missing indexes |

Three ideas were tried and **dropped because the measurement said no**: an int8 version of the Mirror's model (missed 433 of
579 personal details, against 14), showing it fewer lines (no faster), and a full-text index for search (the scan is
20 to 60 ms at 40,000 messages). ONNX Runtime was 17% faster with the same answers: worth having for the smaller installer,
not for speed.

## The twenty categories

| # | Category | State | Evidence |
|---|---|---|---|
| 1 | Core runtime | Strong | Measured: start 1.1 s, stop 0.2 s, idle 0.2% of a core, 16 threads. Read: workers claim jobs in one transaction; Stop checked in every wait |
| 2 | Inference pipeline | Strong | Measured: first word shown 5 ms after it arrives; 1.2 ms of processor time a word |
| 3 | Context | Strong | Measured: prefix kept 100% from message to message over 150 messages, broken once, when a summary is made. The summary is prose: no fixed list of decisions and open work |
| 4 | Agent loop | Good | Measured above. Read: step limits, repeat detection, one gate for every tool call. A turn cut off by a restart is reported, not carried on |
| 5 | Coding intelligence | The gap | Read: the repo map is regular expressions; no language server, no symbol lookup or "find callers". New today: an edit that breaks Python, JSON or TOML is said at once |
| 6 | Memory | Not checked | Its own benchmarks are in `scripts/bench_memory.py` |
| 7 | Tools | Good | Read: every call checked against its parameters; output kept whole or stored with a handle |
| 8 | Security | Strong | A separate audit today: nine holes closed, each with a test, and two more above |
| 9 | Database | Good | Measured: every frequent query uses an index. The event log is never trimmed: about 9 times the size of the words it carried |
| 10 | Performance | Mixed | Measured: no leak over 600 turns (823 to 831 MB). **820 MB at rest**, which was put down to the Mirror's model and was mostly PyTorch, loaded for memory search. Gone since 25 December: about 250 MB. GPU not checked: none here |
| 11 | Frontend | Partly checked | Measured: 83 KB to first paint, then 683 KB (compressed) for the app; 1,316 tests and 203 browser tests pass. Read: 9 memoised components beside 339 effects; long chats skip drawing what is off screen but keep it all in memory. Rerenders not profiled |
| 12 | Providers | Good | Read: adapters by wire format, health, breakers; local never falls back to cloud. See the first two rows above |
| 13 | Reliability | Strong | Measured: killed mid-reply, the database is intact, 151 of about 150 words kept, the next message works |
| 14 | Developer experience | Weak spot | **No CI.** 5 of 38 Python packages have a version. Read: 306 test files, comments that say why |
| 15 | Observability | Good | Read: tokens, cache, cost and calls per turn and helper; traces on request. Time per step isn't kept, which is why the Mirror's cost went unseen |
| 16 | Product intelligence | Partly checked | New today: effort by rules. Answer checking not measured |
| 17 | Concurrency | Good | Measured: 8 chats at once; waiting for an approval doesn't hold up other chats |
| 18 | Installing | Not checked | Needs Windows. Read: an updater; no way back to an earlier version found |
| 19 | Cost | Good | Measured: 78% of input from the cache; $0.0016 a task |
| 20 | Maturity | Good | Measured: no import cycles at start. `kernel/scheduler._run_chat` holds most of the agent in one function |

## The twenty questions about the agent

| | |
|---|---|
| 1. How is the loop built? | One function: context, model, tools, again. `kernel/scheduler.py _run_chat` |
| 2. When does it stop? | A reply with no call, after checks for promised work, a failing project check and stop hooks; or a limit, or repeating itself |
| 3. Planning apart from doing? | Plan mode, which can't edit. The plan is text, not a structure the runtime runs |
| 4. Dependencies between calls? | Reads together; now edits in order, stopping at a failure. They still run one after another, not at once |
| 5. Can it resume? | No. An interrupted turn is kept and can be retried or continued by message |
| 6. Task state apart from the chat? | The task list, yes; decisions and open work, no |
| 7. Does it pick relevant files? | The model does, with a map and search |
| 8. Symbols and dependencies? | Names by file only |
| 9. Does it notice what it broke? | The project's check, if one is set; syntax, since today |
| 10. A verification loop? | Yes: the check, twice to fix, then says so and offers another model |
| 11. Are parallel agents isolated? | `/batch` and `/race` in their own worktrees; helpers share the folder |
| 12. Duplicate work prevented? | Identical calls refused; an unchanged file isn't sent twice |
| 13. Context budget? | Yes, by the model's real window |
| 14. Provider caching? | Yes, measured |
| 15. Model and tool failures told apart? | Yes; now also most connection failures |
| 16. Recovery without starting over? | From a failed step, yes; from a restart, no |
| 17. Provenance? | Every event is logged and can be replayed |
| 18. Undo? | Files Primnox edited, yes; what a command changed, no |
| 19. Permissions at the boundary? | Yes: one gate, in the engine, not the window |
| 20. Can it say what it changed? | Yes: diffs per request, and a summary |

## What to do next, in order

| | What | Why | Size |
|---|---|---|---|
| 1 | **CI**: run the tests on Windows and Linux at every push | Over 8,000 tests exist and nothing runs them by itself | Small |
| 2 | **Fix the versions** of Python packages | Two builds a week apart can differ; a bad release of any of 33 packages is picked up unseen | Small |
| 3 | **The Mirror on new text**: 1 ms a word-piece, 9 s for 300 new lines | Most of Primnox's own time. A smaller model trained for the job, or a GPU where there is one. Not int8 | Large |
| 4 | **Load the Mirror's model only when a hosted model is used** | Done: it loads with the first message to a hosted model, and takes about 400 MB without PyTorch | Done |
| 5 | **Find callers and definitions** (a language server, or tree-sitter) | The clearest gap to Claude Code and Cursor in big projects | Medium |
| 6 | **A second round of the hard tasks**, both side by side | One run a task can be luck | Small, about $1 |
| 7 | **Trim the event log**: join the word-by-word events of old replies | It only grows | Medium |
| 8 | **Task state beside the summary**, then resuming a cut-off turn | Long jobs | Medium |
| 9 | **Split `_run_chat`** | 201 paths can't be held in anyone's head; do it behind the tests there are | Medium |
| 10 | **Keep the time of each step** | The Mirror's cost would have been visible from the first day | Small |

## Not checked

Windows and the packaged app, WebView2, GPU, memory retrieval quality, Codex, Cursor, Aider,
OpenHands, more than one run of each hard task, rerenders in the interface, clean installs and updates.
