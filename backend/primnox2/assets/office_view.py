"""What a deck, a workbook and a Word file look like, for the viewer to draw.

preview.py used to hand over their words: slides came back as an outline, a chart
as nothing, a sheet with its formats gone, a document with its tables at the end.
This reads the look as well: positions, colours, type, number formats, charts.

Read-only, and never the reason a file will not open: anything odd is left out and
the rest is drawn. Geometry is in fractions of the slide and type in points, so the
viewer can draw at any size.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MAX_POINTS = 60
MAX_TABLE_ROWS = 60


# ── Colours ──────────────────────────────────────────────────────────────────
def _mix(hex6: str, lum_mod: float, lum_off: float) -> str:
    """PowerPoint's "lighter 40%": the lightness is scaled, then raised."""
    import colorsys
    r, g, b = (int(hex6[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    l = max(0.0, min(1.0, l * lum_mod + lum_off))
    return "".join(f"{round(c * 255):02X}" for c in colorsys.hls_to_rgb(h, l, s))


class Theme:
    """The twelve named colours and two typefaces everything else refers to."""

    def __init__(self, part=None) -> None:
        self.colours = {"dk1": "000000", "lt1": "FFFFFF", "dk2": "44546A", "lt2": "E7E6E6", "accent1": "4472C4",
                        "accent2": "ED7D31", "accent3": "A5A5A5", "accent4": "FFC000", "accent5": "5B9BD5",
                        "accent6": "70AD47", "hlink": "0563C1", "folHlink": "954F72"}
        self.major = self.minor = None
        if part is None:
            return
        from lxml import etree
        root = etree.fromstring(part)
        scheme = root.find(f".//{A}clrScheme")
        for el in scheme if scheme is not None else ():
            inner = next(iter(el), None)
            if inner is not None:
                value = inner.get("val") if inner.tag == f"{A}srgbClr" else inner.get("lastClr")
                if value:
                    self.colours[etree.QName(el).localname] = value.upper()
        for name in ("major", "minor"):
            latin = root.find(f".//{A}{name}Font/{A}latin")
            if latin is not None and latin.get("typeface"):
                setattr(self, name, latin.get("typeface"))

    def colour(self, el) -> str | None:
        """CSS colour for an element holding <a:srgbClr> or <a:schemeClr>."""
        if el is None:
            return None
        c = next((x for x in el if x.tag in (f"{A}srgbClr", f"{A}schemeClr", f"{A}sysClr", f"{A}prstClr")), None)
        if c is None:
            return None
        if c.tag == f"{A}srgbClr":
            value = c.get("val")
        elif c.tag == f"{A}sysClr":
            value = c.get("lastClr")
        elif c.tag == f"{A}prstClr":
            value = {"white": "FFFFFF", "black": "000000"}.get(c.get("val"), "808080")
        else:
            name = {"tx1": "dk1", "bg1": "lt1", "tx2": "dk2", "bg2": "lt2"}.get(c.get("val"), c.get("val"))
            value = self.colours.get(name)
        if not value or not re.fullmatch(r"[0-9A-Fa-f]{6}", value):
            return None

        def pct(tag, default):
            found = c.find(f"{A}{tag}")
            return int(found.get("val")) / 100000 if found is not None else default
        mod, off = pct("lumMod", 1.0), pct("lumOff", 0.0)
        if mod != 1.0 or off:
            value = _mix(value, mod, off)
        alpha = pct("alpha", 1.0)
        if alpha >= 0.999:
            return f"#{value.upper()}"
        r, g, b = (int(value[i:i + 2], 16) for i in (0, 2, 4))
        return f"rgba({r},{g},{b},{alpha:.3g})"

    def fill(self, props) -> str | None:
        """A CSS background for a shape's or background's properties: one colour or a gradient."""
        if props is None or props.find(f"{A}noFill") is not None:
            return None
        solid = props.find(f"{A}solidFill")
        if solid is not None:
            return self.colour(solid)
        grad = props.find(f"{A}gradFill")
        if grad is not None:
            stops = [(int(g.get("pos", 0)) / 1000, self.colour(g)) for g in grad.iter(f"{A}gs")]
            stops = sorted((p, c) for p, c in stops if c)
            lin = grad.find(f"{A}lin")
            angle = int(lin.get("ang", 0)) / 60000 + 90 if lin is not None else 180
            if len(stops) > 1:
                return f"linear-gradient({angle:g}deg, " + ", ".join(f"{c} {p:g}%" for p, c in stops) + ")"
        return None


# ── Charts (shared by decks and workbooks) ───────────────────────────────────
def _numbers(values) -> list[float | None]:
    return [float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v == v else None
            for v in list(values)[:MAX_POINTS]]


def _deck_chart(chart, theme: Theme) -> dict | None:
    kind = str(chart.chart_type).split(" ")[0].upper()
    shape = ("doughnut" if "DOUGHNUT" in kind else "pie" if "PIE" in kind else "scatter" if "SCATTER" in kind or "BUBBLE" in kind
             else "line" if "LINE" in kind or "RADAR" in kind else "area" if "AREA" in kind else "bar" if "BAR" in kind else "column")
    accents = [f"#{theme.colours[f'accent{n}']}" for n in range(1, 7)]
    series, cats = [], []
    for plot in chart.plots:
        if not cats:
            try:
                cats = [str(c) for c in list(plot.categories)[:MAX_POINTS]]
            except Exception:
                cats = []
        for s in plot.series:
            el = s._element
            sp = el.find("{http://schemas.openxmlformats.org/drawingml/2006/chart}spPr")
            colour = theme.fill(sp) if sp is not None else None
            if shape == "line" and sp is not None and sp.find(f"{A}ln") is not None:
                colour = theme.fill(sp.find(f"{A}ln")) or colour
            points = {}
            for d in el.findall("{http://schemas.openxmlformats.org/drawingml/2006/chart}dPt"):
                idx = d.find("{http://schemas.openxmlformats.org/drawingml/2006/chart}idx")
                c = theme.fill(d.find("{http://schemas.openxmlformats.org/drawingml/2006/chart}spPr"))
                if idx is not None and c:
                    points[int(idx.get("val"))] = c
            values = _numbers(s.values)
            one = {"name": s.name or "", "values": values, "color": colour or accents[len(series) % 6]}
            if points or shape in ("pie", "doughnut"):
                one["colors"] = [points.get(i) or accents[i % 6] for i in range(len(values))]
            if shape == "scatter":
                try:
                    xs = [float(p.text) for p in el.findall(
                        ".//{http://schemas.openxmlformats.org/drawingml/2006/chart}xVal//{http://schemas.openxmlformats.org/drawingml/2006/chart}v")]
                    one["x"] = xs[:MAX_POINTS]
                except (TypeError, ValueError):
                    pass
            series.append(one)
    if not series:
        return None
    title = ""
    try:
        if chart.has_title and chart.chart_title.has_text_frame:
            title = chart.chart_title.text_frame.text.strip()
    except Exception:
        pass
    return {"kind": shape, "cats": cats, "series": series[:8], "title": title, "stacked": "STACKED" in kind}


# ── Decks ────────────────────────────────────────────────────────────────────
def _level(el, level: int):
    return el.find(f"{A}lvl{level + 1}pPr") if el is not None else None


class _Styles:
    """Where a run's size, colour and weight come from when it doesn't say: its list
    style, then the layout's placeholder, the master's, and the master's text styles."""

    def __init__(self, shape, slide) -> None:
        self.chain = []
        body = shape._element.find(f"{P}txBody")
        if body is not None:
            self.chain.append(body.find(f"{A}lstStyle"))
        kind = None
        if getattr(shape, "is_placeholder", False):
            f = shape.placeholder_format
            kind = str(f.type).split(" ")[0].upper()
            for holder in (slide.slide_layout, slide.slide_layout.slide_master):
                for other in holder.placeholders:
                    o = other.placeholder_format
                    same = o.idx == f.idx if holder is slide.slide_layout else str(o.type).split(" ")[0].upper() in (kind, "TITLE" if "TITLE" in kind else "BODY")
                    if same:
                        b = other._element.find(f"{P}txBody")
                        if b is not None:
                            self.chain.append(b.find(f"{A}lstStyle"))
                        break
        styles = slide.slide_layout.slide_master._element.find(f"{P}txStyles")
        if styles is not None:
            which = "titleStyle" if kind and "TITLE" in kind and "SUB" not in kind else "bodyStyle" if kind else "otherStyle"
            self.chain.append(styles.find(f"{P}{which}"))
        self.bulleted = bool(kind) and "TITLE" not in kind

    def look(self, level: int, read):
        for el in self.chain:
            lvl = _level(el, level)
            if lvl is not None and (got := read(lvl)) is not None:
                return got
        return None


_ALIGN = {"l": "left", "ctr": "center", "r": "right", "just": "justify"}


def _paragraphs(body, styles: _Styles | None, theme: Theme) -> list[dict]:
    out = []
    count: dict[int, int] = {}
    for p in body.findall(f"{A}p"):
        ppr = p.find(f"{A}pPr")
        level = int(ppr.get("lvl", 0)) if ppr is not None else 0

        def inherit(read, own=ppr):
            got = read(own) if own is not None else None
            return got if got is not None else styles.look(level, read) if styles else None

        def rpr_of(el):
            return el.find(f"{A}defRPr")

        runs = []
        for r in p:
            if r.tag == f"{A}br":
                runs.append({"t": "\n"})
                continue
            if r.tag not in (f"{A}r", f"{A}fld"):
                continue
            text = r.findtext(f"{A}t") or ""
            if not text:
                continue
            own = r.find(f"{A}rPr")

            def get(read):
                got = read(own) if own is not None else None
                if got is not None or styles is None:
                    return got
                return styles.look(level, lambda el: read(d) if (d := rpr_of(el)) is not None else None)
            run = {"t": text}
            size = get(lambda e: e.get("sz"))
            if size:
                run["size"] = int(size) / 100
            if (get(lambda e: e.get("b")) or "0") in ("1", "true"):
                run["b"] = True
            if (get(lambda e: e.get("i")) or "0") in ("1", "true"):
                run["i"] = True
            if (get(lambda e: e.get("u")) or "none") != "none":
                run["u"] = True
            if c := get(lambda e: theme.colour(e.find(f"{A}solidFill"))):
                run["color"] = c
            face = get(lambda e: e.find(f"{A}latin").get("typeface") if e.find(f"{A}latin") is not None else None)
            face = {"+mj-lt": theme.major, "+mn-lt": theme.minor}.get(face, face) or theme.minor
            if face:
                run["font"] = face
            runs.append(run)
        para: dict = {"runs": runs}
        if align := inherit(lambda e: e.get("algn")):
            para["align"] = _ALIGN.get(align, "left")
        bullet = None
        own_none = ppr is not None and ppr.find(f"{A}buNone") is not None
        if runs and not own_none:
            mark = inherit(lambda e: "" if e.find(f"{A}buNone") is not None else
                           e.find(f"{A}buChar").get("char") if e.find(f"{A}buChar") is not None else
                           "#" if e.find(f"{A}buAutoNum") is not None else None)
            if mark == "#":
                count[level] = count.get(level, 0) + 1
                bullet = f"{count[level]}."
            elif mark:
                bullet = "•" if not mark.isprintable() or ord(mark[0]) > 0xE000 else mark
        if bullet:
            para["bullet"] = bullet
        elif runs:
            count.clear()
        if level:
            para["level"] = level
        left, first = inherit(lambda e: e.get("marL")), inherit(lambda e: e.get("indent"))
        if left and int(left):
            para["left"] = round(int(left) / 12700, 2)
        if first and int(first):
            para["indent"] = round(int(first) / 12700, 2)

        def spacing(tag):
            def read(e):
                s = e.find(f"{A}{tag}")
                if s is None:
                    return None
                pts, pc = s.find(f"{A}spcPts"), s.find(f"{A}spcPct")
                return ("pt", int(pts.get("val")) / 100) if pts is not None else ("x", int(str(pc.get("val")).rstrip("%")) / 100000) if pc is not None else None
            return inherit(read)
        for tag, key in (("spcBef", "before"), ("spcAft", "after")):
            got = spacing(tag)
            if got and got[0] == "pt" and got[1]:
                para[key] = got[1]
        line = spacing("lnSpc")
        if line and line[0] == "x":
            para["lh"] = round(line[1], 3)
        out.append(para)
    return out


def _outline(props, theme: Theme) -> dict | None:
    ln = props.find(f"{A}ln") if props is not None else None
    if ln is None or ln.find(f"{A}noFill") is not None:
        return None
    colour = theme.fill(ln)
    return {"color": colour, "w": round(int(ln.get("w", 9525)) / 12700, 2)} if colour else None


def deck(path: Path, max_slides: int) -> tuple[list[dict], list[dict], float, float]:
    """(slides, pictures, width, height): width and height in points."""
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    show = Presentation(str(path))
    sw, sh = int(show.slide_width or 0), int(show.slide_height or 0)
    pictures: list[dict] = []
    themes: dict[int, Theme] = {}

    def theme_of(master) -> Theme:
        key = id(master.part)
        if key not in themes:
            themes[key] = Theme()
            for rel in master.part.rels.values():
                if rel.reltype.endswith("/theme"):
                    try:
                        themes[key] = Theme(rel.target_part.blob)
                    except Exception:
                        pass
        return themes[key]

    def draw(shape, slide, theme: Theme, place, title_el) -> list[dict]:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            x = shape._element.find(f"{P}grpSpPr/{A}xfrm")
            inner = place
            if x is not None and x.find(f"{A}chOff") is not None:
                off, ext, cho, che = (x.find(f"{A}{n}") for n in ("off", "ext", "chOff", "chExt"))
                ox, oy, cx, cy = int(off.get("x")), int(off.get("y")), int(cho.get("x")), int(cho.get("y"))
                kx = int(ext.get("cx")) / (int(che.get("cx")) or 1)
                ky = int(ext.get("cy")) / (int(che.get("cy")) or 1)

                def inner(l, t, w, h):
                    return place(ox + (l - cx) * kx, oy + (t - cy) * ky, w * kx, h * ky)
            return [d for s in shape.shapes for d in draw(s, slide, theme, inner, title_el)]
        try:
            l, t, w, h = shape.left, shape.top, shape.width, shape.height
        except Exception:
            return []
        box = None
        if None not in (l, t, w, h) and sw and sh:
            l, t, w, h = place(l, t, w, h)
            box = {"x": round(l / sw, 5), "y": round(t / sh, 5), "w": round(w / sw, 5), "h": round(h / sh, 5)}
        one: dict = {"type": "box", "box": box}
        if turn := getattr(shape, "rotation", 0):
            one["rot"] = round(turn, 2)

        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            try:
                blob, ext = shape.image.blob, shape.image.ext or "png"
            except Exception:
                return []                         # a linked picture with no bytes
            pictures.append({"blob": blob, "content_type": f"image/{ext}"})
            alt = shape._element.find(f".//{P}cNvPr")
            crop = [round(max(0, c or 0), 4) for c in (shape.crop_left, shape.crop_top, shape.crop_right, shape.crop_bottom)]
            return [{**one, "type": "image", "ref": len(pictures) - 1, **({"crop": crop} if any(crop) else {}),
                     "alt": ((alt.get("descr") if alt is not None else "") or getattr(shape, "name", "") or "").strip()}]
        if getattr(shape, "has_chart", False):
            chart = _deck_chart(shape.chart, theme)
            return [{**one, "type": "chart", "chart": chart}] if chart else []
        if getattr(shape, "has_table", False):
            rows = []
            for r in list(shape.table.rows)[:MAX_TABLE_ROWS]:
                cells = []
                for c in r.cells:
                    cell = {"text": c.text_frame.text.strip(), "paras": _paragraphs(c._tc.find(f"{A}txBody"), None, theme)}
                    if fill := theme.fill(c._tc.find(f"{A}tcPr")):
                        cell["fill"] = fill
                    cells.append(cell)
                rows.append({"h": round(r.height / sh, 5) if sh else 0, "cells": cells})
            widths = [c.width for c in shape.table.columns]
            return [{**one, "type": "table", "rows": rows, "cols": [round(x / (sum(widths) or 1), 4) for x in widths]}]

        props = shape._element.find(f"{P}spPr")
        if fill := theme.fill(props):
            one["fill"] = fill
        if line := _outline(props, theme):
            one["line"] = line
        geom = props.find(f"{A}prstGeom") if props is not None else None
        name = geom.get("prst") if geom is not None else "rect"
        if name == "ellipse":
            one["geom"] = "ellipse"
        elif name.startswith("round"):
            guide = geom.find(f"{A}avLst/{A}gd")
            share = int(guide.get("fmla").split()[-1]) / 100000 if guide is not None and guide.get("fmla", "").startswith("val") else 0.16667
            one["radius"] = round(share * min(w or 0, h or 0) / 12700, 2)
        elif name in ("line", "straightConnector1") or shape.shape_type == MSO_SHAPE_TYPE.LINE:
            one["geom"] = "line"
            x = props.find(f"{A}xfrm") if props is not None else None
            if x is not None and (x.get("flipV") == "1") != (x.get("flipH") == "1"):
                one["flip"] = True

        if getattr(shape, "has_text_frame", False) and (text := (shape.text_frame.text or "").strip()):
            body = shape._element.find(f"{P}txBody")
            bp = body.find(f"{A}bodyPr")
            styles = _Styles(shape, slide)
            paras = _paragraphs(body, styles, theme)
            first = next((r for p in paras for r in p["runs"] if r.get("t", "").strip()), {})
            one.update(type="text", text=text.replace("\x0b", "\n"), paras=paras, title=title_el is not None and shape._element is title_el,
                       size=first.get("size"), bold=bool(first.get("b")),
                       align=next((p["align"] for p in paras if p.get("align")), None))
            anchor = bp.get("anchor") if bp is not None else None
            if not anchor and getattr(shape, "is_placeholder", False) and one["title"]:
                anchor = "ctr"
            one["anchor"] = anchor or "t"
            one["inset"] = [round(int(bp.get(k, d)) / 12700, 2) if bp is not None else d / 12700
                            for k, d in (("lIns", 91440), ("tIns", 45720), ("rIns", 91440), ("bIns", 45720))]
            if bp is not None and bp.get("wrap") == "none":
                one["nowrap"] = True
            shrink = bp.find(f"{A}normAutofit") if bp is not None else None
            if shrink is not None and shrink.get("fontScale"):
                one["scale"] = int(str(shrink.get("fontScale")).rstrip("%")) / 100000
        if one["type"] == "box" and "fill" not in one and "line" not in one:
            return []
        return [one]

    def same(*box):
        return box

    slides = []
    for i, slide in enumerate(show.slides, start=1):
        if i > max_slides:
            break
        layout, master = slide.slide_layout, slide.slide_layout.slide_master
        theme = theme_of(master)
        background = None
        for holder in (slide, layout, master):
            bg = holder._element.find(f"{P}cSld/{P}bg")
            if bg is not None:
                props, ref = bg.find(f"{P}bgPr"), bg.find(f"{P}bgRef")
                background = theme.fill(props) if props is not None else theme.colour(ref)
                break
        try:
            title_el = slide.shapes.title._element if slide.shapes.title is not None else None
        except Exception:
            title_el = None
        shapes: list[dict] = []
        # A template draws its logo and bars on the master and layout.
        behind = [s for holder in ((master, layout) if slide._element.get("showMasterSp") != "0" else ())
                  for s in holder.shapes if not s.is_placeholder]
        for shape in behind:
            try:
                shapes += [{**d, "behind": True} for d in draw(shape, slide, theme, same, None)]
            except Exception:
                continue
        for shape in slide.shapes:
            try:
                shapes += draw(shape, slide, theme, same, title_el)
            except Exception:
                continue                              # one odd shape never costs the slide
        words = [s for s in shapes if s["type"] == "text" and not s.get("behind")]
        title = next((s["text"] for s in words if s["title"]), "")
        lines = [l.strip() for s in words for l in s["text"].splitlines() if l.strip()]
        if not title and words:
            # Generated decks rarely use the title box: the largest words near the top are it.
            top = [s for s in words if s["box"] and s["box"]["y"] < .66] or words
            title = max(top, key=lambda s: s.get("size") or 0)["text"].splitlines()[0]
        notes = ""
        try:
            if slide.has_notes_slide:
                notes = (slide.notes_slide.notes_text_frame.text or "").strip()
        except Exception:
            pass
        slides.append({"index": i, "title": title, "lines": [l for l in lines if l != title],
                       "shapes": shapes, "notes": notes, "bg": background or "#FFFFFF",
                       "ink": f"#{theme.colours['dk1']}"})
    return slides, pictures, sw / 12700, sh / 12700


# ── Workbooks ────────────────────────────────────────────────────────────────
_MONTHS = ("January February March April May June July August September October November December").split()


def shown(value, fmt: str | None) -> str:
    """A cell as Excel would write it: ₹2,800 · 12.5% · 3 Jan 2026."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    fmt = fmt or "General"
    if isinstance(value, (dt.datetime, dt.date)):
        if fmt == "General" or not re.search(r"[dmy]", fmt, re.I):
            return value.strftime("%Y-%m-%d")
        if isinstance(value, dt.datetime) and value.time() == dt.time() and "h" in fmt.lower():
            fmt = re.sub(r"\s*\[?h.*$", "", fmt, flags=re.I)
        out, f = "", re.sub(r"\[[^\]]*\]|\\|;@|_.", "", fmt)
        for n, m in enumerate(re.finditer(r'"([^"]*)"|(y+|m+|d+|h+|s+|AM/PM)|(.)', f, re.I)):
            lit, tok, ch = m.groups()
            if tok is None:
                out += lit if lit is not None else ch
                continue
            k, size = tok[0].lower(), len(tok)
            minutes = k == "m" and (re.search(r"h[^a-z]*$", f[:m.start()], re.I) or re.match(r"[^a-z]*s", f[m.end():], re.I))
            if tok.upper() == "AM/PM":
                out += value.strftime("%p")
            elif k == "y":
                out += str(value.year) if size > 2 else f"{value.year % 100:02d}"
            elif minutes:
                out += f"{value.minute:02d}"
            elif k == "m":
                out += str(value.month) if size == 1 else f"{value.month:02d}" if size == 2 else _MONTHS[value.month - 1][:3] if size == 3 else _MONTHS[value.month - 1]
            elif k == "d":
                out += str(value.day) if size == 1 else f"{value.day:02d}" if size == 2 else value.strftime("%a" if size == 3 else "%A")
            elif k == "h":
                hour = value.hour % 12 or 12 if "AM/PM" in f.upper() else value.hour
                out += f"{hour:02d}" if size > 1 else str(hour)
            else:
                out += f"{value.second:02d}"
        return out.strip()
    if isinstance(value, (dt.time, dt.timedelta)):
        return str(value)
    if not isinstance(value, (int, float)):
        return str(value)
    if fmt in ("General", "@"):
        if float(value).is_integer() and abs(value) < 1e15:
            return str(int(value))
        return f"{value:.10g}"
    parts = fmt.split(";")
    part, number = parts[0], value
    if value < 0 and len(parts) > 1:
        part, number = parts[1], -value
    elif value == 0 and len(parts) > 2:
        part = parts[2]
    symbols = {m: m[2:].split("-")[0] for m in re.findall(r"\[\$[^\]]*\]", part)}
    for k, v in symbols.items():
        part = part.replace(k, f'"{v}"')
    part = re.sub(r"\[[^\]]*\]|_.|\*.", "", part)
    literals: list[str] = []

    def keep(m):
        literals.append(m.group(1) if m.group(1) is not None else m.group(2))
        return chr(0xE000 + len(literals) - 1)   # not a digit, or it would be read as one
    bare = re.sub(r'"([^"]*)"|\\(.)', keep, part)
    found = re.search(r"[#0?][#0?,.]*", bare)
    if not found:
        body = bare
    else:
        pattern = found.group(0)
        if "%" in bare:
            number *= 100
        whole, _, after = pattern.partition(".")
        thousands = "," in whole.rstrip(",")
        number /= 1000 ** (len(whole) - len(whole.rstrip(",")))
        least, most = after.count("0"), len(re.sub(r"[^#0?]", "", after))
        text = f"{abs(number):{',' if thousands else ''}.{most}f}"
        if most > least and "." in text:
            head, tail = text.split(".")
            tail = tail[:least] + tail[least:].rstrip("0")
            text = f"{head}.{tail}" if tail else head
        digits = whole.count("0")
        if digits > 1 and not thousands:
            head, dot, tail = text.partition(".")
            text = head.zfill(digits) + dot + tail
        sign = "-" if number < 0 and float(text.replace(",", "") or 0) else ""
        body = sign + bare[:found.start()] + text + bare[found.end():]
    return re.sub("[\ue000-\uf8ff]", lambda m: literals[ord(m.group()) - 0xE000], body).strip()


def _xl_colour(c, palette: Theme) -> str | None:
    if c is None:
        return None
    if c.type == "rgb" and isinstance(c.rgb, str) and len(c.rgb) == 8:
        return f"#{c.rgb[2:]}" if c.rgb[:2] != "00" or c.rgb != "00000000" else None
    if c.type == "theme" and isinstance(c.theme, int):
        names = ("lt1", "dk1", "lt2", "dk2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6")
        if c.theme < len(names):
            value = palette.colours[names[c.theme]]
            tint = float(c.tint or 0)
            return f"#{_mix(value, 1 + tint, 0) if tint < 0 else _mix(value, 1 - tint, tint) if tint else value}"
    return None


def _range_values(wb, ref: str | None) -> list:
    """The values of 'Costs'!$B$5:$B$9."""
    from openpyxl.utils import range_boundaries
    m = re.fullmatch(r"'?(.+?)'?!([$A-Z0-9:]+)", ref or "")
    if not m or m.group(1).replace("''", "'") not in wb.sheetnames:
        return []
    ws = wb[m.group(1).replace("''", "'")]
    c1, r1, c2, r2 = range_boundaries(m.group(2).replace("$", ""))
    return [ws.cell(r, c).value for r in range(r1, min(r2, r1 + MAX_POINTS) + 1) for c in range(c1, c2 + 1)]


def _rgb(fill) -> str | None:
    """openpyxl hands a chart's colour back as plain text, or an object holding it."""
    value = getattr(fill, "srgbClr", None)
    value = getattr(value, "val", value)
    return f"#{value}" if isinstance(value, str) else None


def _sheet_charts(ws, wb, palette: Theme) -> list[dict]:
    out = []
    for chart in getattr(ws, "_charts", []):
        try:
            tag = chart.tagname
            kind = {"lineChart": "line", "pieChart": "pie", "doughnutChart": "doughnut", "areaChart": "area", "scatterChart": "scatter"}.get(
                tag, "bar" if getattr(chart, "barDir", "col") == "bar" else "column")
            series, cats = [], []
            for n, s in enumerate(chart.series[:8]):
                values = s.val or getattr(s, "yVal", None)
                ref = values.numRef.f if values is not None and values.numRef else None
                cat = s.cat
                cref = (cat.strRef or cat.numRef).f if cat is not None and (cat.strRef or cat.numRef) else None
                if not cats:
                    cats = [shown(v, None) for v in _range_values(wb, cref)]
                name = ""
                if s.tx is not None:
                    name = s.tx.v or next((str(v) for v in _range_values(wb, s.tx.strRef.f) if v), "") if s.tx.strRef else s.tx.v or ""
                colour = None
                gp = s.graphicalProperties
                for fill in ((gp.line.solidFill if gp and gp.line and kind == "line" else None), gp.solidFill if gp else None):
                    colour = colour or _rgb(fill)
                one = {"name": name, "values": _numbers(_range_values(wb, ref)),
                       "color": colour or f"#{palette.colours[f'accent{n % 6 + 1}']}"}
                if kind in ("pie", "doughnut"):
                    points = {p.idx: c for p in (s.dPt or []) if (c := _rgb(getattr(p.spPr, "solidFill", None)))}
                    one["colors"] = [points.get(i) or f"#{palette.colours[f'accent{i % 6 + 1}']}" for i in range(len(one["values"]))]
                series.append(one)
            if not series:
                continue
            title = ""
            if chart.title is not None and chart.title.tx is not None and chart.title.tx.rich is not None:
                title = "".join(r.t or "" for p in chart.title.tx.rich.p for r in (p.r or []))
            out.append({"kind": kind, "cats": cats, "series": series, "title": title,
                        "stacked": "stacked" in str(getattr(chart, "grouping", "")).lower()})
        except Exception:
            continue
    return out


def workbook(data: bytes, max_rows: int, max_cols: int) -> list[dict]:
    """Each sheet as a grid with its formats, widths, frozen panes and charts."""
    import io

    import openpyxl
    from openpyxl.styles.numbers import BUILTIN_FORMATS  # noqa: F401  (a cell's number_format already resolves these)

    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    written = openpyxl.load_workbook(io.BytesIO(data), data_only=False)
    palette = Theme(wb.loaded_theme) if wb.loaded_theme else Theme()
    grids = []
    for ws in wb.worksheets:
        if ws.sheet_state != "visible":
            grids.append(None)
            continue
        source = written[ws.title]
        last_row = last_col = 0
        for (r, c), cell in source._cells.items():
            if cell.value is not None:
                last_row, last_col = max(last_row, r), max(last_col, c)
        rows_n, cols_n = min(last_row, max_rows), min(last_col, max_cols)
        merged = [m.bounds for m in ws.merged_cells.ranges]
        covered = {(r, c) for c1, r1, c2, r2 in merged for r in range(r1, r2 + 1) for c in range(c1, c2 + 1) if (r, c) != (r1, c1)}
        spans = {(r1, c1): (min(r2, rows_n) - r1 + 1, min(c2, cols_n) - c1 + 1) for c1, r1, c2, r2 in merged}
        widths = []
        sizes = {}
        for letter, d in ws.column_dimensions.items():
            for n in range(d.min or 0, (d.max or 0) + 1):
                sizes[n] = (0 if d.hidden else d.width) if d.width else None
        for c in range(1, cols_n + 1):
            chars = sizes.get(c)
            widths.append(0 if chars == 0 else round((chars or 8.43) * 7 + 5))
        rows = []
        for r in range(1, rows_n + 1):
            cells = []
            for c in range(1, cols_n + 1):
                if (r, c) in covered:
                    cells.append(None)
                    continue
                cell, raw = ws.cell(r, c), source.cell(r, c).value
                value = cell.value
                formula = isinstance(raw, str) and raw.startswith("=")
                # Nobody has worked it out yet: the formula is true, a blank would not be.
                text = raw if value is None and formula else shown(value, cell.number_format)
                one: dict = {"t": text}
                if formula and value is not None:
                    one["f"] = raw
                if isinstance(value, (int, float, dt.date, dt.datetime)) and not isinstance(value, bool):
                    one["n"] = 1
                if cell.has_style:
                    font, align = cell.font, cell.alignment
                    if font.b:
                        one["b"] = 1
                    if font.i:
                        one["i"] = 1
                    if font.sz and abs(font.sz - 11) > .5:
                        one["s"] = font.sz
                    if (ink := _xl_colour(font.color, palette)) and ink.upper() != "#000000":
                        one["c"] = ink
                    if cell.fill.fill_type == "solid" and (bg := _xl_colour(cell.fill.fgColor, palette)) and bg.upper() != "#FFFFFF":
                        one["bg"] = bg
                    if align.horizontal in ("left", "center", "right"):
                        one["a"] = align.horizontal
                    if align.wrap_text:
                        one["w"] = 1
                    if cell.border.top is not None and cell.border.top.style:
                        one["top"] = 1
                    if cell.border.bottom is not None and cell.border.bottom.style:
                        one["u"] = 1
                    if isinstance(value, (int, float)) and value < 0 and "[Red]" in (cell.number_format or ""):
                        one["c"] = "#C00000"
                if (r, c) in spans and spans[(r, c)] != (1, 1):
                    one["span"] = spans[(r, c)]
                cells.append(one if one != {"t": ""} else {})
            rows.append(cells)
        freeze = [0, 0]
        if ws.freeze_panes:
            from openpyxl.utils.cell import coordinate_from_string, column_index_from_string
            letters, n = coordinate_from_string(ws.freeze_panes)
            freeze = [n - 1, column_index_from_string(letters) - 1]
        tall = {r: round(d.height * 4 / 3) for r, d in ws.row_dimensions.items() if d.height and r <= rows_n}
        grids.append({"rows": rows, "widths": widths, "heights": tall, "freeze": freeze, "lines": bool(ws.sheet_view.showGridLines is not False),
                      "charts": _sheet_charts(ws, wb, palette), "cut": last_row > rows_n or last_col > cols_n,
                      "total": [last_row, last_col]})
    wb.close()
    written.close()
    return grids


# ── Word ─────────────────────────────────────────────────────────────────────
def document(path: Path, max_blocks: int) -> tuple[list[dict], list[dict]]:
    """(blocks, pictures), in the order they are read, tables and pictures in place."""
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(str(path))
    pictures: list[dict] = []
    blocks: list[dict] = []
    count: dict[str, int] = {}
    numbering = {}
    try:
        root = d.part.numbering_part.element
        formats = {}
        for a in root.findall(f"{W}abstractNum"):
            formats[a.get(f"{W}abstractNumId")] = {int(l.get(f"{W}ilvl")): (l.find(f"{W}numFmt").get(f"{W}val") if l.find(f"{W}numFmt") is not None else "bullet")
                                                   for l in a.findall(f"{W}lvl")}
        for n in root.findall(f"{W}num"):
            numbering[n.get(f"{W}numId")] = formats.get(n.find(f"{W}abstractNumId").get(f"{W}val"), {})
    except Exception:
        pass

    def colour(font, style) -> str | None:
        for f in (font, style.font if style is not None else None):
            try:
                if f is not None and f.color is not None and f.color.rgb is not None:
                    return f"#{f.color.rgb}"
            except Exception:
                continue
        return None

    def runs_of(p) -> list[dict]:
        out = []
        for r in p.iter_inner_content():
            link = getattr(r, "address", None)
            for run in (r.runs if hasattr(r, "runs") else [r]):
                for embed in run._r.iter(f"{A}blip"):
                    try:
                        part = d.part.related_parts[embed.get(f"{R}embed")]
                    except KeyError:
                        continue
                    pictures.append({"blob": part.blob, "content_type": part.content_type})
                    size = next(run._r.iter("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent"), None)
                    about = next(run._r.iter("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}docPr"), None)
                    out.append({"image": len(pictures) - 1, "w": round(int(size.get("cx")) / 12700) if size is not None else None,
                                "alt": (about.get("descr") if about is not None else "") or ""})
                if not run.text:
                    continue
                one: dict = {"t": run.text}
                if run.bold:
                    one["b"] = 1
                if run.italic:
                    one["i"] = 1
                if run.underline:
                    one["u"] = 1
                if run.font.strike:
                    one["x"] = 1
                if (run.font.name or "").lower() in ("consolas", "courier new", "cascadia mono", "cascadia code"):
                    one["code"] = 1
                if c := colour(run.font, None):
                    one["c"] = c
                if link and re.match(r"https?://", link):
                    one["href"] = link
                out.append(one)
        return out

    def paragraph(p) -> list[dict]:
        style = p.style
        name = (style.name or "").lower() if style is not None else ""
        runs = runs_of(p)
        made = [{"type": "image", "ref": r["image"], "w": r["w"], "alt": r["alt"], "text": ""} for r in runs if "image" in r]
        runs = [r for r in runs if "image" not in r]
        text = (p.text or "").strip()
        if not text:
            if not made and any(b.get(f"{W}type") == "page" for b in p._p.iter(f"{W}br")):
                return [{"type": "break", "text": ""}]
            return made
        one: dict = {"type": "paragraph", "text": text, "runs": runs}
        if p.alignment is not None:
            one["align"] = {0: "left", 1: "center", 2: "right", 3: "justify"}.get(int(p.alignment), "left")
        num = p._p.find(f"{W}pPr/{W}numPr")
        if num is None and style is not None:
            num = style.element.find(f"{W}pPr/{W}numPr")
        if name == "title":
            one.update(type="heading", level=0)
        elif name == "subtitle":
            one["type"] = "subtitle"
        elif name.startswith("heading"):
            level = "".join(ch for ch in name if ch.isdigit())
            one.update(type="heading", level=int(level or 1))
        elif "quote" in name:
            one["type"] = "quote"
        elif name.startswith(("list", "bullet")) or num is not None:
            level = 0
            kind = "decimal" if "number" in name else "bullet"
            if num is not None:
                at = num.find(f"{W}ilvl")
                level = int(at.get(f"{W}val")) if at is not None else 0
                who = num.find(f"{W}numId")
                kind = numbering.get(who.get(f"{W}val") if who is not None else "", {}).get(level, kind)
            if kind == "none":
                pass
            elif kind == "bullet":
                one.update(type="bullet", depth=level)
            else:
                key = f"{level}"
                count[key] = count.get(key, 0) + 1
                one.update(type="number", depth=level, n=count[key])
        if one["type"] != "number":
            count.clear()
        if one["type"] in ("heading", "subtitle", "quote") and (c := colour(None, style)):
            one["color"] = c
        return made + [one]

    for el in d.element.body.iterchildren():
        if len(blocks) >= max_blocks:
            break
        if el.tag == f"{W}p":
            blocks += paragraph(Paragraph(el, d))
        elif el.tag == f"{W}tbl":
            count.clear()
            table = Table(el, d)
            rows, cells = [], []
            for r in table.rows[:500]:
                seen, words, rich = set(), [], []
                for c in r.cells[:40]:
                    if id(c._tc) in seen:
                        continue              # a merged cell is handed out once per column it covers
                    seen.add(id(c._tc))
                    words.append((c.text or "").strip())
                    shade = c._tc.find(f"{W}tcPr/{W}shd")
                    fill = shade.get(f"{W}fill") if shade is not None else None
                    first = c.paragraphs[0] if c.paragraphs else None
                    one = {"runs": [x for n, p in enumerate(c.paragraphs) for x in (([{"t": "\n"}] if n else []) + runs_of(p)) if "image" not in x]}
                    if fill and re.fullmatch(r"[0-9A-Fa-f]{6}", fill):
                        one["bg"] = f"#{fill}"
                    if first is not None and first.alignment is not None and int(first.alignment) in (1, 2):
                        one["align"] = "center" if int(first.alignment) == 1 else "right"
                    cells_span = c.grid_span
                    if cells_span > 1:
                        one["span"] = cells_span
                    rich.append(one)
                rows.append(words)
                cells.append(rich)
            if rows:
                head = el.find(f"{W}tr/{W}trPr/{W}tblHeader") is not None or (len(rows) > 1 and len(rows[0]) > 1)
                blocks.append({"type": "table", "rows": rows, "cells": cells, "head": head, "text": ""})
    return blocks[:max_blocks], pictures
