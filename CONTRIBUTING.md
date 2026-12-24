# Contributing to Primnox

Thank you — Primnox gets better every time someone files a bug, sketches an
idea, or sends a patch. This guide covers how to help.

## Ground rules

- **Be cool.** Primnox has a personality — sharp, helpful, roasts back, but
  never a jerk. Contributors should match: direct and kind, no gatekeeping.
- **Privacy is the product.** Primnox is local-first, and in a chat it takes
  personal details out *before* anything reaches a hosted model (the Privacy
  Mirror). Any change that weakens those guarantees needs a very good reason.
  When in doubt, keep the data on the user's machine.

## Ways to contribute

- **Found a bug?** Open an issue with the steps that lead to it, the version (**Settings › About**), your system, and what
  you expected instead.
- **Have an idea?** Open an issue *first*, so we can shape it before you build it.
- **Want to code?** Say so on the issue, then open a pull request.
- **Found a security hole?** Not in a public issue: write to us through the security page of
  [the Primnox repository](https://github.com/Primnox/public).

## Project layout

Primnox is a **Tauri** window (Rust) around a **React + TypeScript** interface, which talks to a **Python (FastAPI)** engine
on `127.0.0.1:4109`.

| Folder | What it is |
|---|---|
| `frontend/` | The interface, and the window in `src-tauri/` |
| `packages/ui/` | Components and icons shared by its screens |
| `backend/primnox2/` | The engine: chats, models, memory, tools, the sandbox, Code |
| `web/` | Primnox Web: its server, its encryption and its database |
| `documentation/` | The documentation site |

`CLAUDE.md` has the full map, the conventions, and the safety rules that must not be weakened. Read its **Invariants** before
you touch privacy, memory, permissions or the sandbox.

## Set up

You need Python 3.11 or newer and Node 22.22 or newer; the desktop window also needs Rust.

```bash
cd backend
python -m venv venv
venv\Scripts\activate          # on Linux and macOS: source venv/bin/activate
pip install -r requirements.txt
python run.py                  # the engine, on 127.0.0.1:4109
```

```bash
cd frontend
npm install
npm run dev                    # the interface, on http://localhost:5273
npm run tauri:dev              # or the desktop window
```

`python run_echo.py` starts the engine with a stand-in model, with no key and no network. It is the quickest way to tell a
fault of Primnox's from one of a service's.

## Pull requests

1. Fork, then branch off `main` (`feat/...` or `fix/...`).
2. Keep each pull request to one change.
3. Add a test that fails without your change, and run what it touches:

   ```bash
   cd backend  && python -m pytest -q tests/test_what_you_touched.py
   cd frontend && npx tsc --noEmit && npx vitest run
   ```

   On Linux a handful of engine tests fail on purpose: they need PowerShell, Windows folders or bubblewrap.
4. If somebody can see or do something differently, the words for it go in `documentation/pages/` and one line in
   `CHANGELOG.md` under **Unreleased**.
5. Say *what* changed and *why*. A picture for a change to the interface is gold.
6. **Sign the CLA**: add the agreement line from [CLA.md](CLA.md) to your first pull request. One time only.

## Licensing & the CLA — why we ask

Primnox uses the **Business Source License 1.1**, which automatically converts
to the **GNU AGPL v3.0** on **2029-06-30**. By contributing you agree your work
is licensed under those terms **and** you grant the maintainer the rights in
[CLA.md](CLA.md) — including the right to offer paid commercial licenses.

In plain terms: Primnox is **free for individuals and non-commercial use**, and
no company can use it commercially without a paid license until it becomes fully
open source (AGPL) in 2029. That commercial revenue is what keeps the project
alive. You keep full ownership of your contribution and can reuse it anywhere
else you like.

Thanks for helping build a more private way to use AI. 🛡️
