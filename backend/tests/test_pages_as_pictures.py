"""What is drawn in a document, for a model that can see, and which page a thing is on (2026-12-30).

Of a PDF a model got the words as one text: "what does the chart on page 3 show?" had no answer.
"""
from __future__ import annotations

import base64
import io

import docx
import pptx
import pytest
from conftest import run_turn, wait_for_turn, wait_until
from docx.shared import Cm
from PIL import Image, ImageDraw
from pptx.util import Inches
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from primnox2.assets import office_pictures, page_drawer, pdf_text, service as assets
from primnox2.chat import turns
from primnox2.context import images, service as context
from primnox2.models import gateway
from primnox2.settings import service as settings
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext


def photo(colour: str, size=(300, 200)) -> io.BytesIO:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, format="PNG")
    out.seek(0)
    return out


def report(photo_on: int = 5) -> bytes:
    """Six pages: words and the same letterhead on each, a chart drawn on page 3, a photo on one more, page 6 has a table's lines."""
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=A4)
    head = ImageReader(photo("#8E95E1", (120, 60)))
    for n in range(1, 7):
        c.drawImage(head, 400, 760, 150, 60)
        c.drawString(60, 700, {3: "Revenue by month", 5: "The new bakery"}.get(n, f"Only words here, part {n}"))
        if n == 3:
            for i, tall in enumerate((40, 90, 60, 150, 120, 200, 170)):
                c.setFillColorRGB(0.1 * i, 0.4, 0.8)
                c.rect(80 + 50 * i, 300, 35, tall, stroke=0, fill=1)
            c.setFillColorRGB(0, 0, 0)
        if n == photo_on:
            c.drawImage(ImageReader(photo("#2C5F2D")), 60, 350, 400, 260)
        if n == 6:
            for i in range(12):
                c.line(60, 600 - 20 * i, 500, 600 - 20 * i)
        c.showPage()
    c.save()
    return out.getvalue()


def scan(pages: int = 2) -> bytes:
    """Pages that are a picture each, as a phone's scanning app makes them."""
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=A4)
    for n in range(pages):
        im = Image.new("RGB", (620, 877), "white")
        ImageDraw.Draw(im).text((60, 80), f"Letter {n + 1}", fill="black")
        c.drawImage(ImageReader(im), 0, 0, *A4)
        c.showPage()
    c.save()
    return out.getvalue()


def word_file() -> bytes:
    d, out = docx.Document(), io.BytesIO()
    d.add_paragraph("The bakery plan")
    d.add_picture(photo("#C0392B"), width=Cm(8))
    d.add_picture(photo("black", (20, 20)), width=Cm(0.4))          # a bullet, not worth showing
    d.add_paragraph("And the garden")
    d.add_picture(photo("#2C5F2D"), width=Cm(8))
    d.save(out)
    return out.getvalue()


def deck() -> bytes:
    p, out = pptx.Presentation(), io.BytesIO()
    for n in range(3):
        slide = p.slides.add_slide(p.slide_layouts[5])
        slide.shapes.title.text = f"Slide about {['flour', 'ovens', 'bread'][n]}"
        if n == 1:
            slide.shapes.add_picture(photo("#C0392B"), Inches(1), Inches(2))
    p.save(out)
    return out.getvalue()


class Sees:
    """A hosted model that can see; `got` are the requests as they went out."""
    base_url, is_local, requires_key, api_key, model = "https://api.anthropic.com", False, False, "k", "claude-sonnet-5-5"

    def __init__(self, *replies):
        self.replies, self.got = list(replies) or ["Fine."], []

    def stream(self, messages, model=None, usage=None, **_kw):
        self.got.append(list(messages))                 # a copy: the turn goes on with the same list
        yield self.replies[min(len(self.got), len(self.replies)) - 1]


@pytest.fixture(autouse=True)
def mirror_off(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_PRIVACY_MIRROR", "off")


@pytest.fixture
def seeing(monkeypatch):
    provider = Sees()
    monkeypatch.setattr(gateway, "active_provider", lambda: (provider, provider.model))
    return provider


def asset(data: bytes, name: str) -> str:
    aid = assets.ingest_bytes(data, name)["id"]
    wait_until(lambda: assets.get(aid)["status"] != "ingesting", what="file read")
    return aid


def ask(conversation, data: bytes, name: str, says: str):
    """(the message as it goes to the model, what is said of the file)"""
    turn = turns.create_turn(conversation, says)["turn_id"]
    assets.attach(turn, asset(data, name))
    bundle = context.build(conversation, says, turn_id=turn)
    return bundle.messages[-1], "\n".join(m["content"] for m in bundle.messages if m["role"] == "system"), turn


# ── The pages ────────────────────────────────────────────────────────────────
def test_the_pages_with_something_to_see_are_drawn_and_no_others(tmp_path):
    """Not for the letterhead that is on every page, nor for a table's lines."""
    (tmp_path / "r.pdf").write_bytes(report())
    got = page_drawer.draw(tmp_path / "r.pdf")
    assert got.total == 6 and got.pictured == [3, 5] and list(got.shown) == [3, 5]
    with Image.open(io.BytesIO(base64.b64decode(got.shown[5]["data"]))) as im:
        assert max(im.size) == page_drawer.SIDE and im.convert("RGB").getpixel((im.width // 3, im.height * 45 // 100))[1] > 80      # the green photo
    assert list(page_drawer.draw(tmp_path / "r.pdf", first=[5], most=1).shown) == [5]
    assert list(page_drawer.draw(tmp_path / "r.pdf", only=[1, -1, 9]).shown) == [1, 6]


def test_every_page_of_a_scan_is_worth_seeing(tmp_path):
    (tmp_path / "s.pdf").write_bytes(scan(3))
    assert page_drawer.draw(tmp_path / "s.pdf").pictured == [1, 2, 3]


def test_a_file_that_cannot_be_drawn_is_no_loss(tmp_path, monkeypatch):
    (tmp_path / "b.pdf").write_bytes(b"%PDF-1.7 broken")
    assert page_drawer.draw(tmp_path / "b.pdf") == page_drawer.Pages() == page_drawer.draw(tmp_path / "none.pdf")
    monkeypatch.setattr(page_drawer, "SECONDS", 0.01)               # one that keeps the program busy
    (tmp_path / "r.pdf").write_bytes(report())
    assert page_drawer.draw(tmp_path / "r.pdf") == page_drawer.Pages()


@pytest.mark.parametrize("says, pages", [
    ("What's on page 3?", [3]), ("compare pages 2-4 and 9", [2, 3, 4, 9]), ("Was steht auf Seite 12?", [12]), ("the 2nd page", [2]),
    ("p. 7, please", [7]), ("explica la p\u00e1gina 5", [5]), ("\u092a\u0947\u091c 4 \u092e\u0947\u0902 \u0915\u094d\u092f\u093e \u0939\u0948", [4]), ("\u7b2c3\u9875", [3]),
    ("the last page", [-1]), ("the first page", [1]), ("make 3 copies", []), ("in 2026 the page was new", []), ("a webpage 3 people like", [])])
def test_the_page_somebody_names(says, pages):
    assert images.pages_asked_for(says) == pages


# ── Page numbers ─────────────────────────────────────────────────────────────
def test_a_pdf_is_read_with_its_page_numbers(tmp_path):
    aid = asset(report(), "report.pdf")
    text = assets.get(aid)["extracted_text"]
    assert text.startswith("--- Page 1 ---\n") and "--- Page 3 ---\nRevenue by month" in text
    assert images.page_texts(text)[5] == "The new bakery"
    one = io.BytesIO()
    c = canvas.Canvas(one)
    c.drawString(60, 700, "A single page")
    c.save()
    (tmp_path / "one.pdf").write_bytes(one.getvalue())
    assert pdf_text.marked(pdf_text.read(tmp_path / "one.pdf")) == "A single page"


# ── With the message ─────────────────────────────────────────────────────────
def test_pages_go_with_the_message_each_under_its_name(conversation, seeing):
    message, said, _ = ask(conversation, report(), "report.pdf", "Sum this up")
    assert [p["says"] for p in message["images"]] == ["Page 3 of 6 of report.pdf", "Page 5 of 6 of report.pdf"]
    assert "[Pages 3 and 5 come with this message as pictures" in said
    for style, kind in (("anthropic", "image"), ("openai", "image_url")):
        parts = gateway._with_images([message], True, style)[0]["content"]
        assert [p["type"] for p in parts] == ["text", kind, "text", kind, "text"] and parts[0]["text"] == "Page 3 of 6 of report.pdf:"


def test_what_is_asked_for_comes_first(conversation, seeing, monkeypatch):
    monkeypatch.setattr(images, "MAX_PAGES", 1)
    for says, page in (("What is on page 3?", 3), ("Describe the new bakery", 5), ("how was the revenue by month", 3)):
        message, said, _ = ask(conversation, report(), "report.pdf", says)
        assert [p["says"] for p in message["images"]] == [f"Page {page} of 6 of report.pdf"], says
        assert f"More to see on page {8 - page}: read_asset with \"page\"" in said


def test_a_scan_nobody_could_read_goes_as_pictures(conversation, seeing, monkeypatch):
    """On a Mac or on Linux its words can't be read, and that was all there was to say of it."""
    monkeypatch.setattr(pdf_text.ocr, "read_pages", lambda *_a, **_k: {})
    message, said, _ = ask(conversation, scan(), "letter.pdf", "What does it say?")
    assert len(message["images"]) == 2 and "read them there" in said and "don't guess what it says" not in said


def test_pictures_in_a_word_file_and_in_a_deck(conversation, seeing):
    message, said, _ = ask(conversation, word_file(), "plan.docx", "Look at this")
    assert [p["says"] for p in message["images"]] == ["Picture 1 of 3 in plan.docx", "Picture 3 of 3 in plan.docx"]
    assert "[2 pictures out of it come with this message" in said
    message, *_ = ask(conversation, deck(), "talk.pptx", "Look at this")
    assert [p["says"] for p in message["images"]] == ["A picture on slide 2 of talk.pptx"]


def test_a_word_file_that_is_only_a_photo(conversation, seeing):
    d, out = docx.Document(), io.BytesIO()
    d.add_picture(photo("#C0392B"), width=Cm(8))
    d.save(out)
    message, said, _ = ask(conversation, out.getvalue(), "receipt.docx", "What did it cost?")
    assert len(message["images"]) == 1 and "[No words were found in it. A picture out of it comes with this message.]" in said


def test_what_would_help_with_a_scan_is_said():
    assert "A model that can see pictures can look at them" in assets.why_no_text({"scan": "unread"}, "pdf")
    assert "can look at them" not in assets.why_no_text({"scan": "incognito"}, "pdf")


def test_broken_office_files_have_none(tmp_path):
    (tmp_path / "x.docx").write_bytes(b"PK no")
    assert office_pictures.find(tmp_path / "x.docx", "x.docx") == [] == office_pictures.find(tmp_path / "x.docx", "x.txt")


def test_a_small_window_is_not_filled_with_pictures(conversation, seeing, monkeypatch):
    monkeypatch.setattr(gateway, "context_window_for", lambda *_a: 4096)
    message, *_ = ask(conversation, report(), "report.pdf", "Sum this up")
    assert not message.get("images")


# ── Who may not see ──────────────────────────────────────────────────────────
def test_with_the_mirror_on_the_words_go_and_the_pages_do_not(conversation, seeing):
    """And it is no error, as it is for a picture somebody attached: the words are what was asked about."""
    settings.set_many({"privacy.mirror_enabled": "on"})
    try:
        message, said, _ = ask(conversation, report(), "report.pdf", "Sum this up")
        assert not message.get("images") and "Revenue by month" in said and "as a picture" not in said
        page = {**message, "images": [{"mime": "image/jpeg", "data": "AA", "says": "Page 3"}]}       # switched on while it was being read
        gateway._refuse_pictures([page], seeing.base_url, seeing.model)
        seeing.is_local = True
        assert images.may_look(seeing, seeing.model, conversation)
    finally:
        settings.set_many({"privacy.mirror_enabled": "off"})


def test_a_model_that_reads_words_only_is_told(conversation, seeing):
    assert not images.may_look(Sees, "", None) or images.may_look(Sees, "claude-sonnet-5-5", None)
    message, *_ = ask(conversation, report(), "report.pdf", "Sum this up")
    blind = gateway._with_images(gateway._said_unseen([message]), False, "openai")[0]
    assert "images" not in blind and "were not sent: this model reads words only" in blind["content"]


# ── Later ────────────────────────────────────────────────────────────────────
def read(conversation, turn, **args) -> dict:
    return runtime.execute("read_asset", args, ToolContext(conversation_id=conversation, turn_id=turn))


def test_a_page_can_be_looked_at_later(conversation, seeing):
    _, _, turn = ask(conversation, report(), "report.pdf", "Sum this up")
    got = read(conversation, turn, asset_id="report.pdf", page=5)
    assert got["status"] == "success" and "page 5 of 6\nThe new bakery" in got["output"]
    assert [says for says, _ in got["pictures"]] == ["Page 5 of 6 of report.pdf"]
    assert "there is no page 9" in read(conversation, turn, asset_id="report.pdf", page=9)["output"]
    seeing.model = "llama-3.3-70b"
    seeing.base_url = "https://api.groq.com/openai/v1"
    got = read(conversation, turn, asset_id="report.pdf", page=5)
    assert got["status"] == "success" and "The new bakery" in got["output"] and not got["pictures"]


def test_a_page_of_a_file_read_before_pages_had_numbers(conversation, seeing):
    from primnox2.storage import db
    _, _, turn = ask(conversation, report(), "report.pdf", "Sum this up")
    with db.tx() as c:
        c.execute("UPDATE assets SET extracted_text = 'Revenue by month The new bakery' WHERE original_name = 'report.pdf'")
    assert "page 3 of 6\nRevenue by month\n" in read(conversation, turn, asset_id="report.pdf", page=3)["output"]


@pytest.mark.parametrize("page", [None, 2])
def test_a_locked_or_broken_file_is_still_called_that(conversation, seeing, page):
    from pypdf import PdfReader, PdfWriter
    locked, out = PdfWriter(clone_from=PdfReader(io.BytesIO(report()))), io.BytesIO()
    locked.encrypt("secret", algorithm="RC4-128")
    locked.write(out)
    for data, name, why in ((out.getvalue(), "locked.pdf", "locked with a password"), (b"%PDF-1.7 broken", "broken.pdf", "could not be opened")):
        _, _, turn = ask(conversation, data, name, "Read this")
        got = read(conversation, turn, asset_id=name, **({"page": page} if page else {}))
        assert got["status"] == "error" and why in got["output"], got


def test_slides_word_files_and_pictures_are_seen_again(conversation, seeing):
    _, _, turn = ask(conversation, deck(), "talk.pptx", "Look")
    got = read(conversation, turn, asset_id="talk.pptx", page=2)
    assert "Slide about ovens" in got["output"] and len(got["pictures"]) == 1 and "flour" not in got["output"]
    assert read(conversation, turn, asset_id="talk.pptx", page=8)["status"] == "error"
    _, _, turn = ask(conversation, word_file(), "plan.docx", "Look")
    got = read(conversation, turn, asset_id="plan.docx")
    assert "The bakery plan" in got["output"] and len(got["pictures"]) == 2
    _, _, turn = ask(conversation, photo("#C0392B").getvalue(), "sign.png", "What is this?")
    later = turns.create_turn(conversation, "And on the left?")["turn_id"]
    said = "\n".join(m["content"] for m in context.build(conversation, "And on the left?", turn_id=later).messages if m["role"] == "system")
    assert "Pictures the user sent earlier in this chat: sign.png." in said
    assert read(conversation, later, asset_id="sign.png")["pictures"][0][0] == "sign.png"


def test_a_whole_answer_that_looks_at_a_page(conversation, monkeypatch):
    provider = Sees('<tool name="read_asset">\n{"asset_id": "report.pdf", "page": 3}\n</tool>', "Revenue went up.")
    monkeypatch.setattr(gateway, "active_provider", lambda: (provider, provider.model))
    turn = run_turn(conversation, "What does the chart show?", asset_ids=(asset(report(), "report.pdf"),))
    assert wait_for_turn(turn) == "completed"
    asked, after = provider.got[0], provider.got[1]
    assert len(asked[-1]["images"]) == 2
    assert [p["says"] for p in after[-1]["images"]] == ["Page 3 of 6 of report.pdf"] and "Revenue by month" in after[-1]["content"]
    # Nothing of the picture is kept: not in the chat's events, nor anywhere else in the database.
    from primnox2.storage import db
    data = after[-1]["images"][0]["data"][200:260]
    assert not any(data in (r["payload"] or "") for r in db.connect().execute("SELECT payload FROM events"))
