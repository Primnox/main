"""A document artifact as a Word file or a PowerPoint deck.

The artifact is Markdown. It is read into a short list of blocks (headings,
paragraphs, lists, tables, code, quotes) and each format draws those blocks its
own way:

  Word        built-in styles (Heading 1-3, List Bullet, List Number, Table
              Grid), so headings show in the navigation pane and a table of
              contents works, and bold, italic and code survive as runs.
  PowerPoint  the themed Deck the slide tools already use (sandbox/doc_themes):
              a title slide, then a slide per section, long lists split
              across slides, tables, code and quotes on their own layouts.

Only what Markdown says is carried over; nothing is invented to fill a slide.
"""
from __future__ import annotations

import io
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

FORMATS = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
BULLETS_PER_SLIDE = 6
ROWS_PER_SLIDE = 10


@dataclass
class Block:
    kind: str                     # heading | para | list | table | code | quote
    level: int = 0                # heading level
    text: str = ""
    items: list[str] = field(default_factory=list)
    ordered: bool = False
    rows: list[list[str]] = field(default_factory=list)
    language: str = ""


_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_BULLET = re.compile(r"^\s*[-*+]\s+(?:\[[ xX]\]\s+)?(.*)$")
_NUMBER = re.compile(r"^\s*\d+[.)]\s+(.*)$")
_FENCE = re.compile(r"^\s*(```|~~~)\s*([\w+-]*)")
_RULE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def parse(markdown: str) -> list[Block]:
    """Markdown as blocks. Forgiving: anything unrecognised is a paragraph."""
    lines = markdown.replace("\r\n", "\n").split("\n")
    blocks: list[Block] = []
    para: list[str] = []

    def flush() -> None:
        if para:
            blocks.append(Block("para", text=" ".join(s.strip() for s in para)))
            para.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or _RULE.match(line):
            flush()
            i += 1
            continue
        if fence := _FENCE.match(line):
            flush()
            body, i = [], i + 1
            while i < len(lines) and not lines[i].strip().startswith(fence.group(1)):
                body.append(lines[i])
                i += 1
            blocks.append(Block("code", text="\n".join(body), language=fence.group(2)))
            i += 1
            continue
        if head := _HEADING.match(line):
            flush()
            blocks.append(Block("heading", level=len(head.group(1)), text=head.group(2)))
            i += 1
            continue
        if "|" in line and i + 1 < len(lines) and _TABLE_SEP.match(lines[i + 1]):
            flush()
            rows = [_cells(line)]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_cells(lines[i]))
                i += 1
            blocks.append(Block("table", rows=rows))
            continue
        if line.lstrip().startswith(">"):
            flush()
            quote = []
            while i < len(lines) and lines[i].lstrip().startswith(">"):
                quote.append(lines[i].lstrip()[1:].strip())
                i += 1
            blocks.append(Block("quote", text=" ".join(q for q in quote if q)))
            continue
        bullet, number = _BULLET.match(line), _NUMBER.match(line)
        if bullet or number:
            flush()
            ordered, items = bool(number), []
            while i < len(lines):
                m = (_NUMBER if ordered else _BULLET).match(lines[i])
                if m:
                    items.append(m.group(1).strip())
                elif lines[i].startswith(("  ", "\t")) and lines[i].strip() and items:
                    items[-1] += " " + lines[i].strip()      # a wrapped item
                else:
                    break
                i += 1
            blocks.append(Block("list", items=items, ordered=ordered))
            continue
        para.append(line)
        i += 1
    flush()
    return blocks


# ── inline text ──────────────────────────────────────────────────────────────
_LINK = re.compile(r"!?\[([^\]]*)\]\(([^)\s]+)[^)]*\)")
# Underscore emphasis only at word edges, so snake_case_name stays as written.
_SPANS = re.compile(r"(\*\*[^*]+\*\*|(?<!\w)__[^_]+__(?!\w)|`[^`]+`|\*[^*\s][^*]*\*|(?<!\w)_[^_\s][^_]*_(?!\w))")


def _links(text: str) -> str:
    # "label (address)" when they differ, so the address is not lost on paper.
    return _LINK.sub(lambda m: m.group(1) if m.group(1) in ("", m.group(2)) or m.group(0).startswith("!")
                     else f"{m.group(1)} ({m.group(2)})", text)


def plain(text: str) -> str:
    """The words without Markdown's marks, for slides."""
    text = _links(text)
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)\*(?!\w)|(?<![\w_])_(?!\s)(.+?)_(?!\w)",
                  lambda m: m.group(1) or m.group(2), text)
    return text.replace("`", "")


def runs(text: str) -> list[tuple[str, str]]:
    """(style, text) pieces: '' plain, 'b' bold, 'i' italic, 'c' code."""
    out: list[tuple[str, str]] = []
    for piece in _SPANS.split(_links(text)):
        if not piece:
            continue
        if piece.startswith(("**", "__")) and len(piece) > 4:
            out.append(("b", piece[2:-2]))
        elif piece.startswith("`") and len(piece) > 2:
            out.append(("c", piece[1:-1]))
        elif piece[0] in "*_" and piece[-1] == piece[0] and len(piece) > 2:
            out.append(("i", piece[1:-1]))
        else:
            out.append(("", piece))
    return out


# ── Word ─────────────────────────────────────────────────────────────────────
def to_docx(title: str, markdown: str) -> bytes:
    import docx
    from docx.shared import Pt

    document = docx.Document()
    blocks = parse(markdown)
    # The document's own first heading is its title; otherwise the artifact's.
    if not (blocks and blocks[0].kind == "heading" and blocks[0].level == 1):
        document.add_heading(title, level=0)
    document.core_properties.title = title

    def write(paragraph, text: str) -> None:
        for style, piece in runs(text):
            run = paragraph.add_run(piece)
            run.bold = style == "b"
            run.italic = style == "i"
            if style == "c":
                run.font.name = "Consolas"
                run.font.size = Pt(10)

    for b in blocks:
        if b.kind == "heading":
            document.add_heading(plain(b.text), level=0 if b.level == 1 and b is blocks[0] else min(b.level, 4))
        elif b.kind == "para":
            write(document.add_paragraph(), b.text)
        elif b.kind == "list":
            for item in b.items:
                write(document.add_paragraph(style="List Number" if b.ordered else "List Bullet"), item)
        elif b.kind == "quote":
            write(document.add_paragraph(style="Intense Quote"), b.text)
        elif b.kind == "code":
            p = document.add_paragraph()
            run = p.add_run(b.text)
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
        elif b.kind == "table" and b.rows:
            width = max(len(r) for r in b.rows)
            table = document.add_table(rows=0, cols=width)
            table.style = "Table Grid"
            for n, row in enumerate(b.rows):
                cells = table.add_row().cells
                for c, value in enumerate(row + [""] * (width - len(row))):
                    para = cells[c].paragraphs[0]
                    write(para, value)
                    if n == 0:
                        for run in para.runs:
                            run.bold = True
    buf = io.BytesIO()
    document.save(buf)
    return buf.getvalue()


# ── PowerPoint ───────────────────────────────────────────────────────────────
def _sections(title: str, blocks: list[Block]) -> tuple[str, str, list[tuple[str, list[Block]]]]:
    """(deck title, subtitle, [(slide title, blocks)]). Each heading of the
    document's top level (or the next one down) starts a slide."""
    deck_title, subtitle = title, ""
    if blocks and blocks[0].kind == "heading":
        deck_title, blocks = plain(blocks[0].text), blocks[1:]
    if blocks and blocks[0].kind == "para":
        subtitle, blocks = plain(blocks[0].text)[:160], blocks[1:]
    levels = sorted({b.level for b in blocks if b.kind == "heading"})
    split_at = levels[0] if levels else 0
    sections: list[tuple[str, list[Block]]] = []
    for b in blocks:
        if b.kind == "heading" and b.level <= split_at:
            sections.append((plain(b.text), []))
        else:
            if not sections:
                sections.append((deck_title, []))
            sections[-1][1].append(b)
    return deck_title, subtitle, sections


def to_pptx(title: str, markdown: str, theme: str | None = None) -> bytes:
    from ..sandbox.doc_themes import Deck

    deck_title, subtitle, sections = _sections(title, parse(markdown))
    with tempfile.TemporaryDirectory() as tmp:
        target = str(Path(tmp) / "deck.pptx")
        d = Deck(target, theme=theme)
        d.hero(deck_title, subtitle or None)
        for heading, blocks in sections:
            points: list[str] = []

            def flush_points() -> None:
                for start in range(0, len(points), BULLETS_PER_SLIDE):
                    part = points[start:start + BULLETS_PER_SLIDE]
                    suffix = "" if start == 0 else " (continued)"
                    d.bullets(heading + suffix, part)
                points.clear()

            for b in blocks:
                if b.kind == "heading":
                    points.append(plain(b.text))
                elif b.kind == "para":
                    points.append(plain(b.text))
                elif b.kind == "list":
                    points.extend(plain(x) for x in b.items)
                elif b.kind == "table" and b.rows:
                    flush_points()
                    head, body = b.rows[0], b.rows[1:]
                    for start in range(0, max(len(body), 1), ROWS_PER_SLIDE):
                        d.table(heading, [[plain(c) for c in r] for r in [head] + body[start:start + ROWS_PER_SLIDE]])
                elif b.kind == "code" and b.text.strip():
                    flush_points()
                    d.code(heading, b.text, b.language or None)
                elif b.kind == "quote" and b.text:
                    flush_points()
                    d.quote(plain(b.text))
            if points or not blocks:
                flush_points() if points else d.bullets(heading, [])
        d.save()
        return Path(target).read_bytes()


def export(title: str, kind: str, content: str, fmt: str) -> bytes:
    if fmt not in FORMATS:
        raise ValueError("Export as docx or pptx.")
    if kind != "markdown":
        raise ValueError("Only documents can be exported to Word or PowerPoint.")
    return to_docx(title, content) if fmt == "docx" else to_pptx(title, content)
