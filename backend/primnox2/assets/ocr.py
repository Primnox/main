"""Read the text in a picture, or on a scanned page, with the recogniser built into Windows.

Runs on this computer, so a screenshot becomes ordinary text that the Privacy
Mirror treats like anything else. The picture itself is never sent anywhere.
"""
from __future__ import annotations

import base64
import logging
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from ..child_env import child_env

log = logging.getLogger("primnox2.assets.ocr")

TIMEOUT_SECONDS = 40
# The recogniser refuses very large bitmaps (OcrEngine.MaxImageDimension), and what is this large reads as well as anything larger.
MAX_SIDE, FARTHEST = 2500, 10_000
# A till receipt a metre long, drawn 2500 high, is too narrow to read: a page is at least this wide, as far as the recogniser goes.
MIN_ACROSS = 1200
# Their numbers go to the recogniser in one variable, and Windows gives that 32,767 characters.
MAX_PAGES = 4000

_CJK = "\u3001-\u30ff\u3400-\u9fff\uf900-\ufaff\uff01-\uff5e"
_APART = re.compile(f"(?<=[{_CJK}]) (?=[{_CJK}])")

# The recogniser reads a page as it lies. One scanned upside down came back as "Einseell even 'spe691 pum", three quarters of its
# letters, and one on its side as single letters (measured on Windows, 2026-12-30). So each page is read both ways up, and on its
# side where neither has words, and what has the most letters in whole words is taken. A look takes a tenth of a second.
_HEAD = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime]
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType=WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Wait-Op($op, [Type]$type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); $t.Wait(); $t.Result }
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) { exit 2 }
$null = [Windows.Graphics.Imaging.BitmapTransform, Windows.Graphics, ContentType=WindowsRuntime]
function Read-Turned($decoder, [string]$turn) {
  $how = [Windows.Graphics.Imaging.BitmapTransform]::new()
  $how.Rotation = [Windows.Graphics.Imaging.BitmapRotation]::$turn
  $bitmap = Wait-Op ($decoder.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied, $how, [Windows.Graphics.Imaging.ExifOrientationMode]::IgnoreExifOrientation, [Windows.Graphics.Imaging.ColorManagementMode]::DoNotColorManage)) ([Windows.Graphics.Imaging.SoftwareBitmap])
  $found = Wait-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
  $bitmap.Dispose()
  $words = @($found.Text -split '\s+' | Where-Object { $_ })
  $letters = ($found.Text -replace '\W', '').Length
  $whole = (($words -match '^\p{L}{3,}[.,;:!?)]*$') -join '').Length
  @{ Found = $found; Score = $letters + 2 * $whole; Single = ($letters -lt 2 * $words.Count) -or ($words.Count -lt 3) }
}
function Read-Page($decoder) {
  $best = Read-Turned $decoder 'None'
  $other = Read-Turned $decoder 'Clockwise180Degrees'
  $single = $best.Single -and $other.Single
  if ($other.Score -gt 1.05 * $best.Score) { $best = $other }
  if ($single) {
    foreach ($turn in 'Clockwise90Degrees', 'Clockwise270Degrees') {
      $other = Read-Turned $decoder $turn
      if ($other.Score -gt 1.05 * $best.Score) { $best = $other }
    }
  }
  foreach ($line in $best.Found.Lines) {
    $left = $top = [double]::MaxValue; $right = $low = 0.0
    foreach ($word in $line.Words) {
      $box = $word.BoundingRect
      $left = [Math]::Min($left, $box.X); $top = [Math]::Min($top, $box.Y)
      $right = [Math]::Max($right, $box.X + $box.Width); $low = [Math]::Max($low, $box.Y + $box.Height)
    }
    "$([int]$left) $([int]$top) $([int]$right) $([int]$low) $($line.Text)"
  }
}
"""

_PICTURE = _HEAD + r"""
$file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:PRIMNOX_OCR_PATH)) ([Windows.Storage.StorageFile])
$stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
Read-Page $decoder
$stream.Dispose()
"""

# Windows draws the pages itself. The pictures inside a scan come in strips, on their side, or packed in ways (JBIG2) that
# pypdf can't open; a page drawn whole is none of that. All pages in one go, because PowerShell takes a second to start.
# 4.0, not 4: with a whole number PowerShell rounds the other one too, and drew pages at 2 times in place of 2.4.
# Before each page's lines comes a form feed with its number, which no recognised line has.
_PAGES = _HEAD + r"""
$null = [Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType=WindowsRuntime]
$null = [Windows.Data.Pdf.PdfPageRenderOptions, Windows.Data.Pdf, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$asAction = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
$watch = [System.Diagnostics.Stopwatch]::StartNew()
$file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($env:PRIMNOX_OCR_PATH)) ([Windows.Storage.StorageFile])
$source = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$pdf = Wait-Op ([Windows.Data.Pdf.PdfDocument]::LoadFromStreamAsync($source)) ([Windows.Data.Pdf.PdfDocument])
foreach ($n in $env:PRIMNOX_OCR_PAGES.Split(',')) {
  if ($watch.Elapsed.TotalSeconds -gt [int]$env:PRIMNOX_OCR_SECONDS) { break }
  $page = $null; $drawn = $null; $lines = @()
  try {
    $page = $pdf.GetPage([uint32]$n)
    $long = [Math]::Max($page.Size.Width, $page.Size.Height); $short = [Math]::Min($page.Size.Width, $page.Size.Height)
    $scale = [Math]::Max([double]$env:PRIMNOX_OCR_SIDE / $long, [double]$env:PRIMNOX_OCR_ACROSS / $short)
    $scale = [Math]::Min([Math]::Min(4.0, $scale), [double][Windows.Media.Ocr.OcrEngine]::MaxImageDimension / $long)
    $how = [Windows.Data.Pdf.PdfPageRenderOptions]::new()
    $how.DestinationWidth = [uint32][Math]::Max(1.0, $page.Size.Width * $scale)
    $how.DestinationHeight = [uint32][Math]::Max(1.0, $page.Size.Height * $scale)
    $drawn = [Windows.Storage.Streams.InMemoryRandomAccessStream]::new()
    $asAction.Invoke($null, @($page.RenderToStreamAsync($drawn, $how))).Wait()
    $drawn.Seek(0)
    $decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($drawn)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $lines = @(Read-Page $decoder)
  } catch {
    [Console]::Error.WriteLine("page ${n}: $($_.Exception.Message)")
  } finally {
    if ($null -ne $drawn) { $drawn.Dispose() }
    if ($null -ne $page) { $page.Dispose() }
  }
  "`f$n"
  $lines
}
$source.Dispose()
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
        return _laid_out(_run(_PICTURE, TIMEOUT_SECONDS, PRIMNOX_OCR_PATH=str((smaller or path).resolve())))
    except Exception:  # noqa: BLE001 — a picture we cannot read is still a picture
        log.warning("text recognition failed", exc_info=True)
        return ""
    finally:
        if smaller:
            smaller.unlink(missing_ok=True)


def read_pages(path: Path, numbers: "list[int]", seconds: float) -> "dict[int, str]":
    """What is written on these pages of a PDF, drawn and read as pictures: {page, from 0: its lines}.

    A page that was read and says nothing is there with "". One that isn't there wasn't reached in `seconds`."""
    if not available() or not numbers or seconds < 1:
        return {}
    try:
        said = _run(_PAGES, seconds + TIMEOUT_SECONDS, PRIMNOX_OCR_PATH=str(Path(path).resolve()), PRIMNOX_OCR_SIDE=str(MAX_SIDE), PRIMNOX_OCR_ACROSS=str(MIN_ACROSS),
                    PRIMNOX_OCR_SECONDS=str(int(seconds)), PRIMNOX_OCR_PAGES=",".join(map(str, numbers[:MAX_PAGES])))
    except Exception:  # noqa: BLE001 - a scan we cannot read is still a scan
        log.warning("reading a scan failed", exc_info=True)
        return {}
    out = {}
    for part in said.split("\f")[1:]:
        number, _, lines = part.partition("\n")
        out[int(number)] = _laid_out(lines)
    return out


_BOX = re.compile(r"(-?\d+) (-?\d+) (-?\d+) (-?\d+) (.*)")
COLUMN_WORDS, COLUMN_ROWS = 4, 5


def _laid_out(said: str) -> str:
    """The lines with what stands beside each other in one line, from "left top right bottom words".

    The recogniser ends a line at a wide gap, and gave a receipt as all its items and then all its prices (2026-12-30). Text in
    columns stays as it came, one column after the other: there each side has a good many words, row after row."""
    lines = [(*map(int, m.groups()[:4]), m[5].strip()) for m in map(_BOX.match, said.splitlines()) if m]
    rows: list[list[tuple]] = []
    for line in sorted(lines, key=lambda x: (x[1] + x[3], x[0])):
        last = rows[-1][-1] if rows else None
        shared = min(last[3], line[3]) - max(last[1], line[1]) if last else 0
        if last and 2 * shared > min(last[3] - last[1], line[3] - line[1]):
            rows[-1].append(line)
        else:
            rows.append([line])
    beside = [row for row in rows if len(row) > 1]
    wordy = sum(all(len(x[4].split()) >= COLUMN_WORDS for x in row) for row in beside)
    if wordy >= COLUMN_ROWS and 2 * wordy >= len(beside):
        rows = [[line] for line in lines]
    else:
        # In the order the recogniser gave: by height alone, columns that don't stand line by line came mixed, a line of each in turn.
        came = {line: n for n, line in reversed(list(enumerate(lines)))}
        rows.sort(key=lambda row: came[min(row)])
    # Chinese and Japanese come with a space after each character.
    return _APART.sub("", "\n".join("   ".join(x[4] for x in sorted(row)) for row in rows))


def _run(script: str, timeout: float, **env: str) -> str:
    done = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
         base64.b64encode(script.encode("utf-16-le")).decode("ascii")],
        env=child_env(**env), capture_output=True, timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if wrong := done.stderr.decode("utf-8", "replace").strip():
        log.warning("text recognition (exit %s): %s", done.returncode, wrong[:300])
    return "" if done.returncode else done.stdout.decode("utf-8-sig", "replace").replace("\r\n", "\n")


def _shrunk(path: Path) -> Path | None:
    """A smaller copy of an oversized picture, or None when it fits already."""
    from PIL import Image

    with Image.open(path) as image:
        # A long screenshot stays wide enough to read, as a long page does.
        most = min(FARTHEST, max(MAX_SIDE, MIN_ACROSS * max(image.size) // max(1, min(image.size))))
        if max(image.size) <= most:
            return None
        image.thumbnail((most, most))
        fd, name = tempfile.mkstemp(prefix="primnox-ocr-", suffix=".png")
        os.close(fd)
        image.convert("RGB").save(name)
        return Path(name)
