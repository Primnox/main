"""Writes the files the v8 catalogue reads, into Documents/cua_scn/v8.

The v8 run first used fixtures made by hand on one machine. These are built
from the rubrics in make_v8.py, so every expected answer there (2 eggs and
250 ml milk, COA 58, Rs 45,500, the 9 pm guest rule, 82.33) is true of the
file it is checked against. Run with the backend venv: it needs python-pptx,
python-docx and reportlab from backend/requirements.txt.
"""
import ctypes
import os
from pathlib import Path


def _documents() -> Path:
    if os.name == "nt":
        buf = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf) == 0:  # CSIDL_PERSONAL
            return Path(buf.value)
    return Path.home() / "Documents"


V8 = _documents() / "cua_scn" / "v8"

RECIPE = """Banana pancakes (serves 2)

Ingredients
- 1 ripe banana
- 2 eggs
- 250 ml milk
- 150 g plain flour
- 1 tsp baking powder
- a pinch of salt
- butter for the pan

Method
1. Mash the banana, then whisk in the eggs and milk.
2. Stir in the flour, baking powder and salt until just combined.
3. Cook spoonfuls in a buttered pan, about 2 minutes a side.
"""

MARKS = """subject,mark
DBMS,88
OS,76
COA,58
DSA,91
CN,80
"""

UNIT3 = """Unit 3 - Deadlocks (OS revision notes)

1. Four necessary conditions (Coffman)
- Mutual exclusion: at least one resource is held in a non-shareable mode.
- Hold and wait: a process holds one resource while waiting for another.
- No preemption: a resource is released only voluntarily by its holder.
- Circular wait: a cycle of processes, each waiting on the next.

2. Prevention
Break at least one condition: request all resources at once (no hold and wait),
allow preemption, or impose a global ordering on resource types (no circular wait).

3. Avoidance - the banker's algorithm
Each process declares its maximum need. Before granting a request the system
checks that a safe sequence still exists using Available, Max, Allocation and
Need = Max - Allocation. If no safe sequence exists, the request waits.

4. Detection and recovery
Build a wait-for graph (single instances) or run a detection algorithm similar
to the banker's safety check. Recover by killing processes or preempting
resources, choosing victims by priority and cost.
"""

CLEAN = '''import pandas as pd

rows = [("Asha", 80), ("Ravi", 85), ("Meena", 82)]

df = pd.DataFrame(columns=["name", "mark"])
for name, mark in rows:
    df = df.append({"name": name, "mark": mark}, ignore_index=True)

print("class average:", round(df["mark"].mean(), 2))
'''


def _pptx(path: Path) -> None:
    from pptx import Presentation
    deck = Presentation()
    slides = [
        ("Transport layer: TCP vs UDP",
         ["TCP: connection-oriented, reliable, ordered byte stream",
          "UDP: connectionless datagrams, no delivery guarantee",
          "UDP suits DNS, streaming and games; TCP suits web and email"]),
        ("TCP three-way handshake",
         ["Client sends SYN with its initial sequence number",
          "Server replies SYN-ACK", "Client sends ACK; the connection is open"]),
        ("Flow and congestion control",
         ["Flow control: the receiver window stops a fast sender flooding a slow receiver",
          "Congestion control: slow start, congestion avoidance, fast retransmit",
          "cwnd grows until loss, then backs off"]),
    ]
    for title, bullets in slides:
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = title
        body = slide.placeholders[1].text_frame
        body.text = bullets[0]
        for b in bullets[1:]:
            body.add_paragraph().text = b
    deck.save(path)


def _docx(path: Path) -> None:
    from docx import Document
    doc = Document()
    doc.add_heading("Hostel rules - Block C", 1)
    for rule in [
        "Quiet hours are 10 pm to 6 am.",
        "Guests must sign in at the front desk and may stay only in the common room.",
        "Guests must leave the common room by 9 pm unless the warden has given written permission.",
        "Cooking appliances are not allowed in rooms.",
        "Report any damage to the warden within 24 hours.",
    ]:
        doc.add_paragraph(rule, style="List Number")
    doc.save(path)


def _pdf(path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    y = 800
    for line in [
        "KL University - Fee Receipt",
        "Receipt no: FR-2026-11-0417",
        "Date of payment: 14 Nov 2026",
        "",
        "Tuition fee            Rs 42,000",
        "Examination fee        Rs 3,500",
        "",
        "Total paid             Rs 45,500",
        "Mode: UPI",
    ]:
        c.drawString(72, y, line)
        y -= 20
    c.save()


def main() -> None:
    V8.mkdir(parents=True, exist_ok=True)
    (V8 / "recipe.txt").write_text(RECIPE, encoding="utf-8")
    (V8 / "marks.csv").write_text(MARKS, encoding="utf-8")
    (V8 / "unit3_notes.txt").write_text(UNIT3, encoding="utf-8")
    (V8 / "clean.py").write_text(CLEAN, encoding="utf-8")
    _pptx(V8 / "lecture.pptx")
    _docx(V8 / "hostel_rules.docx")
    _pdf(V8 / "fee_receipt.pdf")
    print("fixtures written to", V8)


if __name__ == "__main__":
    main()
