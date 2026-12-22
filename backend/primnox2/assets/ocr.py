"""Read the text in a picture with the recogniser built into Windows.

Runs on this computer, so a screenshot becomes ordinary text that the Privacy
Mirror treats like anything else. The picture itself is never sent anywhere.
"""
from __future__ import annotations

import base64
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from ..child_env import child_env

log = logging.getLogger("primnox2.assets.ocr")

TIMEOUT_SECONDS = 40
# The recogniser refuses very large bitmaps, and a phone photo easily is one.
MAX_SIDE = 2500

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, [Type]$type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(); $t.Result }
$file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:PRIMNOX_OCR_PATH)) ([Windows.Storage.StorageFile])
$stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Wait-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { exit 2 }
$result = Wait-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$result.Lines | ForEach-Object { $_.Text }
$stream.Dispose()
"""


def available() -> bool:
    return sys.platform == "win32"


def read_text(path: Path) -> str:
    """The lines found in the picture, or "" when there are none or it fails."""
    if not available():
        return ""
    smaller: Path | None = None
    try:
        smaller = _shrunk(path)
        env = child_env(PRIMNOX_OCR_PATH=str((smaller or path).resolve()))
        done = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
             base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")],
            env=env, capture_output=True, timeout=TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if done.returncode != 0:
            log.warning("text recognition failed (exit %s): %s", done.returncode,
                        done.stderr.decode("utf-8", "replace")[:300])
            return ""
        return done.stdout.decode("utf-8-sig", "replace").replace("\r\n", "\n").strip()
    except Exception:  # noqa: BLE001 — a picture we cannot read is still a picture
        log.warning("text recognition failed", exc_info=True)
        return ""
    finally:
        if smaller:
            smaller.unlink(missing_ok=True)


def _shrunk(path: Path) -> Path | None:
    """A smaller copy of an oversized picture, or None when it fits already."""
    from PIL import Image

    with Image.open(path) as image:
        if max(image.size) <= MAX_SIDE:
            return None
        image.thumbnail((MAX_SIDE, MAX_SIDE))
        fd, name = tempfile.mkstemp(prefix="primnox-ocr-", suffix=".png")
        os.close(fd)
        image.convert("RGB").save(name)
        return Path(name)
