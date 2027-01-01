---
title: Tests
lead: What is checked, and how to run it.
---
## Run them

| What | Where | Command |
|---|---|---|
| The engine | `backend/` | `python -m pytest -q` |
| Desktop control, on a real Windows desktop | `backend/` | `python -m pytest -m computer` |
| The interface's types | `frontend/` | `npx tsc --noEmit` |
| The interface | `frontend/`, `packages/ui/` | `npx vitest run` |
| Primnox Web's encryption, vault and server | `web/client/`, `web/server/` | `npm test` |
| Whole pages in real browsers | `qa/web/` | `npx playwright test` |
| The app itself, doing whole jobs | the top folder | `python -m scripts.harness` |
| The engine's own speed and how it holds up, with a stand-in model | the top folder | `python -m scripts.engine_bench` |

On Windows, leave out two files that need Linux or a long race:

```powershell
python -m pytest -q --ignore=tests/test_code_race.py --ignore=tests/test_sandbox_bubblewrap.py
```

On Linux a handful fail on purpose: they need PowerShell, Windows folders or bubblewrap. Any other failure is real.

The tests that hold the small models against PyTorch are skipped without it. To run them too: `pip install -r requirements-models.txt` in `backend/`.

## What a good test is here

It checks what a person would notice, and it fails without the change. Many carry the date and the measurement of the fault they came from; keep that when you change one.

A few conversations are compared with a recording of what they stored. When a change means them to differ, record them again: `PRIMNOX2_UPDATE_GOLDEN=1 python -m pytest tests/test_golden.py`.

No test uses a real model or a key. Anything that asks one is given a scripted answer. Two things do, by hand, with an OpenRouter key and for money:

- `python -m scripts.real_models --yes`, before a release: a deck, a CSV, one fact in an 84-slide lecture, a picture, a PDF, a chart, a small app, memory, the web, a fault in a project and a `!` command, with the model behind Primnox's AI credits. It opens the files that were made and looks for the number in the answer, takes two to five minutes, costs a cent or two, and ends with an error when something failed. `--only deck,pdf` makes it shorter; `--all` asks Claude, GPT and Gemini too, for about 40 cents.
- `python -m scripts.agent_bench --yes` runs Primnox and Claude Code on the same small projects and the same model, for a few cents; what it and the engine bench found is in `docs/engineering-audit.md`.
