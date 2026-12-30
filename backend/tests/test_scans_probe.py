"""Probe, to be taken out again: what the recogniser of Windows makes of turned, tall and skewed pages."""
import warnings

import pytest

from primnox2.assets import ocr

LETTER = """Green Hill Garden Club, 4 Mill Lane, Harrow
Dear Mr Okafor,
thank you for your letter of 3 January. Your plot is number 17, next to
the water tap. The yearly fee is 84.50 euros, due on 15 March 2027.
Please bring your own tools, and close the gate when you leave.
The meeting for new members is on Saturday, 20 February, at ten.
With kind regards, Maria Lindqvist, treasurer""".splitlines()

PROBE = ocr._HEAD + r"""
"MAX " + [Windows.Media.Ocr.OcrEngine]::MaxImageDimension
"LANGS " + (([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag }) -join ' ')
$null = [Windows.Graphics.Imaging.BitmapTransform, Windows.Graphics, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapRotation, Windows.Graphics, ContentType=WindowsRuntime]
foreach ($p in $env:PRIMNOX_OCR_PATH.Split('|')) {
  $file = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($p)) ([Windows.Storage.StorageFile])
  $stream = Wait-Op ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
  $decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
  foreach ($turn in 'None','Clockwise90Degrees','Clockwise180Degrees','Clockwise270Degrees') {
    try {
      $w = [System.Diagnostics.Stopwatch]::StartNew()
      $how = [Windows.Graphics.Imaging.BitmapTransform]::new()
      $how.Rotation = [Windows.Graphics.Imaging.BitmapRotation]::$turn
      $bitmap = Wait-Op ($decoder.GetSoftwareBitmapAsync([Windows.Graphics.Imaging.BitmapPixelFormat]::Bgra8, [Windows.Graphics.Imaging.BitmapAlphaMode]::Premultiplied, $how, [Windows.Graphics.Imaging.ExifOrientationMode]::IgnoreExifOrientation, [Windows.Graphics.Imaging.ColorManagementMode]::DoNotColorManage)) ([Windows.Graphics.Imaging.SoftwareBitmap])
      $r = Wait-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
      $words = @($r.Lines | ForEach-Object { $_.Words })
      $wide = @($words | Where-Object { $_.BoundingRect.Width -gt $_.BoundingRect.Height }).Count
      "READ " + (Split-Path $p -Leaf) + " $turn $($bitmap.PixelWidth)x$($bitmap.PixelHeight) angle=$($r.TextAngle) lines=$(@($r.Lines).Count) words=$($words.Count) wide=$wide letters=$(($r.Text -replace '\W','').Length) ms=$($w.ElapsedMilliseconds) :: " + $r.Text.Substring(0, [Math]::Min(110, $r.Text.Length))
      $bitmap.Dispose()
    } catch { "READ " + (Split-Path $p -Leaf) + " $turn ERROR $($_.Exception.Message)" }
  }
  $stream.Dispose()
}
"""


@pytest.mark.skipif(not ocr.available(), reason="Windows")
def test_probe(tmp_path):
    from PIL import Image, ImageDraw, ImageFont

    def page(lines, size, font, gap=1.7, at=(90, 120)):
        im = Image.new("RGB", size, "white")
        d, f = ImageDraw.Draw(im), ImageFont.load_default(font)
        for i, line in enumerate(lines):
            d.text((at[0], at[1] + i * font * gap), line, font=f, fill="black")
        return im
    letter = page(LETTER, (1768, 2500), 42)
    shop = [f"{n:>2} x seed packet {n} ........ {n}.{n % 10}5" for n in range(1, 60)] + ["TOTAL 184.20", "THANK YOU"]
    tall = page(shop, (700, 6000), 40, 2.2, (30, 60))
    names = {"up": letter, "right": letter.rotate(-90, expand=True), "down": letter.rotate(180), "left": letter.rotate(90, expand=True),
             "skew3": letter.rotate(3, fillcolor="white"), "skew12": letter.rotate(12, fillcolor="white"), "short": page(["Invoice 2041"], (1768, 2500), 60),
             "shortdown": page(["Invoice 2041"], (1768, 2500), 60).rotate(180), "blank": page([], (1768, 2500), 40),
             "tall2500": tall.resize((292, 2500)), "tall6000": tall}
    paths = []
    for name, im in names.items():
        im.save(tmp_path / f"{name}.png")
        paths.append(str(tmp_path / f"{name}.png"))
    for line in ocr._run(PROBE, 300, PRIMNOX_OCR_PATH="|".join(paths)).splitlines():
        warnings.warn("PROBE " + line, stacklevel=1)
