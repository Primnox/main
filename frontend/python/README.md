# Python for Primnox Web

What the web build brings so that a chat can make files (`../src/web/python`): [Pyodide](https://pyodide.org) (MPL-2.0), the libraries for Word, Excel,
PowerPoint, PDF and charts, and Noto and DejaVu fonts. Each keeps its own licence, which is in its package.

| File | What it is |
|---|---|
| `lock.py` | Which versions. Run it after a change there, and commit what it writes |
| `lock.json` | Every file, its address and its checksum. Nothing else is taken |
| `plugin.mjs` | Fetches them once into `node_modules/.cache` and puts them in the web build and on the dev server, under `/py/` |

They are not in the repository (40 MB) and not in the desktop app, which has its own Python.
