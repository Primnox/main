"""Study drawings, checked the way a reader would judge them — from the data.

A lesson's every step is a frame of placed shapes (id, shape, x, y, w, h,
text), links between them, and a highlight. Because that is plain data, the
harness does not have to squint at pixels to tell whether a drawing is
readable. It checks what makes one unreadable:

  off-canvas     a shape outside the frame the stage scales to fit
  overlap        two solid shapes on top of each other
  tiny text      text the renderer has to shrink below MIN_TEXT_PX to fit
                 its node or box (shapes.tsx fitStyle: down to 8px)
  spill          prose that wraps to more lines than its box holds
  dangling       a link or highlight naming a shape that isn't there
  blank          a node or cell with no label
  squashed       a frame so wide or tall the stage shrinks it to a sliver
  long caption   narration over CAPTION_MAX_WORDS for one step

Each frame also has a text form (`describe`) — what is drawn, in words — and
an SVG (`frame_svg`) close enough to the app's to look at, so a person or an
agent can see a drawing the checks flagged.

    python -m scripts.harness.drawing --base http://127.0.0.1:4121 --lesson ls_…
    python -m scripts.harness.drawing --base … --built-in            # every built-in lesson
    python -m scripts.harness.drawing --base … --lesson ls_… --png out/

The renderer's numbers below are copied from packages/ui/src/study/shapes.tsx
and must move with it.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import primnox_key  # noqa: F401,E402  - sends the app's key to it

# packages/ui/src/study/shapes.tsx
ROUND = {"tree_node", "graph_node"}
BOXED = {"array_cell", "queue_slot", "stack_frame", "part", "actor", "box", "callout",
         "code_block", "source_card"}
PROSE = {"box", "callout", "code_block", "source_card"}
GLYPH_RATIO = 0.62
FIT_INSET = 10
TEXT_INSET = 12
LINE_HEIGHT = 18
PROSE_CHAR_W = {"whiteboard": 8.4, "clean": 6.6}
BASE_PX = {"tree_node": 17, "graph_node": 17}           # cleanKey; cells and the rest 15

# Shapes drawn over or under others on purpose: axes and grids under a plot,
# a curve through points, a lifeline under messages, an arrow's end.
OVERLAY = {"axis", "grid", "tick", "curve", "point", "move", "lifeline", "anchor", "formula"}
LABELLED = ROUND | {"array_cell", "queue_slot", "stack_frame", "part", "actor"}

MIN_TEXT_PX = 11.0          # below this a label is guesswork at normal zoom
MAX_ASPECT = 8.0            # wider than this and the stage scales it to a sliver
CAPTION_MAX_WORDS = 45      # one step's narration; the plan asks for far less
EDGE_TOLERANCE = 1.0


def _font_px(obj: dict) -> float | None:
    """The size the renderer draws this label at, after shrinking to fit."""
    if obj["shape"] not in ROUND and obj["shape"] not in BOXED or obj["shape"] in PROSE:
        return None
    text = obj.get("text") or ""
    if not text:
        return None
    base = BASE_PX.get(obj["shape"], 15)
    # A part's label past NAME_WRAP characters is drawn on two lines (nameLines
    # in shapes.tsx), so only its longer line has to fit across.
    longest = max(map(len, _name_lines(text))) if obj["shape"] == "part" else len(text)
    needed = longest * base * GLYPH_RATIO
    room = obj["w"] - FIT_INSET
    return base if needed <= room else max(base * room / needed, 8.0)


NAME_WRAP = 14


def _name_lines(text: str) -> list[str]:
    """shapes.tsx's nameLines: one line, or two balanced ones past NAME_WRAP."""
    words = text.split()
    if len(text) <= NAME_WRAP or len(words) < 2:
        return [text]
    best = min(range(1, len(words)),
               key=lambda k: max(len(" ".join(words[:k])), len(" ".join(words[k:]))))
    return [" ".join(words[:best]), " ".join(words[best:])]


def _wrapped_lines(text: str, width: float, char_w: float) -> int:
    per_line = max(int(width // char_w), 4)
    lines, line = 0, ""
    for word in text.split():
        nxt = f"{line} {word}" if line else word
        if len(nxt) > per_line and line:
            lines, line = lines + 1, word
        else:
            line = nxt
    return lines + (1 if line else 0)


def _overlap(a: dict, b: dict) -> bool:
    return (a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"]
            and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"])


def check_frame(frame: dict, *, style: str = "clean") -> list[str]:
    problems: list[str] = []
    objects = frame.get("objects") or []
    ids = {o["id"] for o in objects}
    width, height = frame.get("width") or 0, frame.get("height") or 0
    if width <= 0 or height <= 0:
        problems.append(f"squashed: frame is {width}x{height}")
    elif max(width / height, height / width) > MAX_ASPECT:
        problems.append(f"squashed: {width}x{height} frame (aspect {max(width/height, height/width):.1f})")

    for o in objects:
        name = f"{o['shape']} {o['id']}" + (f" '{o.get('text')}'" if o.get("text") else "")
        if (o["x"] < -EDGE_TOLERANCE or o["y"] < -EDGE_TOLERANCE
                or o["x"] + o["w"] > width + EDGE_TOLERANCE or o["y"] + o["h"] > height + EDGE_TOLERANCE):
            problems.append(f"off-canvas: {name} at ({o['x']:.0f},{o['y']:.0f},{o['w']:.0f}x{o['h']:.0f}) "
                            f"in a {width}x{height} frame")
        if o["shape"] in LABELLED and not (o.get("text") or "").strip():
            problems.append(f"blank: {name} has no label")
        px = _font_px(o)
        if px is not None and px < MIN_TEXT_PX:
            problems.append(f"tiny text: {name} shrinks to {px:.1f}px to fit a {o['w']:.0f}px shape")
        if o["shape"] in PROSE and o.get("text"):
            lines = _wrapped_lines(o["text"], o["w"] - TEXT_INSET * 2, PROSE_CHAR_W.get(style, 6.6))
            if lines * LINE_HEIGHT > o["h"] + LINE_HEIGHT / 2:
                problems.append(f"spill: {name} wraps to {lines} lines in a {o['h']:.0f}px box")

    solid = [o for o in objects if o["shape"] not in OVERLAY]
    for i, a in enumerate(solid):
        for b in solid[i + 1:]:
            if _overlap(a, b):
                problems.append(f"overlap: {a['shape']} {a['id']} and {b['shape']} {b['id']}")

    for link in frame.get("links") or []:
        for end in ("src", "dst"):
            if link.get(end) not in ids:
                problems.append(f"dangling: link {link.get('src')}->{link.get('dst')} has no {end} shape")
    for hid in frame.get("highlight") or []:
        if hid not in ids:
            problems.append(f"dangling: highlight {hid} names no shape")
    return problems


def check_lesson(lesson: dict) -> dict:
    """{'steps': [{index, caption, words, problems}], 'problem_count'}."""
    style = lesson.get("style") or "clean"
    body = lesson.get("lesson") or {}
    steps = []
    for beat in sorted(body.get("beats") or [], key=lambda b: b["index"]):
        say = (beat.get("beat") or {}).get("say") or ""
        problems: list[str] = []
        for n, frame in enumerate(beat.get("frames") or []):
            problems += [f"frame {n}: {p}" for p in check_frame(frame, style=style)]
        words = len(say.split())
        if words > CAPTION_MAX_WORDS:
            problems.append(f"long caption: {words} words")
        if not beat.get("frames"):
            problems.append("no drawing for this step")
        steps.append({"index": beat["index"], "caption": say, "words": words, "problems": problems})
    return {"steps": steps, "problem_count": sum(len(s["problems"]) for s in steps)}


def describe(frame: dict) -> str:
    """The drawing in words: what is there, how it is joined, what is lit."""
    objects = frame.get("objects") or []
    names = {o["id"]: (o.get("text") or o["id"]) for o in objects}

    def one(o: dict) -> str:
        # A badge is a visit number in a search and a balance factor in a tree,
        # so it is named as what it is on screen, not interpreted.
        marks = [m for m in (o.get("tone"), f"badge {o['badge']}" if o.get("badge") else "") if m]
        # The id is what a learner (or a harness) passes to select it in a question.
        return (f"{o['shape'].replace('_', ' ')} {names[o['id']]} [{o['id']}]"
                + (f" ({', '.join(marks)})" if marks else ""))

    parts = [", ".join(one(o) for o in objects if o["shape"] not in OVERLAY or o.get("text"))]
    links = [f"{names.get(l['src'], l['src'])}{'->' if l.get('directed') else '-'}{names.get(l['dst'], l['dst'])}"
             + (f" ({l['label']})" if l.get("label") else "") for l in frame.get("links") or []]
    if links:
        parts.append("links: " + ", ".join(links))
    lit = [names.get(h, h) for h in frame.get("highlight") or []]
    if lit:
        parts.append("highlighted: " + ", ".join(lit))
    return " · ".join(p for p in parts if p)


def frame_svg(frame: dict, caption: str = "") -> str:
    w, h = frame.get("width") or 100, frame.get("height") or 100
    pad = 16
    # The app shows the caption as text under the stage, wrapped; drawn as
    # one SVG line it ran off the image and read as cut off.
    view_w = max(w + 2 * pad, 380)
    cap_lines = _wrap(caption, int((view_w - 2 * pad) / 7.2)) if caption else []
    cap_h = 14 + 18 * len(cap_lines) if cap_lines else 0
    lit = set(frame.get("highlight") or [])
    by_id = {o["id"]: o for o in frame.get("objects") or []}
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{view_w}" height="{h + 2 * pad + cap_h}" '
           f'font-family="sans-serif"><rect width="100%" height="100%" fill="#fff"/>'
           f'<g transform="translate({pad},{pad})">']
    for link in frame.get("links") or []:
        a, b = by_id.get(link["src"]), by_id.get(link["dst"])
        if a and b:
            out.append(f'<line x1="{a["x"] + a["w"] / 2}" y1="{a["y"] + a["h"] / 2}" x2="{b["x"] + b["w"] / 2}" '
                       f'y2="{b["y"] + b["h"] / 2}" stroke="#555" stroke-width="2"/>')
    for o in frame.get("objects") or []:
        stroke = "#d33" if o["id"] in lit else "#333"
        sw = 3 if o["id"] in lit else 1.5
        if o["shape"] in ROUND:
            out.append(f'<circle cx="{o["x"] + o["w"] / 2}" cy="{o["y"] + o["h"] / 2}" r="{min(o["w"], o["h"]) / 2}" '
                       f'fill="#f4f6fb" stroke="{stroke}" stroke-width="{sw}"/>')
        elif o["shape"] not in OVERLAY and o["shape"] != "label":
            out.append(f'<rect x="{o["x"]}" y="{o["y"]}" width="{o["w"]}" height="{o["h"]}" rx="4" '
                       f'fill="#f4f6fb" stroke="{stroke}" stroke-width="{sw}"/>')
        if o.get("text"):
            px = _font_px(o) or 13
            # A label is bare text from its left edge, as the app draws it.
            x, anchor = (o["x"], "start") if o["shape"] == "label" else (o["x"] + o["w"] / 2, "middle")
            out.append(f'<text x="{x}" y="{o["y"] + o["h"] / 2}" font-size="{px:.1f}" '
                       f'text-anchor="{anchor}" dominant-baseline="central">{html.escape(o["text"][:60])}</text>')
        if o.get("badge"):
            # Top-right, as shapes.tsx places it (x = w + BADGE_GAP, y = -4),
            # clear of the edges that come into a node from above.
            out.append(f'<text x="{o["x"] + o["w"] + 6}" y="{o["y"] - 4}" font-size="11" fill="#666" '
                       f'text-anchor="start">{html.escape(str(o["badge"]))}</text>')
    out.append("</g>")
    for i, line in enumerate(cap_lines):
        out.append(f'<text x="{pad}" y="{h + 2 * pad + 18 + 18 * i}" font-size="14" fill="#222">'
                   f'{html.escape(line)}</text>')
    out.append("</svg>")
    return "".join(out)


def _wrap(text: str, per_line: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        nxt = f"{line} {word}" if line else word
        if len(nxt) > per_line and line:
            lines.append(line)
            line = word
        else:
            line = nxt
    return lines + ([line] if line else [])


def _get(base: str, path: str) -> dict:
    with urllib.request.urlopen(base.rstrip("/") + path, timeout=60) as r:
        return json.loads(r.read())


def _post(base: str, path: str, body: dict) -> dict:
    req = urllib.request.Request(base.rstrip("/") + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


_SHOOT_JS = """
const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ deviceScaleFactor: 1 });
  for (const svgPath of process.argv.slice(2)) {
    await page.setContent(`<html><body style="margin:0">${fs.readFileSync(svgPath, 'utf8')}</body></html>`);
    await page.locator('svg').screenshot({ path: svgPath.replace(/\\.svg$/, '.png') });
  }
  await browser.close();
})();
"""


def write_pngs(lesson: dict, out: Path) -> list[Path]:
    """One SVG and one PNG per step's last frame. The PNG comes from the
    machine's Node Playwright when it has one; the SVG is always written."""
    import shutil
    import subprocess
    out.mkdir(parents=True, exist_ok=True)
    svgs = []
    for beat in sorted((lesson.get("lesson") or {}).get("beats") or [], key=lambda b: b["index"]):
        if beat.get("frames"):
            path = out / f"{lesson['id']}_step{beat['index']:02d}.svg"
            path.write_text(frame_svg(beat["frames"][-1], (beat.get("beat") or {}).get("say") or ""),
                            encoding="utf-8")
            svgs.append(path)
    node = shutil.which("node")
    if node and svgs:
        root = subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()
        script = out / "_shoot.js"
        script.write_text(_SHOOT_JS, encoding="utf-8")
        subprocess.run([node, str(script), *map(str, svgs)], env={**__import__("os").environ,
                       "NODE_PATH": root}, capture_output=True, timeout=300)
        script.unlink(missing_ok=True)
    return [p.with_suffix(".png") if p.with_suffix(".png").exists() else p for p in svgs]


def report(lesson: dict) -> str:
    result = check_lesson(lesson)
    lines = [f"{lesson.get('title')!r} ({lesson.get('depth')}, {lesson.get('style')}) — "
             f"{len(result['steps'])} steps, {result['problem_count']} problems"]
    beats = {b["index"]: b for b in (lesson.get("lesson") or {}).get("beats") or []}
    for step in result["steps"]:
        frames = beats[step["index"]].get("frames") or []
        lines.append(f"  step {step['index']}: {step['caption']}  [{step['words']} words]")
        if frames:
            lines.append(f"    drawn: {describe(frames[-1])}")
        lines += [f"    ✗ {p}" for p in step["problems"]]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.harness.drawing")
    ap.add_argument("--base", default="http://127.0.0.1:4109")
    ap.add_argument("--lesson", default="")
    ap.add_argument("--built-in", action="store_true", help="make and check every built-in lesson")
    ap.add_argument("--depth", default="beginner")
    ap.add_argument("--style", default="clean")
    ap.add_argument("--png", default="", help="write one PNG per step to this folder")
    args = ap.parse_args(argv)

    ids: list[str] = []
    if args.lesson:
        ids.append(args.lesson)
    if args.built_in:
        for b in _get(args.base, "/lessons").get("built_in", []):
            made = _post(args.base, "/lessons", {"topic": b["title"], "quick": True,
                                                 "depth": args.depth, "style": args.style})
            ids.append(made["id"])
    total = 0
    for lesson_id in ids:
        lesson = _get(args.base, f"/lessons/{lesson_id}")
        print(report(lesson))
        total += check_lesson(lesson)["problem_count"]
        if args.png:
            for path in write_pngs(lesson, Path(args.png)):
                print(f"    png: {path}")
    print(f"\n{len(ids)} lessons, {total} problems")
    return 0 if total == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
