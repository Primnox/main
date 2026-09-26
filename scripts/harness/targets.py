"""Windows the harness owns, with ground truth the model cannot fake.

Each target is a tiny Tk app run in its own process. It writes its state to a
JSON file whenever that state changes, so a verdict is read from the world —
"the Play button was pressed", "the box contains this text" — and never from
the assistant saying it did something.

They are deliberately ordinary windows with ordinary titles: the point is to
exercise the same path a request about Spotify or Notepad takes (desktop
tools offered, window found, control granted, action taken), on something
the harness can check and nobody's real app is touched by.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_PLAYER = r'''
import json, sys, tkinter as tk
state_path = sys.argv[1]; title = sys.argv[2]
state = {"plays": 0, "now_playing": None}
def save(): open(state_path, "w").write(json.dumps(state))
root = tk.Tk(); root.title(title); root.geometry("420x220+80+80")
tk.Label(root, text="Track: Morning Run (demo)", font=("Segoe UI", 12)).pack(pady=10)
status = tk.Label(root, text="Stopped", font=("Segoe UI", 11)); status.pack()
def play():
    state["plays"] += 1; state["now_playing"] = "Morning Run"; status.config(text="Playing"); save()
def pause():
    state["now_playing"] = None; status.config(text="Paused"); save()
tk.Button(root, text="Play", width=12, command=play).pack(pady=6)
tk.Button(root, text="Pause", width=12, command=pause).pack()
save(); root.mainloop()
'''

_NOTES = r'''
import json, sys, tkinter as tk
state_path = sys.argv[1]; title = sys.argv[2]
root = tk.Tk(); root.title(title); root.geometry("520x260+120+120")
tk.Label(root, text="Notes", font=("Segoe UI", 12)).pack(pady=6)
box = tk.Entry(root, width=48, font=("Segoe UI", 11)); box.pack(pady=6)
def save(*_): open(state_path, "w").write(json.dumps({"text": box.get()}))
# Polled as well as on key release: text can arrive by paste or a UIA
# ValuePattern set, neither of which fires a key event.
def poll(): save(); root.after(400, poll)
poll(); root.mainloop()
'''


class Target:
    def __init__(self, kind: str, title: str) -> None:
        self.kind = kind
        self.title = title
        self.state_path = Path(tempfile.mkdtemp(prefix="primnox_harness_")) / "state.json"
        self.proc: subprocess.Popen | None = None

    def __enter__(self) -> "Target":
        script = {"player": _PLAYER, "notes": _NOTES}[self.kind]
        self.proc = subprocess.Popen([sys.executable, "-c", script, str(self.state_path), self.title])
        for _ in range(50):
            if self.state_path.exists():
                break
            time.sleep(0.1)
        time.sleep(0.5)
        return self

    def __exit__(self, *exc) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()

    @property
    def pid(self) -> int | None:
        return self.proc.pid if self.proc else None

    def state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
