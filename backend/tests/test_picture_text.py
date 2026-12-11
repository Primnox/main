"""A picture with words in it reaches the model as those words."""
import pytest

from primnox2.assets import ocr
from primnox2.assets import service as assets


def _picture(path, lines, size=(900, 220)):
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("RGB", size, "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype("arial.ttf", 40)
    for i, line in enumerate(lines):
        draw.text((20, 30 + i * 80), line, font=font, fill="black")
    image.save(path, "PNG")


@pytest.mark.skipif(not ocr.available(), reason="uses the recogniser built into Windows")
@pytest.mark.parametrize("size", [(900, 220), (4000, 1200)])
def test_the_words_in_a_picture_are_read(tmp_path, size):
    path = tmp_path / "stored-without-an-extension"
    _picture(path, ["Invoice total: 4,250 rupees", "Due date: 15 January 2027"], size)
    text, meta = assets._extract_text(path, "image")
    assert "Invoice total" in text and "January" in text
    assert meta == {"ocr": True}


def test_a_picture_with_no_words_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(ocr, "read_text", lambda path: "")
    text, meta = assets._extract_text(tmp_path / "x.png", "image")
    assert text is None and meta == {"ocr_required": True}


def test_a_broken_picture_does_not_raise(tmp_path):
    path = tmp_path / "broken.png"
    path.write_bytes(b"not a picture")
    assert ocr.read_text(path) == ""
