# The Synthetic Life Database

A made-up person: two years of chats, email, calendar, documents, notes, tasks, photos and git history that agree with
each other, and an answer key. A colleague who leaves in month 14 stops appearing in meetings, a renamed project still
answers to its old name, a coffee preference reverses twice. So "which project changed owners after the reorganisation?"
has one right answer, and a different result next release is a regression, not a mood.

`scripts/bench_memory.py` and the tests (`test_sldb.py`, `test_sdl_inject.py`) use it.

```bash
cd backend
python sdl/generate.py --list
python sdl/generate.py --pack memory-100 --out ./sdl-out                          # a pack and its answer key
python sdl/inject.py  --from ./sdl-out/memory-100 --load both --db ./try/primnox.db   # memories and graph into a database
python sdl/api_inject.py --from ./sdl-out/memory-100                              # its chats, through a running Primnox
python sdl/failure.py --from ./sdl-out/memory-100                                 # a damaged copy
python sdl/evolve.py  --from ./sdl-out/memory-100 --ticks 6                       # six more months
```

`inject.py` wants a database that Primnox has made: start it once with `PRIMNOX2_HOME=./try` and close it. `--app-db`
instead of `--db` writes beside your real memories, so it has to be asked for.

| Pack | What it is |
|---|---|
| `memory-10` | A smoke test, about a second |
| `memory-100` | Facts that replace each other, again and again |
| `office-500` | Meetings and documents, little code |
| `developer-1k` | A large codebase with a long history |
| `executive-5k` | Mostly meetings |
| `enterprise-50k` | Heavy on everything |
| `sldb-24m` | All of it: 177,000 nodes, 383,000 edges |

A pack is byte for byte the same on every run. A bigger one doesn't contain a smaller one, so compare a pack with itself
across two versions of Primnox.

## The questions

Six levels, counted apart, because a system can be excellent at recall and useless at following a chain:

| Level | Asks | Example |
|---|---|---|
| L1 | One fact, one source | Which laptop is in use now? |
| L2 | One subject, several kinds of source | Who is this person? |
| L3 | Two or more steps, in order | Who reviewed the pull request that brought in OAuth? |
| L4 | What was true when | Which recurring meetings stopped at the reorganisation? |
| L5 | Where work stopped | The oldest open TODO in this repository |
| L6 | The file among near-misses | The latest version that is neither a draft nor a copy |

`score.py` weighs the answer 40%, the evidence 25%, the time 15%, the path 10% and the speed 10%. Right answers without a
source come to about 71%, which counts as "needs work". What the answer key can't test is left out; a question a system
didn't answer scores nothing.

## What is easy to get wrong

- `inject.py` keeps each memory's own date. Loaded with today's date, "what is true now" would be whichever row came last.
- The graph goes under the scope `sdl:<pack>`, so it can be taken out again.
- `failure.py` removes files that were cited, renames folders, saves things twice and cuts an import short. The question is
  whether the system says that something is missing, or answers anyway.
- `evolve.py` lists which answers have gone stale. A system that indexed once still gives the old ones, and a frozen
  dataset never shows that.
