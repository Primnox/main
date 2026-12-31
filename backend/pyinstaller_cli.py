"""PyInstaller's entry point for `primnox`, the terminal client: a small program of its own beside the engine, with a console.

The engine is built without one (pyinstaller_entry.py), so it can't be this as well. What it imports is what gets into it.
"""
import sys

from primnox2.cli import main

if __name__ == "__main__":
    sys.exit(main())
