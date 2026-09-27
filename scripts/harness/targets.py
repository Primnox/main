"""Windows the harness owns, with ground truth the model cannot fake.

Each target is a tiny Windows Forms app run in its own PowerShell process. It
writes its state to a JSON file whenever that state changes, so a verdict is
read from the world — "the Play button was pressed", "the box contains this
text" — and never from the assistant saying it did something.

Windows Forms, not Tk, and that choice is load-bearing. Tk draws its own
widgets, so UI Automation sees a Tk window's title bar and nothing inside it
(measured 2026-09-26: eight elements, all window chrome, no text box). A
harness built on that grades the agent against a window no real app looks
like. Forms controls are native Win32 controls with real UIA providers — a
TextBox with ValuePattern, Buttons with InvokePattern — the same shape as
Notepad, Settings or a Chromium app with accessibility on.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

_COMMON = r'''
param([string]$StatePath, [string]$Title)
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
function Save($obj) { [IO.File]::WriteAllText($StatePath, ($obj | ConvertTo-Json -Compress)) }
$form = New-Object Windows.Forms.Form
$form.Text = $Title
$form.StartPosition = 'Manual'
$form.Location = New-Object Drawing.Point(80, 80)
$form.Size = New-Object Drawing.Size(440, 240)
'''

_PLAYER = _COMMON + r'''
$script:state = @{ plays = 0; now_playing = $null }
$label = New-Object Windows.Forms.Label
$label.Text = 'Track: Morning Run (demo) - Stopped'; $label.AutoSize = $true
$label.Location = New-Object Drawing.Point(20, 20)
$play = New-Object Windows.Forms.Button
$play.Text = 'Play'; $play.Location = New-Object Drawing.Point(20, 70); $play.Size = New-Object Drawing.Size(120, 34)
$pause = New-Object Windows.Forms.Button
$pause.Text = 'Pause'; $pause.Location = New-Object Drawing.Point(160, 70); $pause.Size = New-Object Drawing.Size(120, 34)
$play.Add_Click({ $script:state.plays++; $script:state.now_playing = 'Morning Run'; $label.Text = 'Track: Morning Run (demo) - Playing'; Save $script:state })
$pause.Add_Click({ $script:state.now_playing = $null; $label.Text = 'Track: Morning Run (demo) - Paused'; Save $script:state })
$form.Controls.AddRange(@($label, $play, $pause))
Save $script:state
[Windows.Forms.Application]::Run($form)
'''

_NOTES = _COMMON + r'''
$label = New-Object Windows.Forms.Label
$label.Text = 'Notes'; $label.AutoSize = $true; $label.Location = New-Object Drawing.Point(20, 15)
$box = New-Object Windows.Forms.TextBox
$box.AccessibleName = 'Notes text'
$box.Location = New-Object Drawing.Point(20, 45); $box.Size = New-Object Drawing.Size(380, 28)
$box.Add_TextChanged({ Save @{ text = $box.Text } })
$form.Controls.AddRange(@($label, $box))
Save @{ text = '' }
[Windows.Forms.Application]::Run($form)
'''


class Target:
    def __init__(self, kind: str, title: str) -> None:
        self.kind = kind
        self.title = title
        workdir = Path(tempfile.mkdtemp(prefix="primnox_harness_"))
        self.state_path = workdir / "state.json"
        self.script_path = workdir / f"{kind}.ps1"
        self.proc: subprocess.Popen | None = None

    def __enter__(self) -> "Target":
        script = {"player": _PLAYER, "notes": _NOTES}[self.kind]
        self.script_path.write_text(script, encoding="utf-8")
        self.proc = subprocess.Popen(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA",
             "-File", str(self.script_path), str(self.state_path), self.title],
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(100):
            if self.state_path.exists():
                break
            time.sleep(0.1)
        time.sleep(0.8)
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
            return json.loads(self.state_path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            return {}
