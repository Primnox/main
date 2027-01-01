# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller packaging source for the Primnox backend.

Hand-authored, and tracked in git despite the root `.gitignore`'s `*.spec`
rule — see the exception there. This file encodes decisions (what to collect,
what to exclude, which data files the frozen app resolves through
`sys._MEIPASS`) that nothing regenerates.

Run from `backend/`:

    python -m PyInstaller primnox_backend.spec --clean -y      (not `pyinstaller`: it leaves the app's own files out)

Output is `backend/dist/primnox_backend/`, which
`frontend/src-tauri/tauri.bundle.conf.json` copies into the installer as the
`primnox_backend` resource and `src-tauri/src/backend.rs` spawns at startup.
Those three names must agree; changing one means changing all of them.

ONEDIR, not onefile. A onefile build unpacks everything to a temp
directory on every launch before the first line of Python runs, which reads as
a hang. Onedir also lets the NSIS installer's own compression do the work
once, at install time, instead of on every start.
"""
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

# The spec runs with CWD = the directory it lives in (backend/), but SPECPATH
# is the reliable anchor — `--clean` and CI both invoke it from elsewhere.
BACKEND = Path(SPECPATH).resolve()          # noqa: F821 — PyInstaller injects it
REPO = BACKEND.parent

# ── Data the frozen app resolves at runtime ────────────────────────────────
# Both of these are looked up under sys._MEIPASS first (see
# primnox2/privacy/mirror.py:_resolve_model_source and
# primnox2/storage/vault.py:_wordlist_path), so the destination names here are
# load-bearing, not cosmetic.
datas = []

# The DeBERTa PII model behind Privacy Mirror (373 MB) is a download of its own:
# Primnox fetches it as it first opens (privacy/mirror.py fetch_ahead), Primnox Setup
# asks whether the person wants it (installer/, models/parts.py), and no message goes to a hosted model until it is there or was turned down.
# PRIMNOX_BUNDLE_MIRROR=1 puts it in all the same, for a PC without internet.
if os.environ.get("PRIMNOX_BUNDLE_MIRROR") == "1":
    pii_model = BACKEND / "models" / "pii"
    if not (pii_model / "config.json").is_file():
        raise SystemExit(f"no PII model at {pii_model}: run `python fetch_pii_model.py` first.")
    datas.append((str(pii_model), "models/pii"))

# BIP-39 wordlist for the vault's recovery phrase. Unlike the model there is
# no fallback — vault.py raises FileNotFoundError — so this one is fatal.
wordlist = REPO / "website" / "wordlist.txt"
if not wordlist.is_file():
    raise SystemExit(f"BIP-39 wordlist missing at {wordlist}; cannot build.")
datas.append((str(wordlist), "."))

# Everything non-.py inside the package: guides/*.md, settings/providers.json,
# skills/** (SKILL.md, template packs, selection-index.json). These are read
# package-relative rather than through _MEIPASS, so they must keep their
# position under `primnox2/`.
datas += collect_data_files("primnox2", include_py_files=False)
# Python that is a file and not a module: copied into the sandbox for a model's script to import (sandbox/workspace.py), or
# run there from the pptx skill's folder. Left out until 2026-12-30: `from primnox_docs import Report` failed in the installed
# app, where nothing said why, and worked wherever it was tested.
datas += collect_data_files("primnox2", include_py_files=True, includes=[
    "sandbox/doc_themes.py", "sandbox/doc_changes.py", "coding/for_scripts/*.py", "coding/for_scripts/bin/*", "skills/pptx/scripts/**/*.py", "skills/others/**/*.py"])

# ── Third-party collection ─────────────────────────────────────────────────
hiddenimports = []
binaries = []

# What the small models are read with (models/small_bert.py, small_deberta.py). tokenizers and safetensors carry native
# code, and huggingface_hub loads its own parts by name, which static analysis cannot see: without this a build could not
# fetch the memory search models, and would say nothing but "using word matching" in a log.
for pkg in ("tokenizers", "safetensors", "huggingface_hub"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# What hears a video (models/hearing.py): whisper.cpp behind `_pywhispercpp`, a native module of its own beside the
# package, which only the program started with --hear imports. A build machine without it still builds: a video is then
# watched and its captions read, not listened to.
try:
    import _pywhispercpp  # noqa: F401
    hiddenimports += ["_pywhispercpp", "pywhispercpp.model"]
except ImportError as exc:
    print(f"WARNING: no pywhispercpp ({exc}): this build can't listen to videos")

# What draws a PDF's pages (assets/page_drawer.py), which only the program started with --draw imports: PDFium is a library
# beside `pypdfium2_raw` that static analysis can't see.
for pkg in ("pypdfium2", "pypdfium2_raw"):
    pkg_datas, pkg_binaries, pkg_hidden = collect_all(pkg)
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

# SQLCipher (storage/db.py): primnox.db itself when encryption is on. Its
# native extension is the database driver, so unlike pywinpty there is no
# fallback: a build without it could not open an encrypted user's data.
# Refused here rather than discovered on someone's machine.
import importlib.util as _ilu  # noqa: E402
if _ilu.find_spec("sqlcipher3") is None:
    raise SystemExit("sqlcipher3 missing (pip install sqlcipher3-wheels); cannot build.")
pkg_datas, pkg_binaries, pkg_hidden = collect_all("sqlcipher3")
datas += pkg_datas
binaries += pkg_binaries
hiddenimports += pkg_hidden + ["sqlcipher3.dbapi2"]

# pywinpty: the Code tab's terminal (coding/pty.py). It carries the native
# pseudo-console bindings, and it is imported lazily, so it is named here. A
# build machine without it still builds; the terminal falls back to one
# command at a time.
try:
    pkg_datas, pkg_binaries, pkg_hidden = collect_all("winpty")
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden
except Exception:
    pass

# uvicorn/fastapi resolve their loop, protocol and lifespan implementations by
# string at runtime — `uvicorn[standard]` in requirements.txt is what makes
# these importable, and static analysis cannot see any of them.
hiddenimports += collect_submodules("uvicorn")
hiddenimports += [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "websockets.legacy",
    "anyio._backends._asyncio",
]

# keyring picks its backend at runtime by walking entry points; on Windows the
# credential-locker backend is the one the vault actually uses.
hiddenimports += collect_submodules("keyring.backends")

# The app's own package — app.py mounts routers that import laterally, and
# skills are discovered by directory walk rather than by import.
# The terminal client's screen is that program's (the end of this file); the engine never opens it.
hiddenimports += [m for m in collect_submodules("primnox2") if not m.startswith("primnox2.tui")]

# graphifyy installs as the module `graphify` (see requirements.txt).
hiddenimports += ["graphify"]

# Document generation. reportlab and matplotlib both load fonts/backends
# through data files rather than imports.
for pkg in ("reportlab", "matplotlib", "pptx", "docx", "openpyxl"):
    try:
        hiddenimports += collect_submodules(pkg)
        datas += collect_data_files(pkg)
    except Exception as exc:  # a missing optional package must not kill the build
        print(f"WARNING: could not collect {pkg}: {exc}")

# ── Exclusions ─────────────────────────────────────────────────────────────
# Weight ~= install size ~= download size. None of these are imported by the backend. PyTorch and transformers are named
# because a computer that builds may have them (requirements-models.txt), and others ask for them when they are there.
excludes = [
    "tkinter",
    "PyQt5", "PyQt6", "PySide2", "PySide6",
    "IPython", "jupyter", "notebook", "ipykernel",
    "pytest", "_pytest",
    "torch", "transformers", "sentencepiece", "tensorboard",
    "tensorflow", "jax", "flax",
]

a = Analysis(                                            # noqa: F821
    ["pyinstaller_entry.py"],
    pathex=[str(BACKEND)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)                                        # noqa: F821

exe = EXE(                                               # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="primnox_backend",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # UPX corrupts some DLLs and saves little on an already-compressed
    # installer. Off deliberately, not by omission.
    upx=False,
    # No console window: Tauri spawns this as a child of a GUI app, and a
    # flashing terminal on launch reads as malware.
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# ── `primnox`, the terminal client ──────────────────────────────────────────
# A program of its own, with a console, in the same folder and with the same libraries: what it adds is itself and the toolkit it draws
# with. That folder is the one the installer puts on the PATH (windows/hooks.nsh, primnox2/on_path.py): beside the two programs there is
# only _internal in it. Textual and rich load their parts by name, which the static analysis cannot see.
import json as _json  # noqa: E402
version_file = Path(workpath) / "app-version.txt"        # noqa: F821 - PyInstaller injects it
version_file.parent.mkdir(parents=True, exist_ok=True)
version_file.write_text(_json.loads((REPO / "frontend" / "package.json").read_text(encoding="utf-8"))["version"], encoding="utf-8")
cli = Analysis(                                          # noqa: F821
    ["pyinstaller_cli.py"],
    pathex=[str(BACKEND)],
    datas=collect_data_files("textual") + [(str(version_file), ".")],
    hiddenimports=collect_submodules("textual") + collect_submodules("rich"),
    excludes=excludes + ["numpy", "PIL", "pandas", "matplotlib"],
    noarchive=False,
)
cli_exe = EXE(                                           # noqa: F821
    PYZ(cli.pure),                                       # noqa: F821
    cli.scripts,
    [],
    exclude_binaries=True,
    name="primnox",
    upx=False,
    console=True,
    icon=str(REPO / "frontend" / "src-tauri" / "icons" / "icon.ico"),
)

coll = COLLECT(                                          # noqa: F821
    exe,
    a.binaries,
    a.datas,
    cli_exe,
    cli.binaries,
    cli.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="primnox_backend",
)
