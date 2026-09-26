"""The frozen backend's entry point (pyinstaller_entry.py) with no console.

The installer builds the backend with `console=False`, so Windows gives it no
standard streams, and uvicorn's logging died on `sys.stdout.isatty()` before
the port was bound — every launch of the packaged app (2026-09-26)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pyinstaller_entry as entry  # noqa: E402


def test_no_console_streams_go_to_a_log_in_the_data_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(entry, "DATA", tmp_path)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    entry._give_streams_somewhere_to_go()
    try:
        assert sys.stdout is not None and sys.stderr is not None
        assert sys.stdout.isatty() is False          # what uvicorn asks
        print("started")
        sys.stdout.flush()
        assert "started" in (tmp_path / "logs" / "backend.log").read_text(encoding="utf-8")
    finally:
        sys.stdout.close()


def test_a_real_console_is_left_alone(monkeypatch):
    before = sys.stdout
    entry._give_streams_somewhere_to_go()
    assert sys.stdout is before


def test_an_oversized_log_starts_again(tmp_path, monkeypatch):
    log = tmp_path / "logs" / "backend.log"
    log.parent.mkdir(parents=True)
    log.write_text("x" * (entry.LOG_MAX_BYTES + 1), encoding="utf-8")
    monkeypatch.setattr(entry, "DATA", tmp_path)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    entry._give_streams_somewhere_to_go()
    try:
        assert log.stat().st_size == 0
    finally:
        sys.stdout.close()
