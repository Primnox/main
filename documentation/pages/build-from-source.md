---
title: Build from source
lead: Run Primnox from its code, and change it.
---
## What you need

Python 3.11 or newer, Node 22.22 or newer (on Node 24, 24.15 or newer), and git. The desktop window also needs Rust; without it, the interface runs in a browser.

## Run it

:::steps
1. **The engine**

   ```powershell
   cd backend
   pip install -r requirements.txt
   python run.py
   ```

2. **The interface**, in another terminal

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

   Open `http://localhost:5273`.

3. **Or the desktop window**, instead of step 2

   ```powershell
   npm run tauri:dev
   ```
:::

No model to hand? `python run_echo.py` starts the engine with a stand-in that repeats what you say. It shows whether a fault is Primnox's or a service's.

## Where things are

| Folder | What it is |
|---|---|
| `frontend/` | The interface, and the window in `src-tauri/` |
| `packages/ui/` | Parts shared by screens, and the icons |
| `backend/primnox2/` | [The engine](architecture.html) |
| `web/` | Primnox Web: its server, encryption and database. Its screens are the app's own, in `frontend/` |
| `design-system/` | The icon family. How the app looks is in `DESIGN.md` |
| `documentation/` | These pages |
| `docs/` | Specifications and records of decisions |

## House rules

- What people read is a sentence that says what happened and what to do next.
- Comments say **why**, with the measurement or the bug behind a choice.
- Icons come from Primnox's own family. Colours come from the theme.
- Something slow never runs on the engine's main loop.
- A change comes with a test.

`CLAUDE.md` in the source has all of them, with a list of safety rules that must not be weakened.

## Change these docs

Pages are in `documentation/pages`. Tools, settings, shortcuts, commands, tuning and routes are written from the code:

```powershell
python documentation/reference.py
```

```powershell
node documentation/build.mjs
```

The result is in `documentation/site`. A link that goes nowhere stops the build, and so does a tool or a setting with no words here.
