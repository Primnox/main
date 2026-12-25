# Primnox Setup

The window people download to install Primnox. It asks what they want, downloads Primnox's own signed
installer, checks it, runs it without its window, and fetches the models that were ticked.

| File | What it does |
|---|---|
| `ui/` | The window: plain HTML, CSS and JavaScript, no build step |
| `ui/liquid.js` | The drops, and the liquid that fills the window as things arrive |
| `src/setup.rs` | The installation, step by step, and what the installer is told |
| `src/fetch.rs` | Downloads and checks: Primnox by its signature, a model by its SHA-256 |
| `src/list.rs` | What there is, read at build time from the app's own `tauri.conf.json` and `files.json` |

What is passed on to the ordinary installer (`/NODESKTOP`, `/AUTOSTART`) is handled in
[`../frontend/src-tauri/windows/hooks.nsh`](../frontend/src-tauri/windows/hooks.nsh). What was ticked is written to
`choices.json` beside the models, where the app reads it (`backend/primnox2/models/parts.py`).

```
cargo test                  # the whole installation, against servers and an "installer" of its own
cargo run                   # the window
```

Building and releasing it: [`docs/releasing.md`](../docs/releasing.md).
