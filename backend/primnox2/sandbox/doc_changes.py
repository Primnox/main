"""Changes inside a Word file or a PDF somebody already has, shipped INTO the sandbox as `primnox_change.py`.

Why it exists. Asked to change one number in a person's document, a model had two ways, and both lost their pictures
(2026-12-30). It read the words, which is all it is given of a file, and built a new document from them. Or it opened
the Word file and wrote `paragraph.text = ...`, which in python-docx throws away everything else in that paragraph, a
picture too. For a PDF there was no way at all: nothing here could change one.

So a file is changed where it stands. Only the letters that differ are taken out and set anew; pictures, drawings,
fonts, tables and layout aren't touched, because nothing goes near them.

    from primnox_change import Change
    c = Change('plan.pdf')                          # or plan.docx
    print(c.show())                                 # numbered lines, with [picture 1] where one is
    c.replace('4,000 euros', '5,000 euros')         # everywhere it stands
    c.write(7, 'A new wording for line 7.')
    c.picture(1, 'new-logo.png')                    # another picture in the same place
    print(c.save())

A change that can't be done is a ValueError that says why and what to do instead, never a page that looks broken.
"""
from __future__ import annotations

import bisect
import copy
import difflib
import html
import inspect
import io
import math
import os
import re
import types
import unicodedata
import zipfile

__all__ = ["Change", "pictures_from"]

# Letters that look alike and are typed for one another. One for one, so places in the text stay the same.
_ALIKE = str.maketrans({"\u00a0": " ", "\u202f": " ", "\u2009": " ", "\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"',
                        "\u2011": "-", "\u2010": "-", "\u2013": "-", "\u2212": "-"})
# A raised or lowered figure is shown as one (10⁴, H₂O), and found as it is typed.
_RAISED, _LOWERED = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹"), str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_LEVEL = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉", "0123456789" * 2)
_ALIKE.update(_LEVEL)
# Chinese and Japanese are written without spaces: each letter is a word, and a line can end after almost any of them.
_SOLO = "\u3000-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff00-\uffef"
_ALONE = re.compile(f"[{_SOLO}]")
# These and Thai, Lao, Burmese and Khmer: a word has the letters of others right beside it.
_NO_SPACES = re.compile(f"[{_SOLO}\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff]")
_WORDS = re.compile(rf"\s+|[{_SOLO}]|(?:(?![{_SOLO}])\w)+|[^\w\s]")
_NOT_FIRST = set("、。，．・：；？！）」』】〕》〉”’ーぁぃぅぇぉっゃゅょァィゥェォッャュョ々,.:;?!)]}%")
_NOT_LAST = set("「『（【〔《〈“‘([{")


def Change(filename: str):
    """The document to change: a .docx or a .pdf."""
    end = os.path.splitext(filename)[1].lower()
    if end == ".pdf":
        return PdfChange(filename)
    if end in (".docx", ".docm", ".dotx", ".dotm"):
        return WordChange(filename)
    raise ValueError(f"Change opens .docx and .pdf files, not {end or 'this'}. A deck is python-pptx, a workbook openpyxl.")


def pictures_from(filename: str, keep: bool = False) -> list[str]:
    """Every picture of a .docx or .pdf as a file, in the order of [picture 1], [picture 2] in show().

    For a new document made out of an old one: `r.picture(pictures_from('plan.pdf')[0], 'The site in May')`.
    They go to temp/, which the person doesn't see; `keep=True` gives them the pictures as files of their own."""
    stem = re.sub(r"[^\w-]+", "-", os.path.splitext(os.path.basename(filename))[0]).strip("-") or "document"
    folder = "." if keep else "temp"
    os.makedirs(folder, exist_ok=True)
    out = []
    for n, (data, end) in enumerate(Change(filename)._picture_files(), 1):
        path = f"{stem}-picture-{n}{end}" if keep else f"temp/{stem}-picture-{n}{end}"
        with open(path, "wb") as f:
            f.write(data)
        out.append(path)
    return out


def _find(text: str, old: str) -> "list[tuple[int, int]]":
    """Where `old` stands in `text`. A line's end counts as a space, and a word cut by one is still that word."""
    old = old.strip().translate(_ALIKE)
    if not old:
        return []
    parts = []
    for word in old.split():
        parts.append("(?:[-\u00ad]\n)?".join("-\n?" if ch == "-" else re.escape(ch) for ch in word))
    return [m.span() for m in re.finditer(r"\s+".join(parts), text.translate(_ALIKE))]


def _steps(a: "list[str]", b: "list[str]") -> list:
    """What to do to `a` to make it `b`. What is the same at both ends isn't looked at: one word changed in a paragraph of 2,000 took 14 s."""
    n = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    m = next((i for i, (x, y) in enumerate(zip(reversed(a[n:]), reversed(b[n:]))) if x != y), min(len(a), len(b)) - n)
    x, y = a[n:len(a) - m], b[n:len(b) - m]
    middle = difflib.SequenceMatcher(None, x, y, autojunk=len(x) * len(y) > 400_000).get_opcodes()
    ops = [("equal", 0, n, 0, n), *((op, i + n, j + n, k + n, l + n) for op, i, j, k, l in middle), ("equal", len(a) - m, len(a), len(b) - m, len(b))]
    return [op for op in ops if op[1] < op[2] or op[3] < op[4]]


def _goes_on(text: str, at: int) -> bool:
    """Whether a word goes on across this place."""
    if not 0 < at < len(text) or _NO_SPACES.match(text[at - 1]) or _NO_SPACES.match(text[at]):
        return False
    return all(ch.isalnum() or unicodedata.category(ch)[0] == "M" for ch in text[at - 1:at + 1])


def _places(text: str, old: str, whole: bool = True) -> "list[tuple[int, int]]":
    """Where `old` stands and is meant. "400 euros" is in 1,400 euros too, and "1 May" in 21 May: both were changed, and called done
    (2026-12-30). `whole`: not inside a longer word either."""
    def meant(start: int, end: int) -> bool:
        if (text[start].isdigit() and re.search(r"\d[.,'\u2019\u00a0\u202f]?\Z", text[:start])
                or text[end - 1].isdigit() and re.match(r"[.,'\u2019]?\d", text[end:])):
            return False
        return not whole or not (_goes_on(text, start) or _goes_on(text, end))
    return [span for span in _find(text, old) if meant(*span)]


def _swap(text: str, old: str, new: str, whole: bool = True) -> "tuple[str, int]":
    places = _places(text, old, whole)
    first, last = old[:1].isspace(), old[-1:].isspace()
    for start, end in reversed(places):
        put = new
        # "Mr. " to "Dr. ": the space is in both, and stood there twice.
        if first and put[:1] == " ":
            put = put.lstrip(" ")
        elif first and text[start - 1:start].isspace():
            start -= 1
        if last and put[-1:] == " ":
            put = put.rstrip(" ")
        elif last and text[end:end + 1].isspace():
            end += 1
        text = text[:start] + put + text[end:]
    return text, len(places)


def _ready(path: str):
    """A picture as a document takes it: the right way up, for a phone only writes down how it was held, and in a kind that is known."""
    from PIL import Image, ImageOps

    if not os.path.isfile(path):
        raise ValueError(f"There is no picture {path!r}.")
    try:
        with Image.open(path) as image:
            kind = image.format
            if kind in ("PNG", "JPEG", "GIF") and image.getexif().get(274, 1) == 1:
                return path
            image = ImageOps.exif_transpose(image)
            out = io.BytesIO()
            if kind == "JPEG":
                image.save(out, "JPEG", quality=93)
            else:
                (image if image.mode in ("1", "L", "LA", "P", "RGB", "RGBA") else image.convert("RGB")).save(out, "PNG")
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path} isn't a picture that can be put in a document. Use a PNG or a JPG.") from exc
    out.seek(0)
    return out


def _not_there(name: str, old: str, texts: "list[tuple[int, str]]") -> ValueError:
    """Says what is there instead: a model that is only told "not found" tries the same again."""
    words = set(re.findall(r"\w+", old.lower()))
    near = sorted(((len(words & set(re.findall(r"\w+", t.lower()))), n, t) for n, t in texts), key=lambda x: (-x[0], x[1]))
    close = [f"  {n}: {' '.join(t.split())[:160]}" for score, n, t in near[:3] if score]
    return ValueError(f"{old!r} isn't in {name} in one piece. "
                      + ("The closest lines:\n" + "\n".join(close) + "\nCopy the words exactly, one line at a time, or use write(number, text)."
                         if close else "Look at print(c.show()) for what it says."))


_ADDRESS = re.compile(r"(?:https?://)?[\w-]+(?:\.[\w-]+)+(?:[/?#:]\S*)?|[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _leads_to(target: str, was: str, now: str) -> str:
    """Where a link goes once its words have changed. Where they were its address, that is the new one: a leaflet said
    www.yukon.ca, and a click still opened the old site (2026-12-30). Any other link goes where it went."""
    bare = lambda x: re.sub(r"^(?:https?://|mailto:)", "", x.strip()).rstrip("/").lower()          # noqa: E731
    now = now.strip()
    if bare(target) != bare(was) or bare(now) == bare(was) or not _ADDRESS.fullmatch(now):
        return target
    if "@" in now.split("/")[0]:
        return "mailto:" + now
    if re.match(r"https?://", now):
        return now
    return (re.match(r"https?://|", target).group() or "https://") + now


class _Shared:
    """What both kinds do the same way. `lines` is [[number, text, the thing itself], ...]."""

    filename: str
    lines: list

    def show(self, find: str = "", start: int = 1, most: int = 150) -> str:
        """The document as numbered lines. `find` shows only those with a word in them."""
        rows = [self._row(line) for line in self.lines
                if line[0] >= start and (not find or find.lower().translate(_ALIKE) in line[1].lower().translate(_ALIKE))]
        more = f"\n… {len(rows) - most} more. Go on with show(start={rows[most].split()[0]})." if len(rows) > most else ""
        return "\n".join(rows[:most]) + more if rows else ("No line has that in it." if find else "There is no text in it that can be changed.")

    def _line(self, which: "int | str") -> list:
        if isinstance(which, str) and not which.strip().isdigit():
            hits = [line for line in self.lines if _find(line[1], which)]
            if not hits:
                raise _not_there(self.filename, which, [(n, t) for n, t, *_ in self.lines])
            return hits[0]
        number = int(which)
        for line in self.lines:
            if line[0] == number:
                return line
        raise ValueError(f"There is no line {number}. print(c.show()) has the numbers.")

    def _count(self, number: int, have: int) -> int:
        if not 1 <= int(number) <= have:
            raise ValueError(f"There is no picture {number}: {self.filename} has {have or 'none'}.")
        return int(number) - 1

    def _spelled(self, old: str) -> bool:
        """Whether to replace `old` only as a word of its own: where it is one anywhere. In longer words it stays, and that is said."""
        texts = [line[1] for line in self.lines] + self._other_texts()
        whole = any(_places(t, old) for t in texts)
        if not whole and not any(_places(t, old, False) for t in texts):
            raise _not_there(self.filename, old, [(n, t) for n, t, *_ in self.lines])
        if whole:
            for t in texts:
                for start, end in set(_find(t, old)) - set(_places(t, old)):
                    around = re.search(r"\S*\Z", t[:start]).group() + t[start:end] + re.match(r"\S*", t[end:]).group()
                    self._inside.setdefault(old, []).append(" ".join(around.split()).strip(".,;:!?()"))
        return whole

    def _other_texts(self) -> "list[str]":
        return []

    # What was done since it was opened: how many changes, the lines they were in, and the letters taken out on purpose.
    changes, saved = 0, False

    def _begin(self) -> None:
        self.changes, self._touched, self._taken, self._was = 0, [], 0, self._letters()
        self._inside: dict = {}

    def _letters(self) -> int:
        return sum(self._weight(line[1]) for line in self.lines)

    @staticmethod
    def _weight(text: str) -> int:
        """A Chinese or Japanese sign says as much as three letters: a contract put into Chinese was "most of the words gone"."""
        return len("".join(text.split())) + 2 * len(_ALONE.findall(text))

    def _changed(self, line=None, times: int = 1) -> None:
        self.changes += times
        if line is not None and not any(line is t for t in self._touched):
            self._touched.append(line)

    def _check(self, target: str) -> None:
        """Before anything is written: is this what was meant? Each of these was saved, and called done, by a small model
        (2026-12-30): a PDF "converted to Word" with nothing changed in it, and a translation that wrote one letter a line."""
        here, there = (os.path.splitext(n)[1].lower() for n in (self.filename, target))
        if here != there:
            raise ValueError(f"Change saves a {here} as a {here}. For another kind of file make a new one with Report or Doc from primnox_docs, "
                             f"with the words of c.show() and the pictures of primnox_change.pictures_from('{self.filename}').")
        if not self.changes and not self.saved:
            raise ValueError(f"Nothing was changed in {self.filename}, so nothing was saved. To make another kind of file out of it, "
                             "PDF to Word for one, make a new one with Report or Doc from primnox_docs and its pictures from pictures_from.")
        meant = self._was - self._taken
        if meant >= 100 and self._letters() < meant * 0.3:
            raise ValueError(f"Most of the words of {self.filename} would be gone, so nothing was saved. It would say:\n{self._now()}\n"
                             "show() is one text, not a list: look at it in one run, and in the next call c.write(number, 'the whole new line') "
                             "for each line. What should really go is taken out with c.remove(number).")

    def _now(self) -> str:
        rows = [f"  {n}  {' '.join(t.split())[:140]}" for n, t, *_ in self._touched[:12]]
        return "\n".join(rows + ([f"  … and {len(self._touched) - 12} more lines"] if len(self._touched) > 12 else []))

    def _said(self, target: str, before: int, after: int, more: str = "") -> str:
        kept = "" if not before and not after else f", pictures: {after} (it had {before})"
        now = f"\nChanged lines now say:\n{self._now()}" if self._touched else ""
        left = "".join(f"\nLeft as they are, {old!r} is only a part of them: {', '.join(dict.fromkeys(words[:12]))}. Change them by name if they are meant."
                       for old, words in self._inside.items())
        return f"{target}: {self.changes} change{'' if self.changes == 1 else 's'}{kept}{more}{left}{now}"


# ── Word ─────────────────────────────────────────────────────────────────────
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_WP = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
_XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
_V, _O = "{urn:schemas-microsoft-com:vml}", "{urn:schemas-microsoft-com:office:office}"
_W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
_PIECES = (f"{_W}t", f"{_W}tab", f"{_W}br", f"{_W}noBreakHyphen")


def _open_word(filename: str):
    """The document, also one with macros or a template, and one whose list of parts names something that isn't there."""
    from docx.opc.part import PartFactory
    from docx.package import Package
    from docx.parts.document import DocumentPart

    for kind in ("vnd.ms-word.document.macroEnabled", "vnd.ms-word.template.macroEnabledTemplate",
                 "vnd.openxmlformats-officedocument.wordprocessingml.template"):
        PartFactory.part_type_for[f"application/{kind}.main+xml"] = DocumentPart
    if not os.path.isfile(filename):
        raise ValueError(f"There is no file {filename!r} here.")
    if not zipfile.is_zipfile(filename):
        with open(filename, "rb") as f:
            old = f.read(4) == b"\xd0\xcf\x11\xe0"
        raise ValueError(f"{filename} can't be opened: it is " + ("an older Word file (.doc) under a new name, or locked with a password. "
                         "Ask the person to save it in Word as .docx, without a password." if old else "damaged, or no Word file. Ask for it again."))
    try:
        return Package.open(filename).main_document_part.document
    except Exception as exc:  # noqa: BLE001 - said in words below
        try:
            return Package.open(_mended(filename)).main_document_part.document
        except Exception:  # noqa: BLE001
            with zipfile.ZipFile(filename) as z:
                strict = any(b"purl.oclc.org/ooxml" in z.read(n) for n in z.namelist() if n.endswith("document.xml"))
            raise ValueError(f"{filename} can't be opened" + (": it was saved as \"Strict Open XML\". Ask the person to save it in Word as an "
                             "ordinary Word document." if strict else f" ({type(exc).__name__}). Ask the person to open it in Word and save it again.")) from exc


def _mended(filename: str) -> io.BytesIO:
    """A copy in which a link to nowhere, "NULL" or "#top" as some programs write it, isn't taken for a part of the file."""
    out = io.BytesIO()
    with zipfile.ZipFile(filename) as old, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new:
        for item in old.infolist():
            data = old.read(item)
            if item.filename.endswith(".rels"):
                data = re.sub(rb'<Relationship\b(?![^>]*TargetMode)([^>]*Target="(?:[^"]*NULL|#[^"]*)")', rb'<Relationship TargetMode="External"\1', data)
            new.writestr(item, data)
    out.seek(0)
    return out


class _Field:
    """Something Word works out by itself: a page number, a date, the number of a figure, or where a link goes."""
    # Their words are ordinary ones, typed or taken from the text.
    ORDINARY = {"HYPERLINK", "TOC", "TOA", "INDEX", "BIBLIOGRAPHY", "FORMTEXT", "FORMDROPDOWN", "INCLUDETEXT", "QUOTE"}

    def __init__(self, simple=None) -> None:
        self.simple, self.marks, self.codes, self.shows = simple, [], [], simple is not None
        self.first = simple                 # filled in once its end is read
        self.last = simple

    @property
    def code(self) -> str:
        return self.simple.get(f"{_W}instr") or "" if self.simple is not None else "".join(e.text or "" for e in self.codes)

    @property
    def kind(self) -> str:
        return (self.code.split() or [""])[0].upper()


class WordChange(_Shared):
    def __init__(self, filename: str) -> None:
        from docx.oxml import parse_xml

        self.filename = filename
        self.document = _open_word(filename)
        self._olds: list = []
        self._notes = [(rel.target_part, parse_xml(rel.target_part.blob)) for rel in self.document.part.rels.values()
                       if not rel.is_external and rel.reltype.endswith(("/footnotes", "/endnotes"))]
        self._read()
        self._begin()
        self._had = len(self.pictures)

    def _parts(self):
        """The body, then the headers and footers, each once, then the notes."""
        yield self.document.part, self.document.element.body
        seen = set()
        for section in self.document.sections:
            for part in (section.header, section.footer, section.first_page_header, section.first_page_footer,
                         section.even_page_header, section.even_page_footer):
                if not part.is_linked_to_previous and part.part.partname not in seen:
                    seen.add(part.part.partname)
                    yield part.part, part._element
        yield from self._notes

    def _read(self) -> None:
        self.lines, self.pictures = [], []
        self._fields: dict = {}             # each piece of text that a field shows, and the field
        for part, root in self._parts():
            self._find_fields(root)
            for p in root.iter(f"{_W}p"):
                # A text box is written twice, the second time for old versions of Word.
                if any(a.tag == f"{_MC}Fallback" for a in p.iterancestors()):
                    continue
                # The second is how Word placed a picture until 2007.
                found = [b for b in p.iter(f"{_A}blip", f"{_V}imagedata") if self._rid(b) and self._own(p, b)]
                first = len(self.pictures) + 1
                self.pictures += [(part, b) for b in found]
                text = "".join(self._char(e) for e in self._texts(p))
                if text.strip() or found:
                    self.lines.append([len(self.lines) + 1, text, p, range(first, first + len(found))])

    @staticmethod
    def _rid(picture) -> str:
        return picture.get(f"{_R}embed") or picture.get(f"{_R}link") or picture.get(f"{_R}id") or ""

    def _find_fields(self, root) -> None:
        open_: list = []
        for e in root.iter(f"{_W}fldChar", f"{_W}instrText", f"{_W}fldSimple", *_PIECES):
            if e.tag == f"{_W}fldSimple":
                field = _Field(e)
                self._fields.update({t: field for t in e.iter(*_PIECES)})
            elif e.tag == f"{_W}fldChar":
                kind = e.get(f"{_W}fldCharType")
                if kind == "begin":
                    open_.append(_Field())
                    open_[-1].first = e.getparent()
                if open_:
                    open_[-1].marks.append(e)
                    open_[-1].shows |= kind == "separate"
                    if kind == "end":
                        open_.pop().last = e.getparent()
            elif e.tag == f"{_W}instrText":
                if open_:
                    open_[-1].marks.append(e)
                    open_[-1].codes.append(e)
            elif open_ and open_[-1].shows and e not in self._fields:
                self._fields[e] = open_[-1]

    def _worked_out(self, e) -> "_Field | None":
        field = self._fields.get(e)
        return field if field is not None and field.kind not in _Field.ORDINARY and field.last is not None else None

    def _unlink(self, field: _Field) -> None:
        """What the field shows becomes ordinary words: written over, a date was today's again when the file was opened."""
        if field.simple is not None:
            for child in list(field.simple):
                field.simple.addprevious(child)
            field.simple.getparent().remove(field.simple)
        for mark in field.marks:
            run = mark.getparent()
            run.remove(mark)
            if all(c.tag == f"{_W}rPr" for c in run) and run.getparent() is not None:
                run.getparent().remove(run)
        self._fields = {e: f for e, f in self._fields.items() if f is not field}

    @staticmethod
    def _is_text(e) -> bool:
        # The end of a page is no part of the words. As one it was written over, and two pages were one.
        return e.getparent().tag == f"{_W}r" and not (e.tag == f"{_W}br" and e.get(f"{_W}type") in ("page", "column"))

    @staticmethod
    def _own(p, element) -> bool:
        """Whether `element` belongs to paragraph `p` and not to one in a text box inside it."""
        for a in element.iterancestors():
            if a.tag == f"{_W}p":
                return a is p
            if a.tag == f"{_MC}Fallback":
                return False
        return False

    def _texts(self, p) -> list:
        return [e for e in p.iter(*_PIECES) if self._is_text(e) and self._own(p, e)]

    @staticmethod
    def _char(e) -> str:
        return (e.text or "") if e.tag == f"{_W}t" else {"tab": "\t", "br": "\n"}.get(e.tag[len(_W):], "-")

    def _row(self, line) -> str:
        n, text, p, pictures = line
        style = p.find(f"{_W}pPr/{_W}pStyle")
        kind = style.get(f"{_W}val") if style is not None else ""
        if any(a.tag == f"{_W}tc" for a in p.iterancestors()):
            kind = "in a table"
        if any(a.tag in (f"{_W}footnote", f"{_W}endnote") for a in p.iterancestors()):
            kind = "in a footnote"
        return f"{n}  " + " ".join([*(f"[picture {i}]" for i in pictures), text.replace("\n", " / ")]).strip() + (f"   ({kind})" if kind else "")

    def _set(self, line, new: str, times: int = 1) -> None:
        """Make the paragraph say `new`, touching only the letters that differ, so the rest keeps its bold and its links."""
        p, old = line[2], line[1]
        if new == old:
            return
        # The older copy of a text box says the same, and some programs show that one.
        for twin in self._fallbacks(p, old):
            self._write_into(twin, old, new)
        links = [(a, self._said_in(a)) for a in p.iter(f"{_W}hyperlink") if a.get(f"{_R}id")]
        fields = {id(f): f for e in self._direct(p) if (f := self._fields.get(e)) is not None and f.kind == "HYPERLINK"}
        shown = [(f, self._shown_by(f)) for f in fields.values()]
        boxes = [(b, self._said_in(b)) for b in (*p.iterancestors(f"{_W}sdt"), *p.iter(f"{_W}sdt"))]
        self._write_into(p, old, new)
        for link, was in links:
            if self._no_address(was, self._said_in(link)):
                look = self._plain_look(p, link)
                for run in list(link):
                    if run.tag == f"{_W}r":
                        for e in run.findall(f"{_W}rPr"):
                            run.remove(e)
                        if look is not None:
                            run.insert(0, copy.deepcopy(look))
                    link.addprevious(run)
                link.getparent().remove(link)
            else:
                self._point(link, was)
        for field, was in shown:
            if self._no_address(was, self._shown_by(field)):
                self._unlink(field)
            else:
                self._point_field(field, was)
        for box, was in boxes:
            if self._said_in(box) != was:
                self._filled(box)
        if _RTL.search(new) and not _RTL.search(old):
            self._right_to_left(p)
        line[1] = new
        self._changed(line, times)

    @staticmethod
    def _said_in(link) -> str:
        return "".join(t.text or "" for t in link.iter(f"{_W}t"))

    @staticmethod
    def _no_address(was: str, now: str) -> bool:
        """An address was written over with ordinary words: "Please ring us" isn't to open the old site."""
        return bool(_ADDRESS.fullmatch(was.strip()) and now.strip() and not _ADDRESS.search(now))

    def _shown_by(self, field: _Field) -> str:
        return "".join(self._char(e) for e, f in self._fields.items() if f is field and e.getparent() is not None)

    def _part_of(self, element):
        return next(part for part, root in self._parts() if any(a is root for a in element.iterancestors()))

    def _point(self, link, was: str) -> None:
        part = self._part_of(link)
        old = part.rels[link.get(f"{_R}id")]
        if old.is_external and (new := _leads_to(old.target_ref, was, self._said_in(link))) != old.target_ref:
            link.set(f"{_R}id", part.relate_to(new, old.reltype, is_external=True))

    def _point_field(self, field: _Field, was: str) -> None:
        """The same for a link that is written as a field: HYPERLINK "https://…"."""
        if (goes := re.search(r'HYPERLINK\s+"([^"]+)"', field.code)) and (new := _leads_to(goes[1], was, self._shown_by(field))) != goes[1]:
            code = field.code.replace(goes[1], new)
            if field.simple is not None:
                field.simple.set(f"{_W}instr", code)
            else:
                for e in field.codes:
                    e.text = ""
                field.codes[0].text = code
                field.codes[0].set(_XML_SPACE, "preserve")

    @staticmethod
    def _filled(box) -> None:
        """A field to fill in, now that it is. Tied to the title in the file's properties, it said the old title again when Word opened it."""
        about = box.find(f"{_W}sdtPr")
        if about is None:
            return
        for e in list(about):
            name = e.tag.rsplit("}", 1)[-1]
            if name == "showingPlcHdr":
                for style in list(box.iter(f"{_W}rStyle")):
                    if style.get(f"{_W}val") == "PlaceholderText":
                        style.getparent().remove(style)
            if name in ("dataBinding", "showingPlcHdr"):
                about.remove(e)
            elif name == "date":
                e.attrib.pop(f"{_W}fullDate", None)
            elif name == "checkbox" and (on := e.find(f"{_W14}checked")) is not None:
                sign = e.find(f"{_W14}checkedState")
                ticked = chr(int(sign.get(f"{_W14}val"), 16)) if sign is not None else "\u2612"
                on.set(f"{_W14}val", "1" if ticked in WordChange._said_in(box) else "0")

    _BEHIND_BIDI = ("adjustRightInd", "snapToGrid", "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
                    "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange")

    def _right_to_left(self, p) -> None:
        """Arabic or Hebrew in place of words that ran the other way: without this it stands at the left, its full stop on the wrong side."""
        shape = p.find(f"{_W}pPr")
        if shape is None:
            shape = p.makeelement(f"{_W}pPr", {})
            p.insert(0, shape)
        if shape.find(f"{_W}bidi") is None:
            mark = shape.makeelement(f"{_W}bidi", {})
            behind = next((e for e in shape if e.tag[len(_W):] in self._BEHIND_BIDI), None)
            behind.addprevious(mark) if behind is not None else shape.append(mark)
        for t in self._direct(p):
            if t.tag == f"{_W}t" and _RTL.search(t.text or ""):
                run = t.getparent()
                look = run.find(f"{_W}rPr")
                if look is None:
                    look = run.makeelement(f"{_W}rPr", {})
                    run.insert(0, look)
                if look.find(f"{_W}rtl") is None:
                    mark = look.makeelement(f"{_W}rtl", {})
                    behind = next((e for e in look if e.tag[len(_W):] in ("cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath")), None)
                    behind.addprevious(mark) if behind is not None else look.append(mark)

    def _fallbacks(self, p, old: str) -> list:
        choice = next((a for a in p.iterancestors() if a.tag == f"{_MC}Choice"), None)
        fallback = choice.getparent().find(f"{_MC}Fallback") if choice is not None else None
        return [q for q in fallback.iter(f"{_W}p") if "".join(self._char(e) for e in self._direct(q)) == old][:1] if fallback is not None else []

    @staticmethod
    def _direct(p) -> list:
        return [e for e in p.iter(*_PIECES)
                if WordChange._is_text(e) and next(a for a in e.iterancestors() if a.tag == f"{_W}p") is p]

    def _write_into(self, p, old: str, new: str) -> None:
        for nodes, was, now, near in self._around_fields(self._direct(p), old, new):
            self._write_piece(p, nodes, was, now, near)

    def _around_fields(self, nodes: list, old: str, new: str) -> list:
        """What to write, in pieces between the numbers Word works out: [(its nodes, was, now, what it stands beside)]. "Page 1" put
        into German said "Seite 11": the new 1 was written before the field that shows the page. One whose words aren't in the new
        line any more is made ordinary text."""
        pieces, at, start, done = [], 0, 0, 0
        free: list = []
        behind = None
        groups: list = []
        for e in nodes:
            field = self._worked_out(e)
            if groups and groups[-1][0] is field:
                groups[-1][1].append(e)
            else:
                groups.append((field, [e]))
        for field, here in groups:
            said = "".join(self._char(e) for e in here)
            if field is not None and said.strip():
                spots = [m.start() for m in re.finditer(re.escape(said), new) if (m.start(), m.end()) in _places(new, said)]
                before = len([1 for s, _ in _places(old, said) if s < at])
                spots = [s for s in spots[min(before, max(0, len(spots) - 1)):] if s >= done]
                if spots:
                    pieces.append((free, old[start:at], new[done:spots[0]], (behind, field.first)))
                    free, behind = [], field.last
                    start, done = at + len(said), spots[0] + len(said)
                    at += len(said)
                    continue
                self._unlink(field)
            elif field is not None:
                at += len(said)
                start = at
                continue
            free += here
            at += len(said)
        return pieces + [(free, old[start:], new[done:], (behind, None))]

    @staticmethod
    def _link_of(e):
        return next((a for a in e.iterancestors() if a.tag in (f"{_W}hyperlink", f"{_W}p")), None) if e is not None else None

    def _write_piece(self, p, nodes: list, old: str, new: str, near: tuple) -> None:
        if old == new:
            return
        home: list = []                      # for each letter: (the element it is in, its place there)
        for e in nodes:
            home += [(e, i) for i in range(len(self._char(e)))]
        a, b = _WORDS.findall(old), _WORDS.findall(new)
        ops = _steps(a, b)
        same = sum(len(a[i]) for op, i1, i2, _, _ in ops if op == "equal" for i in range(i1, i2) if a[i].strip())
        if old.strip() and same < 0.3 * len(old.replace(" ", "")):
            ops = [("replace", 0, len(a), 0, len(b))]           # another sentence: one look for all of it, not scraps of bold
        at = [0]
        for word in a:
            at.append(at[-1] + len(word))
        letters: dict = {id(e): list(self._char(e)) for e in nodes if e.tag == f"{_W}t"}
        gone: list = []
        for op, i1, i2, j1, j2 in reversed(ops):
            if op == "equal":
                continue
            start, end, words = at[i1], at[i2], "".join(b[j1:j2])
            whole = start == 0 and end == len(old)
            # Where the new words go: into the run they replace, or behind the letter before them.
            linked = lambda e: (link := self._link_of(e)) is not None and link.tag == f"{_W}hyperlink"          # noqa: E731
            here = [h for h in home[start:end] if h[0].tag == f"{_W}t"]
            # Not into a link while there is ordinary text: a new sentence became a link to the old site.
            spot = next((h for h in here if not linked(h[0])), here[0] if here else None)
            if whole and spot is not None:
                spot = (max((e for e in nodes if e.tag == f"{_W}t"), key=lambda e: (not linked(e) and bool(e.text), len(e.text or ""))), 0)
            for e, i in home[start:end]:
                if e.tag == f"{_W}t":
                    letters[id(e)][i] = ""
                else:
                    gone.append(e)
            if not words:
                continue
            last = spot[0] if spot is not None else home[start - 1][0] if start else None
            if last is not None and linked(last) and (end == len(home) or self._link_of(home[end][0]) is not self._link_of(last)):
                # Only an address goes on in its link; what comes behind it is ordinary text: "www.old.com or call 020 …" was all a link.
                link = self._link_of(last)
                stays = re.match(r"\S*", words).group() if _ADDRESS.fullmatch(self._said_in(link).strip()) or start == end else words
                if len(stays) < len(words):
                    self._run(p, words[len(stays):], self._plain_look(p, link), after=link)
                    words = stays
                    if not words:
                        continue
            if spot is not None:
                letters[id(spot[0])][spot[1]] = words + letters[id(spot[0])][spot[1]]
                continue
            before = next((h for h in reversed(home[:start]) if h[0].tag == f"{_W}t"), None)
            after = next((h for h in home[end:] if h[0].tag == f"{_W}t"), None)
            if before is not None:
                letters[id(before[0])][before[1]] += words
            elif after is not None:
                letters[id(after[0])][after[1]] = words + letters[id(after[0])][after[1]]
            else:
                beside = (near[0] if near[0] is not None else near[1])
                look = beside.find(f"{_W}rPr") if beside is not None else None
                self._run(p, words, look, after=near[0], before=near[1])
        for e in nodes:
            if e.tag == f"{_W}t":
                self._fill(e, "".join(letters[id(e)]))
        for e in gone:
            e.getparent().remove(e)

    @staticmethod
    def _fill(e, text: str) -> None:
        """Put `text` into a w:t; a line's end or a tab in it becomes one in Word."""
        first, *rest = re.split(r"([\n\t])", re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]", "", text))
        e.text = first
        e.set(_XML_SPACE, "preserve")
        for mark, piece in zip(rest[::2], rest[1::2]):
            br = e.makeelement(f"{_W}tab" if mark == "\t" else f"{_W}br", {})
            t = e.makeelement(f"{_W}t", {_XML_SPACE: "preserve"})
            t.text = piece
            e.addnext(br)
            br.addnext(t)
            e = t

    def _run(self, p, text: str, like=None, after=None, before=None):
        r = p.makeelement(f"{_W}r", {})
        if like is not None:
            r.append(copy.deepcopy(like))
        t = p.makeelement(f"{_W}t", {})
        r.append(t)
        if after is not None:
            after.addnext(r)
        elif before is not None:
            before.addprevious(r)
        else:
            p.append(r)
        self._fill(t, text)
        return r

    def _plain_look(self, p, link):
        """How the text beside a link looks."""
        runs = [r for r in p.iter(f"{_W}r") if self._link_of(r) is p and r.find(f"{_W}t") is not None]
        if runs:
            return runs[-1].find(f"{_W}rPr")
        look = copy.deepcopy(next((r.find(f"{_W}rPr") for r in link.iter(f"{_W}r")), None))
        for e in list(look) if look is not None else []:
            if e.tag in (f"{_W}rStyle", f"{_W}color", f"{_W}u"):
                look.remove(e)
        return look

    def _marks(self) -> list:
        """Watermarks: a word across the page is the property of a drawing, not text."""
        return [e for _, root in self._parts() for e in root.iter(f"{_V}textpath") if e.get("string")]

    def _other_texts(self) -> "list[str]":
        return [e.get("string") for e in self._marks()]

    def replace(self, old: str, new: str) -> "WordChange":
        """`old` becomes `new` everywhere, in tables, headers, footnotes and text boxes too."""
        whole = self._spelled(old)
        for line in self.lines:
            text, n = _swap(line[1], old, new, whole)
            if n:
                self._set(line, text, n)
        for mark in self._marks():
            text, n = _swap(mark.get("string"), old, new, whole)
            if n:
                mark.set("string", text)
                self._changed(times=n)
        self._olds.append((old, whole))
        return self

    def write(self, line: "int | str", text: str) -> "WordChange":
        """A whole line says `text` now. Its look, and a picture in it, stay."""
        found, text = self._line(line), str(text)
        # show() has " / " where a line ends inside the paragraph, as in an address.
        if "\n" in found[1] and "\n" not in text and " / " not in found[1]:
            text = text.replace(" / ", "\n")
        # A line of the contents: the page number stands behind a tab, and a model writes a space or dots there.
        if (page := re.search(r"\t(\d+)\s*\Z", found[1])) and "\t" not in text:
            text = re.sub(rf"[\s.\u2026]+{page[1]}\s*\Z", f"\t{page[1]}", text)
        self._set(found, text)
        return self

    def remove(self, line: "int | str") -> "WordChange":
        """Take a whole line out, with a picture that is in it."""
        found = self._line(line)
        p = found[2]
        # The others keep their numbers: after remove(1), picture(2) took the third.
        self.pictures = [None if had and any(a is p for a in had[1].iterancestors()) else had for had in self.pictures]
        for q in [*self._fallbacks(p, found[1]), p]:
            self._take_out(q)
        self.lines.remove(found)
        self._touched = [t for t in self._touched if t is not found]
        self._taken += self._weight(found[1])
        self._changed()
        return self

    def _space(self, element) -> "tuple[int, int]":
        """How wide and how high a picture can be there: the page inside its margins, or the cell of a table."""
        inch = 914_400
        section = next(iter(self.document.sections), None)
        wide, high, *edges = (getattr(section, name, None) for name in ("page_width", "page_height", "left_margin", "right_margin", "top_margin", "bottom_margin"))
        left, right, top, bottom = (inch if e is None else abs(e) for e in edges)
        wide, high = (wide or int(8.27 * inch)) - left - right, (high or int(11.69 * inch)) - top - bottom - inch // 3
        cell = next(element.iterancestors(f"{_W}tc"), None)
        size = cell.find(f"{_W}tcPr/{_W}tcW") if cell is not None else None
        if size is not None and size.get(f"{_W}type") == "dxa" and int(size.get(f"{_W}w") or 0) > 500:
            wide = min(wide, int(size.get(f"{_W}w")) * 635 - inch // 6)
        return wide, high

    @staticmethod
    def _take_out(p) -> None:
        above = p.getparent()
        section = p.find(f"{_W}pPr/{_W}sectPr")
        sides = [e.get(f"{_W}fldCharType") for e in p.iter(f"{_W}fldChar")]
        half = sides.count("begin") != sides.count("end")
        # A cell must end with a paragraph, one that ends a section carries its margins, and one can hold half of a field, as the
        # first line of the contents does.
        if (section is not None or half or (above.tag != f"{_W}body" and (len(above.findall(f"{_W}p")) == 1 or above[-1] is p))):
            for child in [c for c in p if c.tag != f"{_W}pPr"]:
                if half and any(True for _ in child.iter(f"{_W}fldChar", f"{_W}instrText")):
                    for t in [t for t in child.iter(*_PIECES)]:
                        t.getparent().remove(t)
                else:
                    p.remove(child)
        else:
            above.remove(p)

    def _style(self, p) -> str:
        """The name of a paragraph's style. Its id is "berschrift1" in a German Word, its name "heading 1" everywhere."""
        style = p.find(f"{_W}pPr/{_W}pStyle")
        which = style.get(f"{_W}val") if style is not None else ""
        for known in self.document.styles.element.iter(f"{_W}style") if which else ():
            if known.get(f"{_W}styleId") == which and known.find(f"{_W}name") is not None:
                return known.find(f"{_W}name").get(f"{_W}val") or which
        return which or ""

    def add(self, after: "int | str", text: str = "", picture: str = "", width_cm: float = 0) -> "WordChange":
        """A new line behind `after` (its number, or words in it): text that looks like its neighbours, or a picture."""
        found = self._line(after)
        p = found[2]
        near = p
        if picture and any(p in root.iter(f"{_W}p") for _, root in self._notes):
            raise ValueError("A picture can't be put in a footnote.")
        if re.match(r"(?i)heading|title|subtitle", self._style(p)):
            # Under a heading comes ordinary text, so it is the next ordinary line that is copied.
            i = self.lines.index(found)
            near = next((q for _, t, q, _ in self.lines[i + 1:] if t.strip() and q.getparent() is p.getparent()
                         and not re.match(r"(?i)heading|title|subtitle", self._style(q))), None)
        new = p.makeelement(f"{_W}p", {})
        shape = near.find(f"{_W}pPr") if near is not None else None
        if shape is not None:
            shape = copy.deepcopy(shape)
            for tag in ("sectPr", "pageBreakBefore", "framePr", *(["numPr", "ind"] if picture else [])):
                for e in shape.findall(f"{_W}{tag}"):
                    shape.remove(e)
            if picture and (gap := shape.find(f"{_W}spacing")) is not None and gap.get(f"{_W}lineRule") == "exact":
                gap.attrib.pop(f"{_W}line", None)           # of a picture in a line of exactly 14 points, a strip is seen
                gap.attrib.pop(f"{_W}lineRule")
            new.append(shape)
        p.addnext(new)
        if text:
            runs = [r for r in near.iter(f"{_W}r") if r.find(f"{_W}t") is not None] if near is not None else []
            main = max(runs, key=lambda r: len("".join(t.text or "" for t in r.findall(f"{_W}t"))), default=None)
            self._run(new, str(text), main.find(f"{_W}rPr") if main is not None else None)
        shown = range(0)
        if picture:
            from docx.shared import Cm, Emu
            from docx.text.paragraph import Paragraph

            part, picture = self._part_of(p), _ready(picture)
            room, tall = self._space(p)
            run = Paragraph(new, part.document if hasattr(part, "document") else self.document).add_run()
            made = part.new_pic_inline(picture, width=Cm(width_cm) if width_cm else None)
            fits = min(1, room / made.extent.cx, tall / made.extent.cy)     # a phone's screenshot was longer than the page
            if fits < 1:
                made = part.new_pic_inline(picture, width=Emu(int(made.extent.cx * fits)))
            run._r.add_drawing(made)
            self.pictures.append((part, made.find(f".//{_A}blip")))
            shown = range(len(self.pictures), len(self.pictures) + 1)
        made_line = [max(n for n, *_ in self.lines) + 1, str(text), new, shown]
        self.lines.insert(self.lines.index(found) + 1, made_line)
        self._changed(made_line if text else None)
        return self

    def picture(self, number: int, path: str) -> "WordChange":
        """Another picture in place of picture `number`: as wide as that one was, as high as the new one needs."""
        there = self.pictures[self._count(number, len(self.pictures))]
        if there is None:
            raise ValueError(f"Picture {number} was taken out with its line.")
        part, blip = there
        rid, image = part.get_or_add_image(_ready(path))
        ratio = max(1, image.px_height) / max(1, image.px_width)
        if blip.tag == f"{_V}imagedata":
            blip.set(f"{_R}id", rid)
            shape = blip.getparent()
            if size := re.search(r"width:([\d.]+)(\w+)", shape.get("style") or ""):
                shape.set("style", re.sub(r"(?<![\w-])height:[^;]+", f"height:{float(size[1]) * ratio:.1f}{size[2]}", shape.get("style")))
            self._changed()
            return self
        blip.set(f"{_R}embed", rid)
        blip.attrib.pop(f"{_R}link", None)
        for e in list(blip):                    # recolouring meant for the old one, and an SVG that would be drawn instead
            blip.remove(e)
        fill = blip.getparent()
        for crop in fill.findall(f"{_A}srcRect"):
            fill.remove(crop)
        holder = next((a for a in blip.iterancestors() if a.tag in (f"{_WP}inline", f"{_WP}anchor")), None)
        if holder is not None:
            alone = [e for e in holder.iter() if isinstance(e.tag, str) and e.tag.endswith(("}pic", "}wsp", "}wgp"))]
            sizes = [holder.find(f"{_WP}extent"), *(e for e in holder.iter(f"{_A}ext") if e.get("cx"))]
            if len(alone) > 1:          # in a group: the others in it keep their size
                sizes = [e for e in fill.getparent().iter(f"{_A}ext") if e.get("cx")]
            most = self._space(blip)[1] if len(alone) == 1 else float("inf")
            for size in sizes:
                if size is not None:
                    wide = int(size.get("cx"))
                    wide = int(min(wide, most / ratio))         # a phone's screenshot as wide as that one was longer than the page
                    size.set("cx", str(wide))
                    size.set("cy", str(int(wide * ratio)))
        self._changed()
        return self

    def _picture_files(self):
        for part, blip in filter(None, self.pictures):
            rid = self._rid(blip)
            if rid and rid in part.related_parts:
                image = part.related_parts[rid]
                yield image.blob, os.path.splitext(str(image.partname))[1].lower() or ".png"

    def save(self, filename: "str | None" = None) -> str:
        """Under the same name unless another is given: the person can go back to the version before."""
        target = filename or self.filename
        self._check(target)
        from lxml import etree
        for part, root in self._notes:
            part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        self.document.save(target)
        self.saved = True
        return self._said(target, self._had, sum(1 for x in self.pictures if x), self._still())

    _KINDS_LEFT = (("comments", "a comment"), ("charts/", "a chart"), ("diagrams/data", "a SmartArt drawing"))

    def _still(self) -> str:
        """Where the old words stand that can't be reached from here."""
        left = {}
        for part in self.document.part.package.iter_parts():
            kind = next((say for name, say in self._KINDS_LEFT if name in str(part.partname) and str(part.partname).endswith(".xml")), None)
            if kind:
                texts = [html.unescape(t.decode("utf-8", "replace")) for t in re.findall(rb"<(?:w:t|a:t|c:v)(?: [^>]*)?>([^<]+)<", part.blob)]
                for old, whole in self._olds:
                    if any(_places(t, old, whole) for t in texts):
                        left.setdefault(old, set()).add(kind)
        return "".join(f"\nStill there: {old!r} in {' and '.join(sorted(kinds))}, which can't be changed here. Tell the person."
                       for old, kinds in left.items())


# ── PDF ──────────────────────────────────────────────────────────────────────
#
# A PDF has no paragraphs and no words, only letters at places. So the letters are read with where they stand, put
# together into lines and paragraphs, and what a change touches is taken out of the page and drawn anew: in the file's
# own font where that has the letters, else in the closest one there is. Whatever isn't text is never looked at.

def _times(m, n):
    return (m[0] * n[0] + m[1] * n[2], m[0] * n[1] + m[1] * n[3], m[2] * n[0] + m[3] * n[2], m[2] * n[1] + m[3] * n[3],
            m[4] * n[0] + m[5] * n[2] + n[4], m[4] * n[1] + m[5] * n[3] + n[5])


_ONE = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
_PAINTS = (b"S", b"s", b"B", b"B*", b"b", b"b*", b"f", b"F", b"f*", b"n")       # the first six draw the line round it too
_PLAIN_FONTS = {"Helvetica", "Times", "Courier"}
# The built-in font closest to a file's own, and the real one where the computer has it: Windows files, then Linux ones.
_KINDS = (
    (re.compile(r"cour|mono|consol|menlo|typewriter|cmtt|nimbusmon|sftt", re.I), "Courier", ("Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique")),
    (re.compile(r"times|serif(?<!sans.serif)(?<!sansserif)|roman|georgia|garamond|cambria|palat|book|minion|cmr|cmb|cmti|baskerv|century|"
                r"didot|tinos|merriw|playfair|charter|nimbusrom|termes|pagella|stix|libertin|utopia|sfrm|sfbx|sfti", re.I), "Times", ("Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic")),
    (re.compile(r""), "Helvetica", ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique")),
)
_REAL = {
    "calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "carlito": ("Carlito-Regular.ttf", "Carlito-Bold.ttf", "Carlito-Italic.ttf", "Carlito-BoldItalic.ttf"),
    "arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "timesnewroman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
    "verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "tahoma": ("tahoma.ttf", "tahomabd.ttf", "tahoma.ttf", "tahomabd.ttf"),
    "trebuchet": ("trebuc.ttf", "trebucbd.ttf", "trebucit.ttf", "trebucbi.ttf"),
    "segoeui": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "aptos": ("aptos.ttf", "aptos-bold.ttf", "aptos-italic.ttf", "aptos-bold-italic.ttf"),
    "couriernew": ("cour.ttf", "courbd.ttf", "couri.ttf", "courbi.ttf"),
    "consolas": ("consola.ttf", "consolab.ttf", "consolai.ttf", "consolaz.ttf"),
    "garamond": ("GARA.TTF", "GARABD.TTF", "GARAIT.TTF", "GARABD.TTF"),
    "liberationsans": ("LiberationSans-Regular.ttf", "LiberationSans-Bold.ttf", "LiberationSans-Italic.ttf", "LiberationSans-BoldItalic.ttf"),
    "liberationserif": ("LiberationSerif-Regular.ttf", "LiberationSerif-Bold.ttf", "LiberationSerif-Italic.ttf", "LiberationSerif-BoldItalic.ttf"),
    "dejavusans": ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans-Oblique.ttf", "DejaVuSans-BoldOblique.ttf"),
    "dejavuserif": ("DejaVuSerif.ttf", "DejaVuSerif-Bold.ttf", "DejaVuSerif-Italic.ttf", "DejaVuSerif-BoldItalic.ttf"),
}
_FOLDERS = ("C:/Windows/Fonts", os.path.expandvars("%LOCALAPPDATA%/Microsoft/Windows/Fonts"), "/usr/share/fonts/truetype/liberation",
            "/usr/share/fonts/truetype/crosextra", "/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/Library/Fonts",
            "/System/Library/Fonts/Supplemental")
# Letters that join or move as they are written. Set one by one they are wrong, so they aren't set at all.
# Dots or a line from a word to its number, as in a list of contents or on a form.
_LEADER = re.compile(r"(?:[.\u2026\u00b7_] {0,3}){6,}")
_BULLET = re.compile(r"[^\w\s]|\w{1,3}[.)]|\(\w{1,3}\)|o")
_RTL = re.compile(r"[\u0590-\u08ff\ufb1d-\ufdff\ufe70-\ufeff]")
_JOINED = re.compile(r"[\u0590-\u08ff\u0900-\u0dff\u0e00-\u0eff\u1000-\u109f\u1780-\u17ff\ufb1d-\ufdff\ufe70-\ufeff]")


class _Font:
    """A font in the file: which letter each code is, how wide, and which letters it can draw."""

    def __init__(self, d) -> None:
        self.ref, self.d = d, d.get_object()
        name = str(self.d.get("/BaseFont", "/Unknown"))[1:]
        self.subset = re.match(r"[A-Z]{6}\+", name) is not None
        self.name = name[7:] if self.subset else name
        self.wide = self.d.get("/Subtype") == "/Type0"
        self.seen: set = set()
        self.codes = self._to_unicode()
        self.listed = bool(self.codes)
        self.holds = {c for c in self.codes if len(self.codes) < 200}       # letters it can draw, used so far or not
        self.size = 2 if self.wide else 1
        inner = self.d["/DescendantFonts"][0].get_object() if self.wide else self.d
        about = inner.get("/FontDescriptor")
        about = about.get_object() if about is not None else {}
        flags = int(about.get("/Flags", 0) or 0)
        low = self.name.lower()
        self.bold = bool(re.search(r"bold|black|heavy|semibold|demi|,b|-bd|cmb", low)) or int(about.get("/StemV", 0) or 0) > 140
        self.italic = bool(re.search(r"italic|oblique|cmti", low)) or bool(flags & 64)
        self.serif, self.fixed = bool(flags & 2), bool(flags & 1) or _KINDS[0][0].search(low) is not None
        self.embedded = any(k in about for k in ("/FontFile", "/FontFile2", "/FontFile3")) or self.d.get("/Subtype") == "/Type3"
        self.about, self.inner, self.symbolic, self.drawn = about, inner, bool(flags & 4), None
        self.unit = 0.001
        if self.d.get("/Subtype") == "/Type3":
            self.unit = abs(float(self.d.get("/FontMatrix", [0.001])[0])) or 0.001
        self._widths(inner, about)
        if not self.wide:
            self._encoding(flags, str(about.get("/CharSet", "")))
        self.back: dict = {}
        for code, text in self.codes.items():
            if len(text) == 1:
                self.back.setdefault(text, code)

    def _to_unicode(self) -> dict:
        table = self.d.get("/ToUnicode")
        if table is None or not hasattr(table.get_object(), "get_data"):
            return {}
        data = table.get_object().get_data().decode("latin-1")
        out: dict = {}

        def text(h: str) -> str:
            raw = bytes.fromhex(re.sub(r"\s", "", h).ljust(4, "0"))
            return raw.decode("utf-16-be", "replace")
        for block in re.findall(r"beginbfchar(.*?)endbfchar", data, re.S):
            for code, to in re.findall(r"<([0-9A-Fa-f\s]+)>\s*<([0-9A-Fa-f\s]*)>", block):
                out[int(re.sub(r"\s", "", code), 16)] = text(to) if to.strip() else ""
        for block in re.findall(r"beginbfrange(.*?)endbfrange", data, re.S):
            for low, high, to in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[.*?\]|<[0-9A-Fa-f\s]+>)", block, re.S):
                first, last = int(low, 16), min(int(high, 16), int(low, 16) + 65535)
                if to[0] == "[":
                    for i, h in enumerate(re.findall(r"<([0-9A-Fa-f\s]+)>", to)[:last - first + 1]):
                        out[first + i] = text(h)
                else:
                    start = text(to[1:-1])
                    for i in range(last - first + 1):
                        if start and ord(start[-1]) + i < 0x110000:
                            out[first + i] = start[:-1] + chr(ord(start[-1]) + i)
        return out

    def _widths(self, inner, about) -> None:
        self.w: dict = {}
        self.dw = 0.0
        if self.wide:
            self.dw = float(inner.get("/DW", 1000))
            row = list(inner["/W"].get_object()) if "/W" in inner else []
            i = 0
            while i + 1 < len(row):
                first, second = int(row[i]), row[i + 1].get_object() if hasattr(row[i + 1], "get_object") else row[i + 1]
                if isinstance(second, list):
                    self.w.update({first + k: float(x) for k, x in enumerate(second)})
                    i += 2
                else:
                    self.w.update({c: float(row[i + 2]) for c in range(first, min(int(second), first + 65535) + 1)})
                    i += 3
            return
        self.dw = float(about.get("/MissingWidth", 0) or 0)
        if "/Widths" in self.d:
            first = int(self.d.get("/FirstChar", 0))
            self.w = {first + k: float(x.get_object()) for k, x in enumerate(self.d["/Widths"].get_object())}

    def _encoding(self, flags: int, drawn: str) -> None:
        """Letters by code for a font of 256: its own table first, then what its names say."""
        from reportlab.pdfbase import _fontdata
        from reportlab.pdfbase._glyphlist import _glyphname2unicode as names

        said = self.d.get("/Encoding")
        said = said.get_object() if said is not None else None
        base = str(said.get("/BaseEncoding", "")) if hasattr(said, "get") else str(said or "")
        known = _fontdata.encodings.get(base[1:]) or _fontdata.encodings["StandardEncoding" if self.embedded or flags & 4 else "WinAnsiEncoding"]
        glyphs = dict(enumerate(known))
        if hasattr(said, "get") and "/Differences" in said:
            code = 0
            for item in said["/Differences"].get_object():
                if isinstance(item, (int, float)):
                    code = int(item)
                else:
                    glyphs[code] = str(item)[1:]
                    code += 1

        # TeX names every letter of the alphabet in its table, also those left out of the file, and words came out with
        # holes: "con olutions" (2026-12-30). What the file does have stands in /CharSet.
        if drawn or self.d.get("/Subtype") != "/TrueType" or hasattr(said, "get") and "/Differences" in said:
            there = set(drawn.split("/"))
            self.holds = {code for code, name in glyphs.items() if name in there}

        def letter(name) -> str:
            if not name:
                return ""
            if (m := re.fullmatch(r"(?:uni|u)([0-9A-Fa-f]{4,6})", name)):
                return chr(int(m.group(1), 16))
            got = names.get(name.split(".")[0], 0)
            return chr(got) if isinstance(got, int) and got else ""
        # A drawn alphabet with no table says nothing about its letters; guessing would be worse.
        trust = base or hasattr(said, "get") or not self.embedded or not flags & 4
        for code, name in glyphs.items():
            if trust and code not in self.codes and (found := letter(name)):
                self.codes[code] = found
        if not self.w:
            kind = next((k for k in _fontdata.widthsByFontGlyph if k.lower() == self._standard().lower()), "Helvetica")
            widths = _fontdata.widthsByFontGlyph[kind]
            self.w = {code: float(widths.get(name, 0)) for code, name in glyphs.items() if name}

    def _standard(self) -> str:
        return _closest(self)[1]

    def width(self, code: int) -> float:
        return self.w.get(code, self.dw) * self.unit

    def text(self, code: int) -> str:
        got = self.codes.get(code)
        return "\ufffd" if got is None or got == "" or got == "\x00" else got

    def code(self, ch: str) -> "int | None":
        """The code that draws `ch`, or None. A file mostly carries only the letters it uses."""
        code = self.back.get(ch)
        if code is None or (self.wide and not self.listed):
            return None
        if code not in self.seen:           # two codes for one letter, and the file has only drawn the other
            code = next((c for c in self.seen if self.codes.get(c) == ch), code)
        if not (self.subset or self.embedded) or code in self.seen:
            return code
        # Many programs leave letters out and don't say so in the font's name: "735" was called done, and stood nowhere (2026-12-30).
        there = self._in_file(code, ch)
        return code if there or there is None and code in self.holds and self.width(code) > 0 else None

    def _in_file(self, code: int, ch: str) -> "bool | None":
        """Whether the font in the file has a drawing for this code. None where that can't be told."""
        if self.drawn is None:
            try:
                self.drawn = _Drawings(self)
            except Exception:           # noqa: BLE001 - another kind of font, or a broken one
                self.drawn = False
        return self.drawn.has(code, ch) if self.drawn else None


class _Drawings:
    """Which letters a TrueType font in the file really draws, out of its own tables."""

    def __init__(self, font: _Font) -> None:
        import struct

        data = font.about["/FontFile2"].get_object().get_data()
        tables = {}
        for i in range(struct.unpack(">H", data[4:6])[0]):
            tag, _, start, size = struct.unpack(">4sLLL", data[12 + 16 * i:28 + 16 * i])
            tables[tag] = data[start:start + size]
        long = struct.unpack(">h", tables[b"head"][50:52])[0]
        loca = tables[b"loca"]
        self.ends = struct.unpack(f">{len(loca) // (4 if long else 2)}{'L' if long else 'H'}", loca[:len(loca) // 4 * 4 if long else len(loca) // 2 * 2])
        self.wide, self.symbolic, self.maps = font.wide, font.symbolic, {}
        if font.wide:
            if font.d.get("/Encoding") != "/Identity-H":
                raise ValueError("codes that aren't its own")
            to = font.inner.get("/CIDToGIDMap")
            to = to.get_object() if to is not None else None
            self.to = to.get_data() if hasattr(to, "get_data") else None
            return
        cmap = tables[b"cmap"]
        for i in range(struct.unpack(">H", cmap[2:4])[0]):
            kind = struct.unpack(">HHL", cmap[4 + 8 * i:12 + 8 * i])
            self.maps[kind[:2]] = self._read(cmap[kind[2]:])
        if not any(self.maps.values()):
            raise ValueError("no letters by code")

    @staticmethod
    def _read(t: bytes) -> dict:
        import struct

        kind = struct.unpack(">H", t[:2])[0]
        if kind == 0:
            return dict(enumerate(t[6:262]))
        if kind == 6:
            first, count = struct.unpack(">HH", t[6:10])
            return {first + i: g for i, g in enumerate(struct.unpack(f">{count}H", t[10:10 + 2 * count]))}
        if kind != 4:
            return {}
        n = struct.unpack(">H", t[6:8])[0] // 2
        row = lambda at: struct.unpack(f">{n}H", t[at:at + 2 * n])          # noqa: E731
        ends, starts, deltas, ranges = row(14), row(16 + 2 * n), row(16 + 4 * n), row(16 + 6 * n)
        out = {}
        for i in range(n):
            for c in range(starts[i], min(ends[i], 0xFFFE) + 1):
                g = c
                if ranges[i]:
                    at = 16 + 6 * n + 2 * i + ranges[i] + 2 * (c - starts[i])
                    g = struct.unpack(">H", t[at:at + 2])[0] if at + 2 <= len(t) else 0
                    if not g:
                        continue
                out[c] = (g + deltas[i]) & 0xFFFF
        return out

    def has(self, code: int, ch: str) -> bool:
        if self.wide:
            g = code if self.to is None else int.from_bytes(self.to[2 * code:2 * code + 2], "big")
        else:
            own = [self.maps.get((3, 0), {}).get(c) for c in (code, 0xF000 + code)] + [self.maps.get((1, 0), {}).get(code)]
            said = [self.maps.get(k, {}).get(ord(ch)) for k in ((3, 1), (0, 3), (0, 1))]
            g = next((g for g in ([*own, *said] if self.symbolic else [*said, *own]) if g), 0)
        return 0 < g < len(self.ends) - 1 and self.ends[g + 1] > self.ends[g]


def _closest(font: _Font) -> "tuple[str, str]":
    """(family, name) of the built-in font most like this one."""
    for pattern, family, four in _KINDS:
        if (family == "Courier" and font.fixed) or (family == "Times" and font.serif and "sans" not in font.name.lower()) or pattern.search(font.name):
            return family, four[int(font.bold) + 2 * int(font.italic)]
    return "Helvetica", "Helvetica"


_loaded: dict = {}


def _stand_in(font: _Font, text: str) -> str:
    """A font reportlab can write `text` in, as close to `font` as this computer has."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    if (m := _JOINED.search(text)):
        raise ValueError(f"{m.group()!r} belongs to a script whose letters join, and that can't be set right inside a PDF. "
                         "Make a new Word document with Doc and put the pictures in with pictures_from().")
    look = int(font.bold) + 2 * int(font.italic)
    plain = re.sub(r"[^a-z]", "", re.sub(r"(?i)bold|italic|oblique|regular|ps|mt|light|medium|semi", "", font.name).lower())
    files = next((names for key, names in _REAL.items() if plain.startswith(key)), ())
    tries = [files[look]] if files else []
    try:
        text.encode("cp1252")
        latin = True
    except UnicodeEncodeError:
        latin = False
        tries += [_REAL["segoeui"][look], _REAL["arial"][look], _REAL["dejavusans"][look]]
    for name in tries:
        for folder in _FOLDERS:
            path = os.path.join(folder, name)
            if path not in _loaded:
                _loaded[path] = ""
                if os.path.isfile(path):
                    try:
                        pdfmetrics.registerFont(TTFont(f"change-{name}", path))
                        _loaded[path] = f"change-{name}"
                    except Exception:           # noqa: BLE001 - a font that can't be embedded: the next one
                        pass
            made = _loaded[path]
            if made and all(ord(ch) in pdfmetrics.getFont(made).face.charToGlyph for ch in text if not ch.isspace()):
                return made
    if latin:
        return _closest(font)[1]
    from primnox_docs import _pdf_font          # the fonts for Chinese, Japanese and Korean are found there

    made = _pdf_font(text, font.bold)
    # It names the first font there is for a script, also one without these letters, and then draws empty boxes.
    if made.startswith("Helvetica") or not all(ord(ch) in pdfmetrics.getFont(made).face.charToGlyph for ch in text if not ch.isspace()):
        raise ValueError(f"No font on this computer can write {text!r} into the PDF. Use other words, or make a new Word document with Doc.")
    return made


class _Look:
    """How a letter is drawn, so that a new one can be drawn the same."""
    __slots__ = ("font", "size", "gap", "scale", "mode", "paint", "states", "lin", "home", "pen")

    def __init__(self, font, size, gap, scale, mode, paint, states, lin, home, pen=()) -> None:
        self.font, self.size, self.gap, self.scale, self.mode = font, size, gap, scale, mode
        self.paint, self.states, self.lin, self.home = paint, states, lin, home
        self.pen = pen if mode in (1, 2, 5, 6) else ()         # the line drawn round its letters: bold made that way was a blot

    def key(self):
        return (id(self.font), self.size, self.gap, self.scale, self.mode, tuple(repr(p[:2]) for p in (*self.paint, *self.pen)), self.lin)

    def at(self, size: float) -> "_Look":
        return _Look(self.font, self.size * size, self.gap, self.scale, self.mode, self.paint, self.states, self.lin, self.home, self.pen)

    @property
    def across(self) -> float:      # from the font's own measure to the page's, along the line
        return math.hypot(self.lin[0], self.lin[1])

    @property
    def tall(self) -> float:
        return self.size * math.hypot(self.lin[2], self.lin[3])


class _Letter:
    __slots__ = ("text", "code", "u", "v", "end", "look", "op", "item", "at", "push", "turn", "twins", "level", "order", "x", "y", "clip")

    def __init__(self, **kw) -> None:
        self.twins, self.level = [], 0          # level: 1 for a raised letter, -1 for a lowered one
        for k, v in kw.items():
            setattr(self, k, v)


class _Stream:
    """A page's content, or a form's drawn on it."""

    def __init__(self, content, resources, put, fixed=False, above=None) -> None:
        self.content, self.resources, self.put, self.fixed = content, resources, put, fixed
        self.above, self._own = above, None         # the stream it is drawn from
        self.out: dict = {}         # op -> {(item, at)} of the letters to take out
        self.swap: dict = {}        # op -> what stands there instead: an underline that goes with its words

    def own(self):
        """Its resources as a copy of its own. Several pages often share one: with "ACME" changed on page 1, the letterhead was gone from
        page 2 (2026-12-30)."""
        from pypdf.generic import DictionaryObject, NameObject

        if self._own is None:
            self._own = DictionaryObject({k: self.resources.raw_get(k) for k in self.resources})
            things = self.resources.get("/XObject")
            things = things.get_object() if things is not None else {}
            self._own[NameObject("/XObject")] = DictionaryObject({k: things.raw_get(k) for k in things})
        return self._own


class _Stroke:
    """A thin level line, or a flat box used as one: under a link, or through a word."""

    def __init__(self, stream: _Stream, op: int, begin: "int | None", ctm, box: tuple) -> None:
        self.stream, self.op, self.begin, self.ctm = stream, op, begin, ctm
        self.x0, self.y0, self.x1, self.y1 = box
        self.line, self.moved = (self.y0 + self.y1) / 2, stream.fixed

    def put(self, places: list) -> None:
        """Now at `places`: (left, right, how far up from where it was). None at all takes it out."""
        from pypdf.generic import FloatObject

        a, d, e = self.ctm[0], self.ctm[3], self.ctm[4]
        ops = self.stream.content.operations
        made: list = []
        for x0, x1, up in places:
            x0, x1 = (x0 - e) / a, (x1 - e) / a
            if self.begin is None:
                _, y, _, h = (float(v) for v in ops[self.op][0])
                made.append(([FloatObject(round(v, 5)) for v in (x0, y + up / d, x1 - x0, h)], b"re"))
            else:
                y = float(ops[self.op][0][1]) + up / d
                made += [([FloatObject(round(v, 5)) for v in (x, y)], op) for x, op in ((x0, b"m"), (x1, b"l"))]
        self.stream.swap[self.op] = made
        if self.begin is not None:
            self.stream.swap[self.begin] = []


class _LinkBox:
    """Where a click on the page follows a link."""

    def point(self, was: str, now: str) -> None:
        from pypdf.generic import DictionaryObject, NameObject, TextStringObject

        does = self.link.get("/A")
        does = does.get_object() if does is not None else {}
        if does.get("/S") == "/URI" and (new := _leads_to(str(does["/URI"]), was, now)) != str(does["/URI"]):
            self.link[NameObject("/A")] = DictionaryObject({**{k: does.raw_get(k) for k in does}, NameObject("/URI"): TextStringObject(new)})

    def __init__(self, link, box: list) -> None:
        self.link, self.moved = link, False
        self.x0, self.y0, self.x1, self.y1 = box
        self.line = self.y0 + 0.35 * (self.y1 - self.y0)

    def put(self, places: list) -> None:
        from pypdf.generic import ArrayObject, FloatObject, NameObject

        boxes = [(x0, self.y0 + up, x1, self.y1 + up) for x0, x1, up in places] or [(self.x0, self.y0, self.x0, self.y0)]
        numbers = lambda xs: ArrayObject(FloatObject(round(x, 3)) for x in xs)          # noqa: E731
        self.link[NameObject("/Rect")] = numbers((min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)))
        self.link.pop("/QuadPoints", None)
        if len(boxes) > 1:
            self.link[NameObject("/QuadPoints")] = numbers(x for a, b, c, d in boxes for x in (a, d, c, d, a, b, c, b))


def _links(page) -> list:
    """The links on a page, each found once."""
    if not hasattr(page, "_links"):
        page._links = []
        for one in page.page.get("/Annots") or ():
            one = one.get_object()
            if one.get("/Subtype") == "/Link" and "/Rect" in one:
                a, b, c, d = (float(x) for x in one["/Rect"])
                page._links.append(_LinkBox(one, [min(a, c), min(b, d), max(a, c), max(b, d)]))
    return page._links


def _shelf(home, kind: str, name):
    """What a page or a form calls by this name, or None."""
    shelf = home.resources.get(kind)
    shelf = shelf.get_object() if shelf is not None else {}
    return shelf[name].get_object() if name in shelf else None


def _cut(a: tuple, b: tuple) -> tuple:
    return max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])


def _around(points) -> tuple:
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _inside(g, box: tuple) -> bool:
    return box[0] - 1 <= g.x <= box[2] + 1 and box[1] - 1 <= g.y <= box[3] + 1


_SQUARE = {(1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0)}


def _along(turn: tuple, box: tuple) -> tuple:
    """Two corners as a line that runs this way sees them: along it, and up from it."""
    cos, sin = turn
    x0, y0, x1, y1 = box
    return x0 * cos + y0 * sin, -x0 * sin + y0 * cos, x1 * cos + y1 * sin, -x1 * sin + y1 * cos


class _Page:
    """The letters, pictures and ruled lines of one page."""

    def __init__(self, page, writer, fonts: dict) -> None:
        from pypdf.generic import ContentStream

        self.page, self.writer = page, writer
        self.letters: list = []
        self.unseen: list = []          # letters under a drawn box, in a layer that is off, or cut off
        self.pictures: list = []        # (key, box)
        self.rules: list = []           # (x0, y0, x1, y1) of upright and level lines
        self.strokes: list = []         # those that may belong to words
        self.level: list = []           # (y, x0, x1) of the level lines that are really drawn
        self.others: list = []          # every page of the file, to borrow letters from
        self.covers: list = []          # (when it was drawn, box) of what nothing shows through
        self.hidden = False
        self.streams: list = []
        self._fonts = fonts             # the file's, so that a letter drawn on page 9 is known on page 2
        self._forms: dict = {}
        self._clock = 0
        media, crop = ([float(x) for x in b] for b in (page.mediabox, page.cropbox))
        media, crop = (_around((b[:2], b[2:])) for b in (media, crop))
        self.box = _cut(media, crop)            # what is seen of it: words went past the edge of a page cut out of a wider one
        if self.box[0] >= self.box[2] or self.box[1] >= self.box[3]:
            self.box = media
        content = page.get_contents()
        resources = page.get("/Resources")
        self.resources = resources.get_object() if resources is not None else {}
        if content is not None:
            if not isinstance(content, ContentStream):
                content = ContentStream(content, writer)
            self.streams.append(_Stream(content, self.resources, None))
            self._walk(self.streams[0], _ONE, 0, [], ((self.box[0] - 1, self.box[1] - 1, self.box[2] + 1, self.box[3] + 1), True))
            self._cover()
        self.fields = []
        for one in page.get("/Annots") or ():
            one = one.get_object()
            if one.get("/Subtype") == "/Widget" and "/Rect" in one and not int(one.get("/F", 0)) & 2:
                a, b, c, d = (float(x) for x in one["/Rect"])
                self.fields.append((min(a, c), min(b, d), max(a, c), max(b, d)))

    def _cover(self) -> None:
        """Takes out what a box drawn later hides. A salary under a black bar came out as "4000 euros" beside it, once the line was
        changed, and the words under a white correction stood through it (2026-12-30)."""
        used = []
        level = sorted(self.letters, key=lambda g: g.y)
        ys = [g.y for g in level]
        gone: set = set()
        for when, (x0, y0, x1, y1) in self.covers:
            under = [id(g) for g in level[bisect.bisect_left(ys, y0):bisect.bisect_right(ys, y1)] if g.order < when and x0 <= g.x <= x1]
            if under:
                gone.update(under)
                used.append((x0, y0, x1, y1))
        self.covers = used
        if gone:
            self.unseen += [g for g in self.letters if id(g) in gone]
            self.letters = [g for g in self.letters if id(g) not in gone]

    def _off(self, layer) -> bool:
        """Whether a layer is switched off, so that nothing in it is seen."""
        if not hasattr(self.writer, "_pnx_off"):
            about = self.writer.root_object.get("/OCProperties")
            about = about.get_object() if about is not None else {}
            now = about["/D"].get_object() if "/D" in about else {}
            ids = lambda rows: {getattr(x, "idnum", None) for x in (rows.get_object() if rows is not None else ())}          # noqa: E731
            self.writer._pnx_off = ids(about.get("/OCGs")) - ids(now.get("/ON")) if now.get("/BaseState") == "/OFF" else ids(now.get("/OFF"))
        if layer is None or not self.writer._pnx_off:
            return False
        if getattr(layer, "idnum", None) in self.writer._pnx_off:
            return True
        inner = layer.get_object()
        if inner.get("/Type") != "/OCMD" or "/OCGs" not in inner:
            return False
        many = inner.raw_get("/OCGs")
        many = many if isinstance(many.get_object(), list) is False else many.get_object()
        many = many if isinstance(many, list) else [many]
        return bool(many) and all(getattr(x, "idnum", None) in self.writer._pnx_off for x in many)

    @staticmethod
    def _solid(paint: list, states: list) -> bool:
        """Whether nothing shows through what is filled now: a marker pen's yellow is multiplied with what is under it."""
        if paint and paint[-1][0] and isinstance(paint[-1][0][-1], str) and paint[-1][1] in (b"sc", b"scn"):
            return False
        solid = True
        for args, _, home in states:
            state = _shelf(home, "/ExtGState", args[0]) or {}
            if "/ca" in state:
                solid = float(state["/ca"]) > 0.98
            if state.get("/BM", "/Normal") not in ("/Normal", "/Compatible") or state.get("/SMask", "/None") != "/None":
                return False
        return solid

    def _font(self, resources, name) -> "_Font | None":
        fonts = resources.get("/Font")
        fonts = fonts.get_object() if fonts is not None else {}
        if name not in fonts:
            return None
        raw = fonts.raw_get(name) if hasattr(fonts, "raw_get") else fonts[name]
        key = getattr(raw, "idnum", None) or id(raw)
        if key not in self._fonts:
            try:
                self._fonts[key] = _Font(raw)
            except Exception:               # noqa: BLE001 - a broken font: its text is left alone
                self._fonts[key] = None
        return self._fonts[key]

    def _walk(self, stream: _Stream, base, depth: int, path: list, clip: tuple, paint=(), states=(), pens=(), off=False) -> None:
        ctm, tm, line = base, _ONE, _ONE
        font, size, gap, space, scale, lead, rise, mode = None, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0
        paint, states, pens = list(paint), list(states), list(pens)      # a form starts with the colours it is drawn in
        stack: list = []
        layers: list = []               # for each open mark, whether it is a layer that is off
        corners: list = []              # the path drawn now: the corners of each piece, and whether it has curves
        curved = cuts = False
        pen = (0.0, 0.0)
        rules, strokes = len(self.rules), len(self.strokes)         # how many there were when this path began
        ops = stream.content.operations
        for i, (args, op) in enumerate(ops):
            try:
                if op == b"q":
                    stack.append((ctm, font, size, gap, space, scale, lead, rise, mode, paint, states, pens, clip))
                elif op == b"Q":
                    if stack:
                        ctm, font, size, gap, space, scale, lead, rise, mode, paint, states, pens, clip = stack.pop()
                elif op == b"cm":
                    ctm = _times([float(x) for x in args], ctm)
                elif op in (b"g", b"rg", b"k"):
                    paint = [(list(args), op, stream)]
                elif op == b"cs":
                    paint = [(list(args), op, stream)]
                elif op in (b"sc", b"scn"):
                    paint = [p for p in paint if p[1] == b"cs"] + [(list(args), op, stream)]
                elif op in (b"G", b"RG", b"K", b"CS"):
                    pens = [x for x in pens if x[1] == b"w"] + [(list(args), op, stream)]
                elif op in (b"SC", b"SCN"):
                    pens = [x for x in pens if x[1] in (b"w", b"CS")] + [(list(args), op, stream)]
                elif op == b"w":
                    pens = [([float(args[0]) * math.hypot(ctm[0], ctm[1])], op, stream)] + [x for x in pens if x[1] != b"w"]
                elif op == b"gs":
                    states = [*states, (list(args), op, stream)][-4:]
                elif op in (b"BMC", b"BDC"):
                    mark = None
                    if op == b"BDC" and args[0] == "/OC" and isinstance(args[1], str):
                        kept = stream.resources.get("/Properties")
                        kept = kept.get_object() if kept is not None else {}
                        mark = kept.raw_get(args[1]) if args[1] in kept else None
                    layers.append(self._off(mark))
                elif op == b"EMC":
                    if layers:
                        layers.pop()
                elif op == b"BT":
                    tm = line = _ONE
                elif op == b"Tf":
                    font, size = self._font(stream.resources, args[0]), float(args[1])
                elif op == b"Tc":
                    gap = float(args[0])
                elif op == b"Tw":
                    space = float(args[0])
                elif op == b"Tz":
                    scale = float(args[0]) / 100
                elif op == b"TL":
                    lead = float(args[0])
                elif op == b"Ts":
                    rise = float(args[0])
                elif op == b"Tr":
                    mode = int(args[0])
                elif op in (b"Td", b"TD"):
                    if op == b"TD":
                        lead = -float(args[1])
                    tm = line = _times((1, 0, 0, 1, float(args[0]), float(args[1])), line)
                elif op == b"Tm":
                    tm = line = tuple(float(x) for x in args)
                elif op == b"T*":
                    tm = line = _times((1, 0, 0, 1, 0, -lead), line)
                elif op in (b"Tj", b"TJ", b"'", b'"'):
                    if op == b'"':
                        space, gap = float(args[0]), float(args[1])
                    if op in (b"'", b'"'):
                        tm = line = _times((1, 0, 0, 1, 0, -lead), line)
                    items = list(args[0]) if op == b"TJ" else [args[-1]]
                    if font is None:
                        continue
                    lin = _times(tm, ctm)[:4]
                    look = _Look(font, size, gap, scale, mode, paint, states, tuple(round(x, 5) for x in lin), stream, tuple(pens))
                    for j, item in enumerate(items):
                        if isinstance(item, (int, float)):
                            tm = _times((1, 0, 0, 1, -float(item) / 1000 * size * scale, 0), tm)
                            continue
                        raw = _raw(item)
                        for k in range(0, len(raw) - font.size + 1, font.size):
                            code = int.from_bytes(raw[k:k + font.size], "big")
                            extra = gap + (space if font.size == 1 and code == 32 else 0)
                            step = font.width(code) * size + extra
                            at = _times(_times((1, 0, 0, 1, 0, rise), tm), ctm)
                            tm = _times((1, 0, 0, 1, step * scale, 0), tm)
                            unseen = mode in (3, 7)
                            if unseen:
                                self.hidden = True          # the words a scanner put behind its picture
                            else:
                                font.seen.add(code)
                            self._letter(font.text(code), code, at, (step - extra) * scale, look, i, j, k, extra / size * 1000 if size else 0,
                                         clip[0], unseen or off or any(layers))
                elif op == b"Do":
                    self._draw(stream, args[0], ctm, depth, path, clip, paint, states, pens, off or any(layers))
                elif op == b"re":
                    x, y, w, h = (float(v) for v in args)
                    a, b, c, d = (_times((1, 0, 0, 1, px, py), ctm)[4:] for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)))
                    self.rules += [(*a, *b), (*b, *c), (*c, *d), (*d, *a)]
                    corners.append([a, b, c, d])
                    if abs(a[1] - b[1]) < 0.01 and abs(a[1] - d[1]) < 3 and abs(a[0] - b[0]) > 1:
                        self.strokes.append(_Stroke(stream, i, None, ctm, (min(a[0], b[0]), min(a[1], d[1]), max(a[0], b[0]), max(a[1], d[1]))))
                elif op == b"m":
                    pen = _times((1, 0, 0, 1, float(args[0]), float(args[1])), ctm)[4:]
                    corners.append([pen])
                elif op in (b"c", b"v", b"y"):
                    pen = _times((1, 0, 0, 1, float(args[-2]), float(args[-1])), ctm)[4:]
                    curved = True
                    if corners:
                        corners[-1].append(pen)
                elif op in (b"W", b"W*"):
                    cuts = True
                elif op == b"l":
                    to = _times((1, 0, 0, 1, float(args[0]), float(args[1])), ctm)[4:]
                    self.rules.append((*pen, *to))
                    if corners:
                        corners[-1].append(to)
                    if abs(pen[1] - to[1]) < 0.01 and to[0] - pen[0] > 1 and ops[i - 1][1] == b"m" and i + 1 < len(ops) and ops[i + 1][1] in (b"S", b"s", b"m", b"h"):
                        self.strokes.append(_Stroke(stream, i, i - 1, ctm, (*pen, *to)))
                    pen = to
                elif op in _PAINTS:
                    if op == b"n":          # only cuts what comes after: nothing of it is seen
                        del self.rules[rules:], self.strokes[strokes:]
                    lines = self.rules[rules:] if op in _PAINTS[:6] else [(x.x0, x.line, x.x1, x.line) for x in self.strokes[strokes:]]
                    self.level += [(a[1], min(a[0], a[2]), max(a[0], a[2])) for a in lines if abs(a[1] - a[3]) < 0.5]
                    self._clock += 1
                    boxes = [_around(c) for c in corners]
                    # A box is one when it has two lefts and two bottoms, whichever way it was drawn.
                    even = not curved and all(len({round(v, 1) for v in side}) <= 2 for c in corners for side in zip(*c)) and all(len(c) >= 4 for c in corners)
                    if op not in (b"S", b"s", b"n") and boxes and even and clip[1] and not off and not any(layers) and self._solid(paint, states):
                        self.covers += [(self._clock, _cut(b, clip[0])) for b in boxes]
                    if op != b"n" and curved and len(corners) == 1:         # a button with round corners has sides too
                        x0, y0, x1, y1 = boxes[0]
                        self.rules += [(x0, y0, x0, y1), (x1, y0, x1, y1)]
                    if cuts and boxes:
                        clip = (_cut(clip[0], _around([q for b in boxes for q in (b[:2], b[2:])])), clip[1] and even and len(boxes) == 1)
                    corners, curved, cuts = [], False, False
                    rules, strokes = len(self.rules), len(self.strokes)
            except (TypeError, ValueError, IndexError, KeyError, AttributeError):
                continue            # one broken instruction isn't the end of the page

    def _letter(self, text, code, at, advance, look, op, item, k, push, clip, unseen) -> None:
        a, b = look.lin[0], look.lin[1]
        length = math.hypot(a, b)
        if not length or not look.size:
            return
        cos, sin = a / length, b / length
        u, v = at[4] * cos + at[5] * sin, -at[4] * sin + at[5] * cos
        # Its middle: 0.3 of its height above the line, half its width along it.
        x = at[4] + 0.5 * advance * a - 0.3 * look.tall * sin
        y = at[5] + 0.5 * advance * b + 0.3 * look.tall * cos
        self._clock += 1
        g = _Letter(text=text, code=code, u=u, v=v, end=u + advance * length, look=look, op=op, item=item, at=k, push=push,
                    turn=(round(cos, 3), round(sin, 3)), order=self._clock, x=x, y=y, clip=clip)
        # A cell of a table shows only what fits in it, and the words that go on under the next one came out mixed with its number.
        unseen = unseen or not (clip[0] - 0.5 <= x <= clip[2] + 0.5 and clip[1] - 0.5 <= y <= clip[3] + 0.5)
        (self.unseen if unseen else self.letters).append(g)

    def _draw(self, stream: _Stream, name, ctm, depth: int, path: list, clip: tuple, paint: list, states: list, pens: list, off: bool) -> None:
        from pypdf.generic import ContentStream, NameObject

        things = stream.resources.get("/XObject")
        things = things.get_object() if things is not None else {}
        if name not in things:
            return
        thing = things[name].get_object()
        off = off or self._off(thing.raw_get("/OC") if "/OC" in thing else None)
        if thing.get("/Subtype") == "/Image":
            box = _around([_times((1, 0, 0, 1, x, y), ctm)[4:] for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))])
            if off:
                return
            self.pictures.append(((*path, str(name)), box, things, NameObject(name), ctm[:4]))
            self._clock += 1
            if clip[1] and not any(k in thing for k in ("/SMask", "/Mask", "/ImageMask", "/SMaskInData")) and (abs(ctm[1]) + abs(ctm[2]) < 0.01
                                                                                              or abs(ctm[0]) + abs(ctm[3]) < 0.01) and self._solid([], states):
                self.covers.append((self._clock, _cut(box, clip[0])))
        elif thing.get("/Subtype") == "/Form" and depth < 4:
            matrix = tuple(float(x) for x in thing.get("/Matrix", _ONE))
            again = self._forms.get(id(thing))
            if again is not None:
                again.fixed = True          # drawn more than once: a change in it would show in both places
            resources = thing.get("/Resources")
            inner = _Stream(ContentStream(thing, self.writer), resources.get_object() if resources is not None else stream.resources,
                            (thing, things, NameObject(name)), fixed=again is not None, above=stream)
            self._forms[id(thing)] = inner
            self.streams.append(inner)
            within = _times(matrix, ctm)
            if "/BBox" in thing:
                x0, y0, x1, y1 = (float(x) for x in thing["/BBox"])
                clip = (_cut(clip[0], _around([_times((1, 0, 0, 1, x, y), within)[4:] for x in (x0, x1) for y in (y0, y1)])), clip[1])
            self._walk(inner, within, depth + 1, [*path, str(name)], clip, paint, states, pens, off)


def _raw(item) -> bytes:
    if isinstance(item, bytes):
        return bytes(item)
    got = getattr(item, "original_bytes", None)
    return got if got is not None else str(item).encode("latin-1", "replace")


class _Row:
    """Letters that stand next to each other on one line."""

    def __init__(self, letters: list) -> None:
        self.cells: list = []           # (letter or None for a gap, its text)
        last, reach = None, 0.0
        for g in letters:
            # From the farthest letter, not the last: a sign set over a letter ends before that does, and is no word's end.
            if last is not None and last.text != " " and g.text != " " and g.u - reach > 0.17 * g.look.tall:
                self.cells.append((None, " "))
            for ch in _split(g.text):
                self.cells.append((g, ch.translate(_RAISED if g.level > 0 else _LOWERED) if g.level else ch))
            reach = g.end if last is None else max(reach, g.end)
            last = g
        while self.cells and self.cells[-1][1].isspace():
            self.cells.pop()
        while self.cells and self.cells[0][1].isspace():
            self.cells.pop(0)
        inked = [g for g, _ in self.cells if g is not None]
        self.all = letters
        self.ok = bool(inked)
        # Which letters stood next to each other: those keep their distance.
        self.beside = {(id(a), id(b)) for a, b in zip(inked, inked[1:])}
        if inked:
            self.left, self.right = min(g.u for g in inked), max(g.end for g in inked)
            level = [g for g in inked if not g.level] or inked
            sizes = sorted(g.look.tall for g in level)
            self.size = sizes[len(sizes) // 2]
            levels = sorted(g.v for g in level)
            self.v = levels[len(levels) // 2]
            self.turn = inked[0].turn
            self.rtl = 2 * sum(1 for _, ch in self.cells if _RTL.match(ch)) > sum(1 for _, ch in self.cells if ch.isalpha())
            if self.rtl:
                self.cells = _as_read(self.cells)
            self.text = "".join(ch for _, ch in self.cells)

    @property
    def edge(self) -> float:
        """Where its lines begin."""
        return -self.right if self.rtl else self.left


def _as_read(cells: list) -> list:
    """The cells of a line that is read from the right, first letter first. Numbers and Latin words in it still run from the left."""
    groups: list = []
    for cell in cells:
        if groups and cell[0] is not None and groups[-1][0][0] is cell[0]:
            groups[-1].append(cell)
        else:
            groups.append([cell])
    groups.reverse()
    ahead = [any(ch.isalnum() and (ch.isdigit() or not _RTL.match(ch)) for _, ch in g) for g in groups]
    out, i = [], 0
    while i < len(groups):
        j = i
        if ahead[i]:
            k = i
            while k < len(groups) and (ahead[k] or all(ch in " .,:/-+%" for _, ch in groups[k])):
                if ahead[k]:
                    j = k
                k += 1
        out += [cell for g in reversed(groups[i:j + 1]) for cell in g]
        i = j + 1
    return out


def _split(text: str) -> str:
    """A letter that is two (ﬁ) as the two."""
    import unicodedata
    return unicodedata.normalize("NFKC", text) if len(text) == 1 and "\ufb00" <= text <= "\ufb06" else ("\ufffd" if not text else text)


class _Paragraph:
    def __init__(self, page: _Page, rows: list, right: float) -> None:
        self.page, self.rows, self.right = page, rows, right
        self.cells: list = []           # (letter or None, its text, the row it is on)
        for n, row in enumerate(rows):
            if n and not (_ALONE.match(row.cells[0][1]) or _ALONE.match(self.cells[-1][1])):
                self.cells.append((None, "\n", n))
            self.cells += [(g, ch, n) for g, ch in row.cells]
        self.was = "".join(ch for _, ch, _ in self.cells)
        self.left = rows[0].left
        self.rest = min((r.left for r in rows[1:]), default=self.left)
        self.size = rows[0].size
        steps = [a.v - b.v for a, b in zip(rows, rows[1:])]
        self.step = sum(steps) / len(steps) if steps else 1.25 * self.size
        self.rtl = any(r.rtl for r in rows)
        if self.rtl:
            self.left = self.rest = min(r.left for r in rows)       # its last line ends short on the left
        dots = list(_LEADER.finditer(self.was)) if len(rows) == 1 else []
        self.dots = dots[0].span() if len(dots) == 1 else None
        self.shown = self.was               # a hundred dots tell nobody anything: five stand for them
        if self.dots:
            a, b = self.dots
            self.shown = self.was[:a] + 5 * self.was[a] + self.was[a:b][len(self.was[a:b].rstrip()):] + self.was[b:]
        body = [r.right for r in rows[:-1]]
        # Both edges straight: the gaps between the words were stretched.
        self.straight = bool(body) and max(body) - min(body) < 1.5 and (len(body) >= 2 or _stretched(rows[0]))
        self.align = "left"


def _blank(look: _Look) -> float:
    """How wide a space is, as the font has it."""
    code = look.font.back.get(" ")
    wide = look.font.width(code) * look.size * look.scale * look.across if code is not None else 0
    return wide if 0.15 * look.tall < wide < 0.7 * look.tall else 0.26 * look.tall


def _gap_after(letter: _Letter, row: _Row) -> float:
    """The room between a word's last letter and the next word, on the page as it was."""
    inked = [g for g, ch in row.cells if g is not None and not ch.isspace()]
    after = next((b for a, b in zip(inked, inked[1:]) if a is letter), None)
    return after.u - letter.end if after is not None else 0.0


def _stretched(row: _Row) -> bool:
    ends = [a for (a, was), (_, ch) in zip(row.cells, row.cells[1:]) if ch.isspace() and a is not None and not was.isspace()]
    gaps = sorted(_gap_after(g, row) / _blank(g.look) for g in ends)
    return bool(gaps) and gaps[len(gaps) // 2] > 1.05


def _rows(page: _Page) -> list:
    out = []
    for turn in {g.turn for g in page.letters}:
        letters = sorted((g for g in page.letters if g.turn == turn), key=lambda g: (-g.v, g.u))
        bands: list = []
        runs: list = []
        rules = (_along(turn, r) for r in page.rules) if turn in _SQUARE else ()
        borders = sorted((x0, min(y0, y1), max(y0, y1)) for x0, y0, x1, y1 in rules if abs(x0 - x1) < 0.5)
        for g in letters:
            if bands and abs(bands[-1][0] - g.v) <= 0.3 * min(g.look.tall, bands[-1][1]):
                bands[-1][2].append(g)
            else:
                bands.append([g.v, g.look.tall, [g]])
        for _, _, band in bands:
            band.sort(key=lambda g: g.u)
            row: list = []
            for g in band:
                # Bold made by drawing twice, a hair apart: one letter, not two.
                same = next((o for o in row[-3:] if o.text == g.text and abs(o.u - g.u) < 0.12 * g.look.tall), None)
                if same is not None:
                    if g.order > same.order:            # the one on top is the word, the other its shadow
                        row[row.index(same)] = g
                        g.twins, same.twins = [same, *same.twins], []
                    else:
                        same.twins.append(g)
                    continue
                end = max(o.end for o in row[-3:]) if row else g.u
                tall = max(g.look.tall, row[-1].look.tall) if row else 0.0
                # A first letter three lines high is no part of the line it stands on.
                big = row and max(g.look.tall, row[-1].look.tall) > 2.2 * min(g.look.tall, row[-1].look.tall)
                # Two cells of a table, each cut off at its own edge: "furniture and" stood right against "1,200.00".
                if row and row[-1].clip != g.clip and not (_inside(g, row[-1].clip) and _inside(row[-1], g.clip)):
                    big = True
                if row and (big or g.u - end > 1.25 * tall or g.u - end > 0.5 * tall and _between(borders, end, g.u, g.v, tall)):
                    runs.append(row)
                    row = []
                row.append(g)
            runs.append(row)
        out += [_Row(run) for run in _with_raised(runs) if run]
    return [r for r in out if r.ok and r.text.strip()]


def _numbered(row: _Row) -> bool:
    """A line of a form: 35b, a wide gap, and what it asks for."""
    word = row.text.split(" ")[0]
    return len(word) <= 4 and re.search(r"\d", word) is not None and _gap_after(row.cells[len(word) - 1][0], row) > 0.9 * row.size


def _ruled_off(level: list, over: _Row, under: _Row) -> bool:
    """Whether a line is drawn between these two rows that isn't the upper one's underline: a table begins under its caption."""
    left, right = max(over.left, under.left), min(over.right, under.right)
    for y, x0, x1 in level[bisect.bisect_left(level, (under.v + 0.55 * under.size,)):bisect.bisect_right(level, (over.v - 0.03 * over.size,))]:
        if min(x1, right) - max(x0, left) > 0.6 * (right - left) and (
                x0 < over.left - 0.5 * over.size or x1 > over.right + 0.5 * over.size or y < over.v - 0.35 * over.size):
            return True
    return False


def _between(borders: list, left: float, right: float, v: float, tall: float) -> bool:
    """Whether an upright line parts these two words: a box on a form stood 8 points from the line beside it."""
    for x, low, top in borders[bisect.bisect_left(borders, (left - 0.5,)):bisect.bisect_right(borders, (right + 0.5,))]:
        if low < v + 0.1 * tall and top > v + 0.6 * tall and top - low > 1.45 * tall:
            return True
    return False


def _with_raised(runs: list) -> list:
    """The small letters beside a word, above or under its line, put with that word: the 4 of 10⁴ stayed where it was
    when the words around it moved (2026-12-30, a paper from arXiv)."""
    tall = [max((g.look.tall for g in run), default=0) for run in runs]
    order = sorted(range(len(runs)), key=lambda n: runs[n][0].v)
    levels = [runs[n][0].v for n in order]
    for n, small in enumerate(runs):
        if len(small) > 40:
            continue
        chunks: list = []
        for g in small:
            if chunks and g.text != " " and g.u - chunks[-1][-1].end < 0.17 * g.look.tall:
                chunks[-1].append(g)
            elif g.text != " ":
                chunks.append([g])
        for chunk in chunks:
            v, size = chunk[0].v, max(g.look.tall for g in chunk)
            near = order[bisect.bisect_left(levels, v - 1.2 * size):bisect.bisect_right(levels, v + 1.2 * size)]
            for m in near:
                run, big = runs[m], tall[m]
                if m == n or not run or not 0.4 * big < size < 0.85 * big or not -0.62 * big <= run[0].v - v <= 0.35 * big or abs(run[0].v - v) < 0.08 * big:
                    continue
                before = [g for g in run if g.u < chunk[0].u and g.text != " "]
                after = next((g for g in run if g.u >= chunk[0].u and g.text != " "), None)
                if before and -0.15 * big <= chunk[0].u - before[-1].end <= 0.35 * big and (after is None or after.u >= chunk[-1].end - 0.15 * big):
                    for g in chunk:
                        g.level = 1 if v > run[0].v else -1
                        small.remove(g)
                    run += chunk
                    run.sort(key=lambda g: g.u)
                    break
    return [run for run in runs if any(g.text != " " for g in run)]


def _labelled(row: _Row) -> bool:
    """Whether it begins like "Customer: …", and not in the middle of a sentence that has a colon further on."""
    label = re.match(r"(?:\w\s)?([^\W\d_])(?:(?![.!?]\s)[^:]){0,31}:(?:\s|$)", row.text)
    return label is not None and not label[1].islower()


def _paragraphs(page: _Page) -> list:
    rows = sorted(_rows(page), key=lambda r: (r.turn, -round(r.v, 1), r.left))
    steps = sorted(a.v - b.v for a, b in zip(rows, rows[1:]) if a.turn == b.turn and 0.7 * a.size < a.v - b.v and abs(a.size - b.size) < 0.1 * a.size)
    usual = steps[len(steps) // 2] if len(steps) > 4 else 0.0
    taken: set = set()
    reach: dict = {}
    level = sorted(page.level)
    # What has a number of its own to the left starts there, as in a table or on a form.
    marks = [r for r in rows if len(r.text) <= 4 and re.search(r"\d", r.text) and r.text.strip("()[].").isalnum()]
    headed = {id(r) for r in rows for m in marks if m is not r and m.turn == r.turn and abs(m.v - r.v) < 0.2 * r.size and 0 < r.left - m.right < 6 * r.size}
    out = []
    for row in rows:
        if id(row) in taken:
            continue
        run = [row]
        taken.add(id(row))
        while True:
            last = run[-1]
            below = [r for r in rows if id(r) not in taken and r.turn == last.turn
                     # Further apart only where the whole page is set that wide: the double spacing of a press release.
                     and (0.7 * last.size < last.v - r.v < 2.0 * last.size or last.v - r.v < 2.7 * last.size and abs(last.v - r.v - usual) < 0.1 * last.size)
                     and abs(r.size - last.size) < 0.1 * last.size
                     and not _LEADER.search(last.text) and not _LEADER.search(r.text) and r.rtl == last.rtl and not re.match(r"[•●○▪■◦‣] ", r.text)
                     and not _numbered(r) and id(r) not in headed and not (r.turn == (1.0, 0.0) and _ruled_off(level, last, r))
                     and (abs(r.edge - last.edge) < 0.6 * last.size if len(run) > 1 else -3.2 * last.size < r.edge - last.edge < 3.2 * last.size
                          or abs((r.left + r.right) - (last.left + last.right)) < last.size
                          # A deep first line, when both reach the same right edge.
                          or -7 * last.size < r.edge - last.edge < 0 and abs(r.right - last.right) < 1)
                     and r.left < last.right and r.right > last.left
                     and (len(run) < 2 or abs((last.v - r.v) - (run[-2].v - last.v)) < 0.18 * last.size)]
            if not below:
                break
            run.append(max(below, key=lambda r: (r.v, -abs(r.left - last.left))))
            taken.add(id(run[-1]))
        # A line that had room for the next one's first word was ended on purpose.
        right, left = max(*(r.right for r in run), reach.get(id(row), 0.0)), min(r.left for r in run)
        part = [run[0]]
        for r in run[1:]:
            last = part[-1]
            word = r.text[0] if _ALONE.match(r.text) else r.text.split(" ")[0]
            wide = sum(g.end - g.u for g, _ in r.cells[:len(word)] if g is not None)
            room = last.left - left if last.rtl else right - last.right
            full = 0.2 * last.size + wide > room - 0.5 * last.size and len(last.text) > 24
            # Or one kept from ending in "at the rate of" and starting with "2 percent": long, and in the middle of a sentence.
            full = full or len(last.text) > 60 and room < 0.1 * (right - left) and re.search(r"[a-z,]$", last.text) is not None and not _BULLET.fullmatch(word)
            # In a list of short lines the longest always looks full: an address, or program code.
            sole = len(run) > 3 and sum(1 for x in run if x.right > right - 3 * last.size) < 2 and not r.text[0].islower()
            code = last.cells[0][0].look.font.fixed and re.search(r"[;{}]$|\s=\s|\w\(", last.text)
            # "Invoice number: …" over "Customer: …": two things, not one that goes on, and they were set as one line.
            if not full or sole or code or _labelled(r) and _labelled(part[0]):
                break
            part.append(r)
        # The rest starts again: entry [2] of a list had been taken with [1], and its own second line was left alone.
        for r in run[len(part):]:
            taken.discard(id(r))
            reach[id(r)] = right
        out.append(_Paragraph(page, part, right if len(part) > 1 else 0))
    for p in out:
        p.align = _alignment(p, rows, page)
    return sorted(out, key=lambda p: (p.rows[0].turn != (1.0, 0.0), -round(p.rows[0].v), p.left))


def _alignment(p: _Paragraph, rows: list, page: _Page) -> str:
    """Whether a changed line starts, ends or centres where it did: a column of numbers lines up on the right."""
    first = p.rows[0]
    if first.rtl and len(p.rows) == 1 and abs((first.left + first.right) / 2 - (page.box[0] + page.box[2]) / 2) > 2:
        return "right"
    if len(p.rows) > 1:
        middles = [r.left + r.right for r in p.rows]
        lefts = [r.left for r in p.rows[1:]]
        return "centre" if max(middles) - min(middles) < 2 and max(lefts + [first.left]) - min(lefts + [first.left]) > 3 else "left"
    near = [r for r in rows if r is not first and r.turn == first.turn and abs(r.v - first.v) < 4 * first.size and abs(r.v - first.v) > 0.5 * first.size]
    lefts, rights = [abs(r.left - first.left) < 1 for r in near], [abs(r.right - first.right) < 1 for r in near]
    if any(b and not a for a, b in zip(lefts, rights)) or any(rights) and re.fullmatch(r"[\W\d]+", first.text):
        return "right"          # 300 over 1,250 over 1,550: the last two share both edges, the first says which counts
    if any(lefts):
        return "left"
    if first.turn == (1.0, 0.0):
        if abs((first.left + first.right) / 2 - (page.box[0] + page.box[2]) / 2) < 2:
            return "centre"
    return "left"


class PdfChange(_Shared):
    def __init__(self, filename: str) -> None:
        from pypdf import PdfReader, PdfWriter

        self.filename = filename
        if not os.path.isfile(filename):
            raise ValueError(f"There is no file {filename!r} here.")
        try:
            reader = PdfReader(filename)
            if reader.is_encrypted and not reader.decrypt(""):
                raise ValueError(f"{filename} has a password. Ask for a copy without one.")
            self.writer = PdfWriter(clone_from=reader)
            if not self.writer.pages:
                raise KeyError("no pages")
        except ValueError:
            raise
        except Exception as exc:        # noqa: BLE001 - said in words
            raise ValueError(f"{filename} can't be opened: it is damaged, or no PDF. Ask for it again.") from exc
        self._olds: list = []
        fonts: dict = {}
        self.pages = [_Page(p, self.writer, fonts) for p in self.writer.pages]
        for page in self.pages:
            page.others = self.pages
        self.lines, self.pictures = [], []
        self._drawn: list = []          # (page number, function that draws on a reportlab canvas)
        for n, page in enumerate(self.pages, 1):
            for p in _paragraphs(page):
                self.lines.append([len(self.lines) + 1, p.shown, p, n])
            page.pictures.sort(key=lambda x: (-x[1][3], x[1][0]))
            self.pictures += [(n, *x) for x in page.pictures]
        self.fields = self._filled_in()
        ends = sum(len(re.findall(r"[a-z]-\n[a-z]", t)) for _, t, *_ in self.lines)
        self._begin()
        self._cuts_words = ends >= 3    # a file that divides words at a line's end; else that hyphen is the word's own

    def show(self, find: str = "", start: int = 1, most: int = 150) -> str:
        text = str(self._no_text() or super().show(find, start, most))
        if not find or any(find.lower() in value.lower() for value in self.fields.values()):
            text += "".join(f"\n[form field {name!r}]  {value}" for name, value in self.fields.items() if value)
        if find or not self.pictures:
            return text
        return text + "\n" + "\n".join(f"[picture {i}]  page {n}, {b[2] - b[0]:.0f} x {b[3] - b[1]:.0f} points, {float(b[1]):.0f} from the bottom"
                                       for i, (n, _, b, *_) in enumerate(self.pictures[:40], 1))

    def _row(self, line) -> str:
        return f"{line[0]}  {line[1].replace('-' + chr(10), '-').replace(chr(10), ' ')}   (page {line[3]})"

    def _filled_in(self) -> dict:
        """What is typed into the fields of a form. It isn't on the page, and was neither shown nor found."""
        if "/AcroForm" not in self.writer.root_object:
            return {}
        try:
            return {name: str(f.get("/V") or "") for name, f in (self.writer.get_fields() or {}).items() if f.get("/FT") == "/Tx"}
        except Exception:               # noqa: BLE001 - a broken form: the page is still read
            return {}

    def _other_texts(self) -> "list[str]":
        return list(self.fields.values())

    def _no_text(self) -> "ValueError | None":
        if self.lines:
            return None
        if any(p.hidden for p in self.pages) or self.pictures:
            return ValueError(f"{self.filename} is a scan: its words are part of a picture, so they can't be changed. "
                              "If you were given its words (read_asset gives them), make a new document with those, and tell the person that "
                              "it is a new one. If not, tell them that the scan can't be read. Never guess what it says.")
        return ValueError(f"There is no text in {self.filename}.")

    def replace(self, old: str, new: str) -> "PdfChange":
        """`old` becomes `new` on every page, and in the fields of a form."""
        if (bad := self._no_text()) and not any(self.fields.values()):
            raise bad
        try:
            whole = self._spelled(old)
        except ValueError as note:
            if self.fields:
                raise ValueError(f"{note}\nIt also has form fields: fill those with pypdf's update_page_form_field_values.") from None
            raise
        for line in self.lines:
            line[1], n = _swap(line[1], old, new, whole)
            if n:
                self._changed(line, n)
        typed = {}
        for name, value in self.fields.items():
            text, n = _swap(value, old, new, whole)
            if n:
                typed[name] = self.fields[name] = text
                self._changed(times=n)
        for page in self.writer.pages if typed else ():
            if "/Annots" in page:
                self.writer.update_page_form_field_values(page, typed, auto_regenerate=False)
        self._olds.append((old, whole))
        return self

    def write(self, line: "int | str", text: str) -> "PdfChange":
        """A whole line or paragraph says `text` now, in the room it has."""
        if (bad := self._no_text()):
            raise bad
        found, text = self._line(line), " ".join(str(text).split())
        if text != " ".join(found[1].split()):
            found[1] = text
            self._changed(found)
        return self

    def remove(self, line: "int | str") -> "PdfChange":
        """Take a line or paragraph out. What is under it stays where it is."""
        found = self._line(line)
        self._taken += self._weight(found[1])
        found[1] = ""
        self._touched = [t for t in self._touched if t is not found]
        self._changed()
        return self

    def add(self, *_a, **_k):
        raise ValueError("A PDF has no room that opens up by itself. Put a picture or a few words in an empty place with "
                         "place('logo.png', page=1, at='top right', width_cm=4), or make a new document.")

    _SPOTS = ("top left", "top", "top right", "middle", "bottom left", "bottom", "bottom right")

    def place(self, what: str, page: int = 1, at: str = "top right", width_cm: float = 4, over: bool = False) -> "PdfChange":
        """A picture, or a few words, in a corner of a page: 'top left', 'top', 'top right', 'middle', 'bottom left', 'bottom', 'bottom right'.
        `over=True` puts it over what is there, as a stamp."""
        self._count_page(page)
        mine = self.pages[page - 1]
        x0, y0, x1, y1 = mine.box
        # As it is looked at: a page stored on its side is turned first, and "top right" is the top right that is seen.
        turned = int(self.writer.pages[page - 1].get("/Rotate", 0) or 0) % 360
        wide, tall = (y1 - y0, x1 - x0) if turned in (90, 270) else (x1 - x0, y1 - y0)
        to = {90: (0, 1, -1, 0, x1, y0), 180: (-1, 0, 0, -1, x1, y1), 270: (0, -1, 1, 0, x0, y1)}.get(turned, (1, 0, 0, 1, x0, y0))
        picture = os.path.isfile(what)
        if picture:
            from reportlab.lib.utils import ImageReader

            image = ImageReader(_ready(what))
            w, h = image.getSize()
            broad = min(width_cm * 28.35, wide - 72)
            high = broad * h / w
        else:
            from reportlab.pdfbase.pdfmetrics import stringWidth

            font = _stand_in(_PLAIN, what)
            broad, high = stringWidth(what, font, 11), 11
        a, b, c, d, e, f = to
        back = lambda box: _around([((x - e) * a + (y - f) * b, (x - e) * c + (y - f) * d) for x, y in (box[:2], box[2:])])          # noqa: E731
        there = [back(box) for box in ((g.x - 0.3 * g.look.tall, g.y - 0.4 * g.look.tall, g.x + 0.3 * g.look.tall, g.y + 0.4 * g.look.tall)
                                       for g in mine.letters if g.text.strip())]
        there += [back(box) for box in (*(x[1] for x in mine.pictures), *mine.fields) if (box[2] - box[0]) * (box[3] - box[1]) < 0.8 * wide * tall]
        there += [box for n, box in getattr(self, "_put", []) if n == page]

        def spot(at: str) -> tuple:
            x = 36 if "left" in at else wide - 36 - broad if "right" in at else (wide - broad) / 2
            y = tall - 36 - high if "top" in at else 36 if "bottom" in at else (tall - high) / 2
            return x, y, x + broad, y + high
        free = lambda box: not any(q[0] < box[2] and q[2] > box[0] and q[1] < box[3] and q[3] > box[1] for q in there)          # noqa: E731
        box = spot(at)
        if not over and not free(box):
            others = [name for name in self._SPOTS if free(spot(name))]
            raise ValueError(f"There are words or a picture at the {at} of page {page} already. "
                             + (f"Free at this size: {', '.join(others)}. " if others else "Nothing is free at this size. ")
                             + "Take one of these, make it smaller with width_cm, or put it over them, as a stamp, with over=True.")
        self._put = [*getattr(self, "_put", []), (page, box)]

        def draw(canvas) -> None:
            canvas.transform(*to)
            if picture:
                canvas.drawImage(image, box[0], box[1], broad, high, mask="auto")
            else:
                canvas.setFont(font, 11)
                canvas.drawString(box[0], box[1], what)
        self._drawn.append((page, draw))
        self._changed()
        return self

    def _count_page(self, page: int) -> None:
        if not 1 <= int(page) <= len(self.pages):
            raise ValueError(f"There is no page {page}: {self.filename} has {len(self.pages)}.")

    def picture(self, number: int, path: str) -> "PdfChange":
        """Another picture in the place of picture `number`, whole, with white where its shape differs."""
        from PIL import Image
        from pypdf import PdfWriter

        page, key, box, things, name, lin = self.pictures[self._count(number, len(self.pictures))]
        with Image.open(_ready(path)) as im:
            im = im.convert("RGBA")
            flat = Image.new("RGB", im.size, "white")
            flat.paste(im, mask=im.getchannel("A"))
        # The old one may be stored on its side or upside down, and turned as it is drawn. So is the new one, then.
        turned = math.radians(int(self.writer.pages[page - 1].get("/Rotate", 0) or 0))
        look = lambda x, y: (round(x * math.cos(turned) + y * math.sin(turned), 3), round(y * math.cos(turned) - x * math.sin(turned), 3))          # noqa: E731
        side = lambda x, y: (int(math.copysign(1, x)), 0) if abs(x) >= abs(y) else (0, int(math.copysign(1, y)))          # noqa: E731
        T = Image.Transpose
        way = {((-1, 0), (0, 1)): T.FLIP_LEFT_RIGHT, ((1, 0), (0, -1)): T.FLIP_TOP_BOTTOM, ((-1, 0), (0, -1)): T.ROTATE_180, ((0, 1), (-1, 0)): T.ROTATE_270,
               ((0, -1), (1, 0)): T.ROTATE_90, ((0, 1), (1, 0)): T.TRANSVERSE, ((0, -1), (-1, 0)): T.TRANSPOSE}.get((side(*look(*lin[:2])), side(*look(*lin[2:]))))
        if way is not None:
            flat = flat.transpose(way)
        shape = max(0.01, math.hypot(*lin[:2]) / max(0.01, math.hypot(*lin[2:])))
        w, h = max(flat.width, round(flat.height * shape)), max(flat.height, round(flat.width / shape))
        sheet = Image.new("RGB", (w, h), "white")
        sheet.paste(flat, ((w - flat.width) // 2, (h - flat.height) // 2))
        buf = io.BytesIO()
        sheet.save(buf, "PDF", quality=92)
        made = PdfWriter(clone_from=io.BytesIO(buf.getvalue())).pages[0]["/Resources"]["/XObject"]
        new = next(iter(made.values())).get_object().clone(self.writer)
        things[name] = getattr(new, "indirect_reference", None) or self.writer._add_object(new)
        self._changed()
        return self

    def _picture_files(self):
        from pypdf import PdfReader

        pages = PdfReader(self.filename)
        if pages.is_encrypted:
            pages.decrypt("")
        for n, key, *_ in self.pictures:
            images = pages.pages[n - 1].images
            try:
                image = images[key[0] if len(key) == 1 else list(key)]
                data, end = image.data, os.path.splitext(image.name)[1].lower() or ".png"
                if end not in (".png", ".jpg", ".jpeg", ".gif"):
                    buf = io.BytesIO()
                    image.image.convert("RGB").save(buf, "PNG")
                    data, end = buf.getvalue(), ".png"
            except Exception:                                   # noqa: BLE001 - a kind nothing here reads: the others still come
                continue
            yield data, end

    # ── putting it back ──────────────────────────────────────────────────────
    def save(self, filename: "str | None" = None) -> str:
        """Under the same name unless another is given: the person can go back to the version before."""
        target = filename or self.filename
        self._check(target)
        had = len(self.pictures)
        changed = [line for line in self.lines if line[1] != line[2].shown]
        fonts: dict = {}
        for page in self.pages:
            mine = [line for line in changed if line[2].page is page]
            if mine:
                self._redraw(page, mine, fonts)
        for n in sorted({n for n, _ in self._drawn}):
            self._overlay(n, [draw for m, draw in self._drawn if m == n])
        # What was taken out isn't left lying in the file. Only that: two layers of one name are alike, and were made one.
        clean = self.writer.compress_identical_objects
        clean(**({"remove_duplicates": False} if "remove_duplicates" in inspect.signature(clean).parameters else {"remove_identicals": False}))
        signed = self.writer.root_object.get("/AcroForm")
        signed = signed is not None and int(signed.get_object().get("/SigFlags", 0) or 0) & 1
        with open(target, "wb") as f:
            self.writer.write(f)
        done, touched, inside, still = self.changes, self._touched, self._inside, self._still()
        self.__init__(target)               # what is changed after this is changed in what was just saved
        after, self.changes, self._touched, self._inside, self.saved = len(self.pictures), done, touched, inside, True
        said = self._said(target, had, after, (". It was signed, and a changed file's signature no longer holds: say so" if signed else "") + still)
        self._begin()
        return said

    def _still(self) -> str:
        """Old words that are in the file and not seen: under a black bar, in a layer that is off, behind a scan."""
        left: dict = {}
        for n, page in enumerate(self.pages, 1):
            if self._olds and page.unseen:
                texts = [r.text for r in _rows(types.SimpleNamespace(letters=page.unseen, rules=[]))]
                for old, whole in self._olds:
                    if any(_places(t, old, whole) for t in texts):
                        left.setdefault(old, []).append(str(n))
        return "".join(f"\nStill in the file, out of sight (under a drawn box, in a layer that is switched off, or behind a scan): {old!r} on page "
                       f"{', '.join(pages[:8])}. It can't be changed here, and can be copied out of the file: tell the person."
                       for old, pages in left.items())

    def _overlay(self, number: int, draws: list) -> None:
        from pypdf import PdfReader
        from reportlab.pdfgen import canvas

        page = self.writer.pages[number - 1]
        box = page.mediabox
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(float(box.right), float(box.top)))
        for draw in draws:
            c.saveState()
            draw(c)
            c.restoreState()
        c.showPage()
        c.save()
        top = PdfReader(io.BytesIO(buf.getvalue())).pages[0]
        for name in ("mediabox", "cropbox", "trimbox", "bleedbox", "artbox"):
            setattr(top, name, box)
        page.merge_page(top)

    def _redraw(self, page: _Page, lines: list, fonts: dict) -> None:
        from pypdf.generic import ArrayObject, ByteStringObject, ContentStream, DictionaryObject, FloatObject, NameObject, NumberObject, StreamObject

        new_ops: list = []
        apart: list = []
        for n, text, p, number in lines:
            setter = _Setter(p, text, self._cuts_words, n)
            gone, runs = setter.set()
            setter.move_marks(gone)
            for g in gone:
                for one in (g, *g.twins):
                    if one.look.home.fixed:
                        raise ValueError(f"Line {n} is drawn in several places at once, so it can't be changed on its own. Leave it, or make a new document.")
                    one.look.home.out.setdefault(one.op, {})[(one.item, one.at)] = one
            for run in runs:
                (apart if run["other"] else new_ops).append(run)

        for stream in page.streams:
            if stream.out or stream.swap:
                stream.content.operations = [one for i, was in enumerate(stream.content.operations)
                                             for one in (self._without(was, stream.out[i]) if i in stream.out else stream.swap.get(i, [was]))]

        def packed(content, about=None):
            out = StreamObject()
            out.update(about or {})
            out.set_data(content.get_data())
            return self.writer._add_object(out.flate_encode())

        def add(kind: str, thing) -> NameObject:
            """`thing` among the page's own resources, whatever drawing it came from."""
            shelf = page.streams[0].own().get(kind)
            if shelf is None:
                shelf = DictionaryObject()
                page.streams[0].own()[NameObject(kind)] = shelf
            shelf = shelf.get_object()
            key = (kind, id(shelf), getattr(thing, "idnum", None) or id(thing))
            if key not in fonts:
                fonts[key] = NameObject(f"/Pnx{len(fonts)}x{len(shelf)}")
                shelf[fonts[key]] = thing
            return fonts[key]

        f = lambda x: FloatObject(round(x, 5))          # noqa: E731

        def painted(look: _Look) -> list:
            out = []
            for args, op, home in (*look.states, *look.paint, *look.pen):
                if args and isinstance(args[-1], NameObject) and op in (b"sc", b"scn", b"SC", b"SCN"):
                    pattern = _shelf(home, "/Pattern", args[-1])
                    if pattern is not None and home is page.streams[0]:         # a gradient lies on the page, wherever the words are
                        out.append(([*args[:-1], add("/Pattern", home.resources["/Pattern"].get_object().raw_get(args[-1]))], op))
                    else:                                                       # in a drawing it lies in that: one colour of it, then
                        out.append(([FloatObject(round(x, 3)) for x in _rgb([(args, op.lower(), home)])], b"rg" if op.islower() else b"RG"))
                    continue
                kind = {b"cs": "/ColorSpace", b"CS": "/ColorSpace", b"gs": "/ExtGState"}.get(op, "/None")
                shelf = home.resources.get(kind)
                if shelf is not None and args and args[0] in shelf.get_object():
                    raw = shelf.get_object().raw_get(args[0])
                    if op == b"gs" and "/SMask" in raw.get_object() and raw.get_object()["/SMask"] != "/None":
                        continue
                    out.append(([add(kind, raw)], op))
                elif op != b"gs":
                    out.append(([f(x) if type(x) is float else x for x in args], op))
            return out

        drawn: list = []
        for run in new_ops:
            look = run["look"]
            items = ArrayObject()
            for item in run["items"]:
                items.append(ByteStringObject(item) if isinstance(item, bytes) else f(item))
            drawn += [([], b"q"), *painted(look), ([], b"BT"),
                      ([add("/Font", look.font.ref), f(look.size)], b"Tf"), ([f(look.gap)], b"Tc"), ([f(0)], b"Tw"), ([f(look.scale * 100)], b"Tz"),
                      ([NumberObject(look.mode if look.mode < 3 else 0)], b"Tr"), ([f(x) for x in run["at"]], b"Tm"), ([items], b"TJ"), ([], b"ET"), ([], b"Q")]

        first = page.streams[0]
        for stream in reversed(page.streams[1:]):           # one drawn in another is done before that one
            if stream.out or stream.swap or stream._own is not None:
                thing, things, name = stream.put
                about = {k: thing.raw_get(k) for k in thing if k not in ("/Filter", "/DecodeParms", "/Length")}
                if stream._own is not None:
                    about[NameObject("/Resources")] = stream._own
                stream.above.own()[NameObject("/XObject")][name] = packed(stream.content, about)
        if first._own is not None:
            page.page[NameObject("/Resources")] = page.resources = first._own
        ops = first.content.operations
        depth = low = 0
        for _, op in ops:
            depth += (op == b"q") - (op == b"Q")
            low = min(low, depth)
        whole = ContentStream(None, self.writer)
        # One Q too many took back the q around it, and the new words stood somewhere else.
        whole.operations = [*[([], b"q")] * (1 - low), *ops, *[([], b"Q")] * (1 - low + depth), *drawn]
        # Not replace_contents(): it empties the old stream, and another page may be drawn from the same one.
        page.page[NameObject("/Contents")] = packed(whole)
        if apart:
            number = self.pages.index(page) + 1
            self._overlay(number, [self._writer_of(run) for run in apart])

    @staticmethod
    def _without(operation, letters: dict) -> list:
        """A text instruction with some letters taken out and the room they took left, so the rest stays put."""
        from pypdf.generic import ArrayObject, ByteStringObject, FloatObject

        args, op = operation
        items = list(args[0]) if op == b"TJ" else [args[-1]]
        size = next(iter(letters.values())).look.font.size
        out = ArrayObject()
        for j, item in enumerate(items):
            if isinstance(item, (int, float)):
                out.append(FloatObject(item))
                continue
            raw, keep = _raw(item), b""
            for k in range(0, len(raw) - size + 1, size):
                g = letters.get((j, k))
                if g is None:
                    keep += raw[k:k + size]
                    continue
                if keep:
                    out.append(ByteStringObject(keep))
                    keep = b""
                out.append(FloatObject(round(-(g.look.font.width(g.code) * 1000 + g.push), 4)))
            if keep:
                out.append(ByteStringObject(keep))
        # These two also go to the next line, and that has to go on happening.
        first = {b"'": [([], b"T*")], b'"': [([args[0]], b"Tw"), ([args[1]], b"Tc"), ([], b"T*")] if len(args) > 2 else []}.get(op, [])
        return [*first, ([out], b"TJ")]

    @staticmethod
    def _writer_of(run: dict):
        def draw(c) -> None:
            look, (a, b, *_, x, y) = run["look"], run["at"]
            c.setFillColorRGB(*_rgb(look.paint))
            clear = [float(state["/ca"]) for args, _, home in look.states if "/ca" in (state := _shelf(home, "/ExtGState", args[0]) or {})]
            if clear and clear[-1] < 1:
                c.setFillAlpha(clear[-1])
            c.translate(x, y)
            c.rotate(math.degrees(math.atan2(b, a)))
            c.setFont(run["other"], run["size"])
            c.drawString(0, 0, run["text"])
        return draw


def _worked(function, values: list) -> "list[float] | None":
    """What a colour's or a gradient's function gives for these values."""
    if isinstance(function, list):
        parts = [_worked(f.get_object(), values) for f in function]
        return [x for part in parts for x in part] if all(parts) else None
    kind, t = function.get("/FunctionType"), values[0] if values else 1.0
    if kind == 2:
        zero, one = ([float(x) for x in function.get(k, [d])] for k, d in (("/C0", 0), ("/C1", 1)))
        return [a + t ** float(function.get("/N", 1)) * (b - a) for a, b in zip(zero, one)]
    if kind == 3:
        inner = function["/Functions"]
        n = bisect.bisect_right([float(x) for x in function.get("/Bounds", [])], t)
        return _worked(inner[min(n, len(inner) - 1)].get_object(), [0.5])
    if kind == 0 and len(values) == 1 and int(function.get("/BitsPerSample", 8)) == 8:
        reach = [float(x) for x in function["/Range"]]
        many, data, at = len(reach) // 2, function.get_data(), round(t * (int(function["/Size"][0]) - 1))
        return [reach[2 * i] + data[at * many + i] / 255 * (reach[2 * i + 1] - reach[2 * i]) for i in range(many)]
    return None


def _rgb(paint: list) -> "tuple[float, float, float]":
    """The colour these instructions give, for words that are written with another font."""
    space = None
    for args, op, home in paint:
        if op == b"cs" and args:
            space = _shelf(home, "/ColorSpace", args[0])
    for args, op, home in reversed(paint):
        if op not in (b"g", b"rg", b"k", b"sc", b"scn"):
            continue
        v = [float(x) for x in args if isinstance(x, (int, float))]
        try:
            if op in (b"sc", b"scn") and args and isinstance(args[-1], str):
                shade = _shelf(home, "/Pattern", args[-1])["/Shading"].get_object()
                v = _worked(shade["/Function"].get_object(), [0.5]) or [0.0]
            elif op in (b"sc", b"scn") and isinstance(space, list) and space[0] in ("/Separation", "/DeviceN"):
                # Here 1 is all of the ink, and black words came out white.
                v = _worked(space[3].get_object(), v) or [1 - max(v)]
        except (TypeError, ValueError, IndexError, KeyError, AttributeError):
            v = [0.0]
        if len(v) in (1, 3, 4):
            v = [min(1.0, max(0.0, x)) for x in v]
            return (v[0],) * 3 if len(v) == 1 else tuple(v) if len(v) == 3 else tuple((1 - x) * (1 - v[3]) for x in v[:3])
    return 0.0, 0.0, 0.0


# How much smaller new words may get before they are too long: smaller than this showed beside the lines around it.
_SIZES = (1.0, 0.97, 0.94, 0.91, 0.88, 0.85)


class _Setter:
    """Sets a paragraph's new words into the room the old ones had."""

    def __init__(self, p: _Paragraph, new: str, cuts_words: bool, number: int) -> None:
        self.p, self.number = p, number
        self.cuts_words = cuts_words
        self.rows_hit: set = set()
        self.beside = set().union(*(r.beside for r in p.rows))
        self.marked: list = []              # (the letter kept or copied, its left, its right, how far up, what it says): for what underlines it
        # Letters that join are stored as finished shapes, often under the wrong names, so even words only moved came out
        # broken: 53 lines of an Arabic and a Hindi paper, 2026-12-30. Other words in their place are fine: a translation.
        if (m := _JOINED.search(new)):
            raise ValueError(f"Line {number} has {m.group()!r}, which belongs to a script whose letters join, stack or run from the right, and that can't be set "
                             "inside a PDF. Make a new Word document with Doc and put the pictures in with pictures_from().")
        if p.rtl and p.align == "right" and not _RTL.search(new):
            # Read from the left now, so it begins where the lines of its column end.
            row = p.rows[0]
            p.left = min(r.left for r in _rows_of(p.page) if r.rtl and abs(r.right - row.right) < 2 * p.size)
            p.align = "left"
        self.tail = None
        dots = re.search(r"(?:[.\u2026\u00b7_] {0,3}){4,}", new) if p.dots else None
        if dots:
            self.cells = self._match(new[:dots.start()], p.cells[:p.dots[0]])
            self.tail = self._match(new[dots.end():], p.cells[p.dots[1]:])
        else:
            self.cells = self._match(new, p.cells)

    def _match(self, new: str, cells: list) -> list:
        """[(the letter kept or None, ch, the look, the row it was on, the letter kept or the one it is made like)]"""
        a, b = _WORDS.findall("".join(ch for _, ch, _ in cells)), _WORDS.findall(new)
        at = [0]
        for w in a:
            at.append(at[-1] + len(w))
        # 104 written for 10⁴ is the same word, and stays raised.
        plain = lambda ws: [" " if w.isspace() else w.translate(_LEVEL) for w in ws]          # noqa: E731
        inked = [(i, g, r) for i, (g, ch, r) in enumerate(cells) if g is not None and not g.level and ch != " "]
        # A bullet has a font of its own, and words put where it stood would be drawn in that.
        bullet = _BULLET.fullmatch(self.p.rows[0].text.split(" ")[0])
        if bullet and cells is self.p.cells and len(inked) > len(bullet.group()) and not bullet.group()[0].isdigit():
            inked = inked[len(bullet.group()):]
        spare = next(((-1, g, r) for g, _, r in self.p.cells if g is not None), None)
        out: list = []
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, plain(a), plain(b), autojunk=False).get_opcodes():
            if op == "equal":
                out += [(g, " " if ch.isspace() else ch, g.look if g is not None else None, r, g) for g, ch, r in cells[at[i1]:at[i2]]]
                continue
            here = at[i1]
            # The look of what is replaced; of a word added, that of the one before it.
            like = next((x for x in inked if here <= x[0] < max(at[i2], here + 1)), None) if i2 > i1 else None
            like = like or next((x for x in reversed(inked) if x[0] < here), inked[0] if inked else spare)
            _, g, row = like
            self.rows_hit |= {cells[i][2] for i in range(at[i1], at[i2])} or {row}
            out += [(None, " " if ch.isspace() else ch, g.look, row, g) for ch in "".join(b[j1:j2])]
        return out

    def _measured(self, cells: list) -> list:
        """The words of these cells, measured. One that is `tight` has no room after it: a line may end there all the same."""
        out = []
        for word in self._words(cells):
            begin = 0
            for i in range(1, len(word) + 1):
                if i < len(word):
                    a, b = word[i - 1][1], word[i][1]
                    if not (_ALONE.match(a) or _ALONE.match(b)) or b in _NOT_FIRST or a in _NOT_LAST:
                        continue
                out.append({**self._measure(word[begin:i]), "tight": i < len(word), "after": word[i][0] if i < len(word) else None})
                begin = i
        return out

    def _words(self, cells: list) -> list:
        words, word = [], []
        for i, cell in enumerate(cells):
            g, ch, _, row, _ = cell
            if ch == " ":
                if word:
                    # A word cut in two at a line's end comes together again.
                    if self.cuts_words and len(word) > 1 and word[-1][1] in "-\u00ad" and word[-2][1].isalpha() and g is None \
                            and i + 1 < len(cells) and cells[i + 1][1].islower() and cells[i + 1][3] != word[-1][3]:
                        word.pop()
                        continue
                    if word[-1][1] in "-\u00ad" and i + 1 < len(cells) and g is None and cells[i + 1][3] != word[-1][3]:
                        continue
                    words.append(word)
                word = []
            else:
                word.append(cell)
        return words + ([word] if word else [])

    def _measure(self, word: list) -> dict:
        """A word as pieces to draw, with how wide each is."""
        looks = [c[2] for c in word]
        for i, look in enumerate(looks):
            looks[i] = look or next((x for x in looks if x is not None), self.p.rows[0].all[0].look)
        # A raised or lowered figure that is new: the plain one, small and off the line, as the file's own are drawn.
        lifts = [0.0] * len(word)
        for i, (g, ch, *_) in enumerate(word):
            if g is None and ord(ch) in _LEVEL:
                lifts[i] = (0.33 if ord(ch) in _RAISED.values() else -0.14) * looks[i].tall
                looks[i] = looks[i].at(0.7)
        said = [ch if g is not None else ch.translate(_LEVEL) for g, ch, *_ in word]
        for i, ch in enumerate(said):
            if word[i][0] is None and looks[i].font.code(ch) is None:
                looks[i] = self._borrowed(looks[i], ch)
        foreign = any(g is None and look.font.code(ch) is None for (g, *_), ch, look in zip(word, said, looks))
        pieces: list = []
        if foreign:
            from reportlab.pdfbase.pdfmetrics import stringWidth

            text, look = "".join(ch for _, ch, *_ in word), looks[0]
            other = _stand_in(look.font, text)
            wide = stringWidth(text, other, 1) * look.tall
            return {"wide": wide, "last": word[-1], "marks": [(word[0][4], 0.0, wide, text)],
                    "pieces": [{"look": look, "other": other, "text": text, "x": 0.0, "v": 0.0}]}
        x, last, marks = 0.0, None, []
        used: set = set()
        for (g, _, _, row, near), ch, look, lift in zip(word, said, looks, lifts):
            if g is not None and id(g) in used:
                continue                    # the second half of an ﬁ
            code = g.code if g is not None else look.font.code(ch)
            wide = (look.font.width(code) * look.size) * look.scale * look.across
            gap = look.gap * look.scale * look.across
            v = g.v - self.p.rows[row].v if g is not None else lift
            # Letters that stood side by side keep the distance they had, also where each was set on its own (2 × 10⁴).
            if g is not None and last is not None and last[0] is not None and (id(last[0]), id(g)) in self.beside and 0 <= g.u - last[0].end + wide:
                x = last[1] + (g.u - last[0].u)
            if g is not None:
                used.add(id(g))
            raw = code.to_bytes(look.font.size, "big")
            if pieces and pieces[-1]["look"].key() == look.key() and abs(pieces[-1]["v"] - v) < 0.01:
                piece = pieces[-1]
                nudge = x - piece["end"]
                if abs(nudge) > 0.005 and look.size:
                    piece["items"].append(-nudge * 1000 / (look.size * look.scale * look.across))
                piece["items"].append(raw)
            else:
                pieces.append({"look": look, "other": "", "items": [raw], "x": x, "v": v})
            pieces[-1]["end"] = x + wide + gap
            marks.append((near, x, x + wide, g.text if g is not None else ch))
            last = (g, x)
            x += wide + gap
        return {"wide": x, "last": word[-1], "marks": marks, "pieces": pieces}

    def _borrowed(self, look: _Look, ch: str) -> _Look:
        """The same look with another font of the file that has this letter. A Chinese paper from 2009 kept its letters
        in five fonts of 255 each, and what the line's own font lacked came out as empty boxes."""
        stem = lambda font: re.sub(r"[-,].*|PS|MT", "", font.name).lower()          # noqa: E731
        for page in [self.p.page, *self.p.page.others]:
            if not hasattr(page, "_drawn"):
                page._drawn = {}
                for g in page.letters:
                    page._drawn.setdefault(g.text, {})[id(g.look.font)] = g.look.font
            fonts = [f for f in page._drawn.get(ch, {}).values() if f.d.get("/Subtype") != "/Type3" and f.code(ch) is not None
                     and (_ALONE.match(ch) or stem(f) == stem(look.font) and f.italic == look.font.italic)]
            if fonts:
                font = min(fonts, key=lambda f: f.bold != look.font.bold)
                if _ALONE.match(ch) or font.bold == look.font.bold:
                    return _Look(font, look.size, look.gap, look.scale, look.mode, look.paint, look.states, look.lin, look.home, look.pen)
        return look

    def _blank(self, word: dict, size: float) -> float:
        """The room after a word at this size: a space, or as much as there was, as behind a bullet."""
        look = max((piece["look"] for piece in word["pieces"]), key=lambda x: x.tall)       # not the small one of 10⁴
        g, row = word["last"][0], self.p.rows[word["last"][3]]
        if word["tight"]:
            # Two that stood together may overlap a little, as a comma does with the letter after it.
            after = word["after"]
            return min(0.0, after.u - g.end) * size if g is not None and after is not None and (id(g), id(after)) in self.beside else 0.0
        was = _gap_after(g, row) if g is not None else 0.0
        # Behind a bullet or a number the room is part of the list, however small, and what follows starts where it did.
        if was > 0.35 * look.tall and _BULLET.fullmatch(row.text.split(" ")[0]) and word["marks"][0][0] is next(x for x, _ in row.cells if x is not None):
            return was + word["wide"] * (1 - size)
        return (was if was > 0.9 * look.tall else _blank(look)) * size

    def _room(self) -> "tuple[float, list]":
        """How far right the text may go, and what else is on the page, as boxes. A line that ends or is centred
        somewhere grows to the left too, so for it that is worked out from both sides."""
        p, page = self.p, self.p.page
        mine = {id(r) for r in p.rows}
        top, low = p.rows[0].v + p.size, p.rows[-1].v - 0.3 * p.size
        boxes = []
        for r in _rows_of(page):
            if id(r) not in mine and r.turn == p.rows[0].turn and r.text != "" and not any(r.all[0] is q.all[0] for q in p.rows):
                boxes.append((r.left, r.v - 0.25 * r.size, r.right, r.v + 0.75 * r.size))
        turn = p.rows[0].turn
        flat = turn in _SQUARE              # also a page stored on its side
        upright = lambda box: _around(((c := _along(turn, box))[:2], c[2:]))          # noqa: E731
        if flat:
            # Pictures, the fields of a form, and black bars.
            boxes += [box for box in map(upright, (*(x[1] for x in page.pictures), *page.fields, *page.covers))
                      if not (box[0] < p.left and box[2] > p.rows[0].right and box[3] > top and box[1] < low)]
        old = max(r.right for r in p.rows)
        edges = upright(page.box)[::2] if flat else [min(g.u for g in page.letters), max(g.end for g in page.letters)]
        margin = max(18.0, min(g.u for g in page.letters if g.turn == turn) - edges[0]) if flat else 0.0
        # A line that isn't straight on the right stopped before the word that didn't fit, a little short of the edge.
        right = (p.right + (0 if p.straight else 0.5 * p.size)) if p.right else edges[1] - margin
        left = edges[0] + margin
        for x0, y0, x1, y1 in boxes:
            if y0 < top and y1 > low:
                if x0 >= old - 1:
                    right = min(right, x0 - 0.5 * p.size)
                elif x1 <= p.left + 1:
                    left = max(left, x1 + 0.5 * p.size)
        if flat:
            for x0, y0, x1, y1 in (_along(turn, r) for r in page.rules):
                if abs(x0 - x1) < 0.5 and min(y0, y1) < top - 0.5 * p.size and max(y0, y1) > low + 0.5 * p.size:
                    if x0 >= old - 1:
                        right = min(right, x0 - 0.25 * p.size)
                    elif x0 <= p.left + 1:
                        left = max(left, x0 + 0.25 * p.size)
                elif abs(y0 - y1) < 0.5 and max(x0, x1) > p.left and min(x0, x1) < right:
                    boxes.append((min(x0, x1), y0 - 0.2, max(x0, x1), y0 + 0.2))
        right = max(right, old)
        if p.align == "right":
            right = p.left + (p.rows[0].right - min(left, p.left))
        elif p.align == "centre" and len(p.rows) == 1:
            middle = (p.rows[0].left + p.rows[0].right) / 2
            right = p.left + 2 * max(min(right - middle, middle - left), middle - p.left)
        return right, boxes

    def set(self) -> "tuple[list, list]":
        """(letters to take out, pieces to draw)."""
        p = self.p
        if self.tail is not None:
            return self._dotted()
        if not any(ch != " " for _, ch, *_ in self.cells):
            return [g for r in p.rows for g in r.all], []
        right, boxes = self._room()
        start = min(self.rows_hit)
        if len(self.rows_hit) == 1:
            row = p.rows[start]
            words = self._measured([c for c in self.cells if c[3] == start])
            lines = self._fill(words, [self._until(start, right, boxes) - self._edge(start)], 1.0)
            wide = self._wide(words, 1.0)
            last = start == len(p.rows) - 1
            if lines is not None and words and (last or abs(wide - (row.right - row.left)) < 0.05 * (right - p.left) or p.align == "centre"):
                return row.all, self._place([words], start, 1.0, right, alone=True)
        for size in _SIZES:
            begin = start if size == 1.0 else 0
            words = self._measured([c for c in self.cells if c[3] >= begin])
            have = len(p.rows) - begin
            most = have + self._free(boxes, right)
            lines = self._fill(words, [self._until(begin + n, right, boxes) - self._edge(begin + n) for n in range(most)], size)
            if lines is not None:
                return [g for r in p.rows[begin:] for g in r.all], self._place(lines, begin, size, right)
        raise self._too_long()

    def _too_long(self) -> ValueError:
        return ValueError(f"The new words for line {self.number} are too long for the room it has on the page "
                          f"({' '.join(self.p.shown.split())[:60]!r}, about {len(self.p.shown)} characters fit). Make them shorter.")

    def _dotted(self) -> "tuple[list, list]":
        """A line of a list of contents or a form: the words on the left, what they lead to on the right, and as many of
        the dots between as there is room for."""
        p, row = self.p, self.p.rows[0]
        dots = [g for g, ch, _ in p.cells[p.dots[0]:p.dots[1]] if g is not None and ch != " "]
        steps = sorted(b.u - a.u for a, b in zip(dots, dots[1:]))
        step = steps[len(steps) // 2]
        before = [g for g, *_ in p.cells[:p.dots[0]] if g is not None and g.text != " "]
        after = [g for g, *_ in p.cells[p.dots[1]:] if g is not None and g.text != " "]
        near = 0.12 * p.size
        gaps = [max(near, min(1.5 * step, gap)) for gap in (dots[0].u - before[-1].end if before else 0.0, after[0].u - dots[-1].end if after else 0.0)]
        head, tail = (self._measured(cells) for cells in (self.cells, self.tail))
        for size in _SIZES:
            begin = row.left + self._wide(head, size) if head else dots[0].u - near
            end = row.right - self._wide(tail, size) if tail else row.right + near
            kept = [g for g in dots if g.u >= begin + near and g.end <= end - near]
            if len(kept) >= min(3, len(dots)):
                break
        else:
            raise self._too_long()
        out = [run for words, at in ((head, row.left), (tail, end)) if words for run in self._line(words, at, row.v, size, [self._blank(w, size) for w in words])]
        new, u = [], kept[0].u - step
        while u >= begin + gaps[0] - 0.01:
            new.append(u)
            u -= step
        u = kept[-1].u + step
        while u + (kept[-1].end - kept[-1].u) <= end - gaps[1] + 0.01:
            new.append(u)
            u += step
        g = kept[0]
        raw = g.code.to_bytes(g.look.font.size, "big")
        (cos, sin), stay = row.turn, {id(g) for g in kept}
        out += [{"look": g.look, "other": "", "items": [raw], "at": (*g.look.lin, u * cos - g.v * sin, u * sin + g.v * cos), "size": g.look.tall} for u in new]
        return [x for x in row.all if id(x) not in stay], out

    def move_marks(self, gone: list) -> None:
        """What stands under or through words goes with them: a link's line stayed where the link had been (2026-12-30),
        and so did the place to click."""
        p, page, gone = self.p, self.p.page, {id(g) for g in gone}
        if p.rows[0].turn != (1.0, 0.0):
            return
        for mark in [*page.strokes, *_links(page)]:
            for row in p.rows:
                size = row.size
                if not (row.v - 0.35 * size <= mark.line <= row.v + 0.5 * size and row.left - 0.4 * size <= mark.x0 and mark.x1 <= row.right + 0.4 * size):
                    continue
                over = [g for g, ch in row.cells if g is not None and ch != " " and mark.x0 <= (g.u + g.end) / 2 <= mark.x1]
                if not over or id(over[0]) not in gone or mark.moved:
                    continue
                mine = {id(g) for g in over}
                more, less = mark.x1 - max(g.end for g in over), min(g.u for g in over) - mark.x0
                places: dict = {}
                now, end = "", None
                for near, x0, x1, v, ch in self.marked:
                    if id(near) in mine:
                        a, b = places.get(v, (x0, x1))
                        places[v] = (min(a, x0), max(b, x1))
                        now += (" " if end is not None and not 0 <= x0 - end + size < 1.15 * size else "") + ch
                        end = x1
                mark.moved = True
                if isinstance(mark, _LinkBox):
                    mark.point("".join(g.text for i, g in enumerate(over) if not i or g is not over[i - 1]), now)
                mark.put([(a - less, b + more, v - row.v) for v, (a, b) in places.items()])

    def _until(self, n: int, right: float, boxes: list) -> float:
        """How far right this row may go: a short second line can have something beside it that the first is longer than."""
        if n >= len(self.p.rows):
            return right
        row = self.p.rows[n]
        beside = [x0 - 0.5 * row.size for x0, y0, _, y1 in boxes if x0 >= row.right - 1 and y0 < row.v + 0.6 * row.size and y1 > row.v + 0.1 * row.size]
        return max(row.right, min([right, *beside]))

    def _edge(self, row: int) -> float:
        return self.p.left if row == 0 else self.p.rest

    def _wide(self, words: list, size: float) -> float:
        return sum(w["wide"] for w in words) * size + sum(self._blank(w, size) for w in words[:-1])

    def _fill(self, words: list, rooms: list, size: float) -> "list | None":
        """The words on lines of these widths, or None when they don't fit."""
        lines, line = [], []
        for w in words:
            if w["wide"] * size > max(rooms) + 0.5:
                return None
            if line and self._wide([*line, w], size) > rooms[min(len(lines), len(rooms) - 1)] + 0.5:
                lines.append(line)
                line = []
            line.append(w)
        lines.append(line)
        return lines if len(lines) <= len(rooms) else None

    def _free(self, boxes: list, right: float) -> int:
        """How many more lines have an empty place under the paragraph."""
        p, n = self.p, 0
        foot = float(p.page.page.mediabox.bottom) + 30
        while n < 3:
            v = p.rows[-1].v - (n + 1) * p.step
            low, top = v - 0.45 * p.size, v + 0.8 * p.size
            if low < foot or any(x0 < right and x1 > p.rest and y0 < top and y1 > low for x0, y0, x1, y1 in boxes):
                break
            n += 1
        return n

    def _place(self, lines: list, begin: int, size: float, right: float, alone: bool = False) -> list:
        p, out = self.p, []
        for n, words in enumerate(lines):
            i = begin + n
            v = p.rows[i].v if i < len(p.rows) else p.rows[-1].v - (i - len(p.rows) + 1) * p.step
            blanks = [self._blank(w, size) for w in words]
            wide = self._wide(words, size)
            u = self._edge(i)
            if p.align == "right":
                u = p.rows[0].right - wide
            elif p.align == "centre":
                u = (p.rows[0].left + p.rows[0].right) / 2 - wide / 2
            elif p.straight and n < len(lines) - 1 or p.straight and i < len(p.rows) - 1 and alone:
                spare = (p.right - u - wide) / max(1, len(words) - 1)
                if 0 < spare < 1.2 * p.size:
                    blanks = [b + spare for b in blanks]
            out += self._line(words, u, v, size, blanks)
        return out

    def _line(self, words: list, u: float, v: float, size: float, blanks: list) -> list:
        cos, sin = self.p.rows[0].turn
        out = []
        for w, blank in zip(words, blanks):
            self.marked += [(near, u + x0 * size, u + x1 * size, v, ch) for near, x0, x1, ch in w["marks"]]
            for piece in w["pieces"]:
                look, pu, pv = piece["look"], u + piece["x"] * size, v + piece["v"] * size
                at = (*(x * size for x in look.lin), pu * cos - pv * sin, pu * sin + pv * cos)
                out.append({**piece, "at": at, "size": look.tall * size})
            u += w["wide"] * size + blank
        return out


def _rows_of(page: _Page) -> list:
    if not hasattr(page, "_rows"):
        page._rows = _rows(page)
    return page._rows


class _PlainFont:
    name, bold, italic, serif, fixed = "Helvetica", False, False, False, False


_PLAIN = _PlainFont()
