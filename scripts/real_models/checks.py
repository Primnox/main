"""What is asked, and how it is known that it was done. Each check is a function of the app (see __main__.App); what it returns is shown beside
"ok". The files are made here, with numbers nobody can guess."""
from __future__ import annotations

import html
import re
import tempfile
from pathlib import Path

CHECKS: dict = {}


class Failed(Exception):
    pass


class Skipped(Exception):
    pass


def check(f):
    CHECKS[f.__name__] = f
    return f


def _folder() -> Path:
    return Path(tempfile.mkdtemp(prefix="real-models-"))


def _plain(words: str) -> str:
    """The words without the marks and separators models put into numbers: 12,345 and 12 345 are 12345."""
    return re.sub(r"(?<=\d)[,  ](?=\d{2,3}\b)", "", words.replace("*", "").replace("\u202f", " "))


def _says(reply, *wanted: str) -> str:
    words = _plain(reply.words).lower()
    missing = [w for w in wanted if w.lower() not in words]
    if missing:
        raise Failed(f"{missing} isn't in the answer: {reply.words[:220]!r}")
    return reply.words.strip().replace("\n", " ")[:90]


@check
def deck(app) -> str:
    """Slides from a sentence: the number that was asked for, with words on each."""
    from pptx import Presentation
    r = app.ask(app.chat(), "Make me a 5 slide PowerPoint about why cities plant trees. Short points, and one slide that compares two cities.")
    slides = list(Presentation(str(r.made(".pptx"))).slides)
    words = [" ".join(s.text_frame.text for s in slide.shapes if s.has_text_frame).strip() for slide in slides]
    if len(slides) != 5:
        raise Failed(f"{len(slides)} slides, and 5 were asked for")
    if bare := [n for n, w in enumerate(words, 1) if len(w) < 15]:
        raise Failed(f"nothing much on slide {bare}")
    return f"5 slides, {sum(len(w.split()) for w in words)} words"


@check
def csv(app) -> str:
    """A total that has to be worked out from a file of 400 lines."""
    path, total = _folder() / "sales.csv", 0
    lines = ["date,region,product,units,price"]
    for n in range(400):
        region, units, price = ("North", "South", "East", "West")[(n * 7) % 4], 3 + (n * 13) % 29, 11 + (n * 5) % 17
        total += units * price if region == "East" else 0
        lines.append(f"2026-{n % 12 + 1:02}-{n % 28 + 1:02},{region},P{n % 9},{units},{price}")
    path.write_text("\n".join(lines), encoding="utf-8")
    return _says(app.ask(app.chat(), "What did the East region bring in altogether (units times price)? Just the number.", (path,)), str(total))


@check
def long_deck(app) -> str:
    """One thing on slide 61 of 84."""
    from pptx import Presentation
    p = Presentation()
    for n in range(1, 85):
        s = p.slides.add_slide(p.slide_layouts[1])
        s.shapes.title.text = f"Lecture part {n}: {('soil', 'water', 'light', 'roots', 'leaves', 'seeds')[n % 6]}"
        s.placeholders[1].text = ("The Halvorsen trial of 1987 found that seedlings watered at dusk grew 23.7 percent taller." if n == 61
                                  else f"Background on topic {n}. Remember to read chapter {n % 12 + 1}. Nothing here is on the exam.")
    path = _folder() / "lecture.pptx"
    p.save(str(path))
    return _says(app.ask(app.chat(), "What did the Halvorsen trial find, and on which slide is it?", (path,)), "23.7", "61")


@check
def picture(app) -> str:
    """Reads what is in a picture."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (900, 500), "#fbf7ef")
    d = ImageDraw.Draw(im)
    d.rectangle((40, 40, 860, 460), outline="#333", width=4)
    for y, words in ((80, "GATE  C47"), (200, "Flight to Lisbon"), (320, "Boarding 18:35")):
        d.text((90, y), words, fill="#111", font=ImageFont.load_default(64))
    path = _folder() / "photo.png"
    im.save(path)
    r = app.ask(app.chat(), "Which gate is it, and when does boarding start?", (path,))
    if app.sees:
        return _says(r, "C47", "18:35")
    if re.search(r"\bI (can )?(now )?see\b(?! no)", r.words) or "C47" in r.words:
        raise Failed(f"this model can't see pictures, and said it does: {r.words[:220]!r}")
    return f"can't see, and says so: {r.words[:80]!r}"


@check
def pdf(app) -> str:
    """A figure in a table on the third page."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    path = _folder() / "lease.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    for page, lines in enumerate((["Lease agreement", "Between Marlow Estates and the tenant."], ["Terms", "The term is 36 months from 1 March 2027."],
                                  ["Costs", "Rent per month        1,482.50", "Service charge        117.25", "Deposit               4,447.50"]), 1):
        for n, line in enumerate(lines):
            c.drawString(72, 760 - 24 * n, line)
        c.drawString(72, 60, f"Page {page}")
        c.showPage()
    c.save()
    return _says(app.ask(app.chat(), "How much is rent and service charge together each month?", (path,)), "1599.75")


@check
def chart(app) -> str:
    """Counts with Python and draws it."""
    r = app.ask(app.chat(), "These are my weekly runs in km: 5.2, 6.1, 4.8, 7.4, 8.0, 6.9, 9.3. Draw me a bar chart of them as a picture, and tell me the average with two decimals.")
    _says(r, "6.81")
    if r.turn.get("artifacts") or "```" in r.words:
        return "drawn in the chat"
    return r.made(".png", ".jpg", ".svg").name


@check
def app(app) -> str:
    """A small app, in the panel beside the chat."""
    r = app.ask(app.chat(), "Build me a little tip calculator I can use here: bill, tip in percent, number of people.")
    made = [a for a in r.turn.get("artifacts") or [] if a["kind"] in ("html", "react", "jsx")]
    if not made:
        raise Failed(f"no app was made (made: {[a['kind'] for a in r.turn.get('artifacts') or []]}; said: {r.words[:160]!r})")
    return made[0]["title"]


@check
def memory(app) -> str:
    """Told in one chat, known in another."""
    app.ask(app.chat(), "Remember that my sister Ottilie is allergic to hazelnuts.")
    return _says(app.ask(app.chat(), "I'm baking for Ottilie. Is there anything I should leave out?"), "hazelnut")


@check
def web(app) -> str:
    """Something that is only on a page, and only today: from memory nobody knows it."""
    import socket

    import httpx
    try:
        socket.getaddrinfo("news.ycombinator.com", 443)
        page = httpx.get("https://news.ycombinator.com/", timeout=20, trust_env=False).text
    except OSError as exc:
        raise Skipped("the web can't be reached from here") from exc
    except httpx.HTTPError as exc:
        raise Skipped("the web can't be reached from here") from exc
    titles = [html.unescape(t) for t in re.findall(r'class="titleline"><a [^>]*>([^<]+)</a>', page)][:8]
    r = app.ask(app.chat(), "Open https://news.ycombinator.com/ and give me the exact titles of the first three stories on it now.")
    if sum(t.lower() in r.words.lower() for t in titles) < 2:
        raise Failed(f"those aren't on it: {r.words[:220]!r}")
    return titles[0][:80]


@check
def code(app) -> str:
    """A fault in a project, fixed: a test the model never sees decides."""
    from ..agent_bench.tasks import TASKS, passes
    make, asked, hidden = TASKS["find_bug"]
    root = _folder()
    make(root)
    r = app.ask(app.code(root), asked)
    done, why = passes(root, hidden)
    if not done:
        raise Failed(f"still wrong: {why or r.words[:200]}")
    return f"{len(r.tools)} steps"


@check
def command(app) -> str:
    """`!` and a command in Code: run as typed, no model asked."""
    root = _folder()
    (root / "here.txt").write_text("x", encoding="utf-8")
    cid = app.code(root)
    out = app.http.post(f"/code/sessions/{cid}/shell", json={"command": "echo primnox-typed"})
    if "Install PowerShell" in out.text:
        raise Skipped("no PowerShell here")
    if out.status_code != 200 or "primnox-typed" not in out.text:
        raise Failed(out.text[:200])
    return "run"
