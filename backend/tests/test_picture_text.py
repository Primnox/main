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


@pytest.mark.parametrize("looks", [True, False])
def test_a_model_that_gets_no_pictures_is_told_so(looks):
    """It was told that no words were read, and made letters out of the photo with Python for seven minutes."""
    from primnox2.context import service as context
    photo = {"id": "a1", "original_name": "boarding-pass.png", "kind": "image", "extracted_text": None, "metadata": '{"ocr_required": true}'}
    block, *_ = context._render_assets([photo], 1000, looks=looks)
    assert (assets.UNSEEN in block) is not looks
    words = {**photo, "extracted_text": "Text read from this picture (only the text; you cannot see the picture itself):\nGATE C47"}
    block, *_ = context._render_assets([words], 1000, looks=looks)
    assert "GATE C47" in block and assets.UNSEEN not in block


def test_and_again_when_it_opens_the_picture(monkeypatch, tmp_path):
    from PIL import Image

    from primnox2.context import images
    from primnox2.tools import builtins
    from primnox2.tools.registry import ToolContext
    monkeypatch.setattr(ocr, "read_text", lambda path: "")
    monkeypatch.setattr(images, "may_look", lambda *a: False)
    Image.new("RGB", (40, 30), "teal").save(tmp_path / "x.png")
    kept = assets.ingest_bytes((tmp_path / "x.png").read_bytes(), "IMG_2231.png")
    monkeypatch.setattr(builtins.assets, "get", lambda a: {**kept, "status": "ready", "extracted_text": None, "metadata": '{"ocr_required": true}', "kind": "image"})
    got = builtins._read_asset({"asset_id": kept["id"]}, ToolContext(conversation_id="c"))
    assert got["status"] == "error" and assets.UNSEEN in got["output"]
