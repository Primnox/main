"""Draws the construction sheet for primnox.tech and puts it into the page.

The site's hero is an architectural working drawing of the Primnox mark being
built. This script draws it as plain SVG for one stage of the build and writes
it between the <!-- drawing:start --> and <!-- drawing:end --> markers in
website/index.html. The page has no build step, so the output is committed.

    python3 scripts/site_drawing.py 3

Stages: 1 foundations, 2 first panel, 3 second panel, 4 colour, 5 final checks.
The mark's two paths are the real ones (packages/ui PrimnoxMark), in their
48 x 56 unit box, scaled by S.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "website" / "index.html"

STAGES = {
    1: "Laying the foundations",
    2: "Raising the first panel",
    3: "Fitting the second panel",
    4: "Pouring the colour",
    5: "Final checks",
}

P1 = "M22 8 C22 6.3 20.6 5 18.9 5.4 L15.2 6.3 C13.8 6.6 12.8 7.9 12.8 9.3 L12.8 42.5 C12.8 44.6 15.3 45.7 16.8 44.2 L21.4 39.6 C21.8 39.2 22 38.7 22 38.1 Z"
P2 = "M26 3.6 C26 2.1 27.6 1.1 28.9 1.8 L34.3 4.6 C35.3 5.1 36 6.2 36 7.4 L36 24.6 C36 25.8 35.3 26.9 34.3 27.4 L28.9 30.2 C27.6 30.9 26 29.9 26 28.4 Z"

W, H = 1600, 900
GROUND = 810
S = 12
MX = 560 - 24.4 * S          # the mark's box, left edge
MY = GROUND - 45.4 * S       # top edge, so panel A's foot sits on the ground
TOWER = 1060
JIB = 70
BLOCK_X = W - 410  # title block, bottom right; the ground stops short of it


def X(u: float) -> float:
    return round(MX + u * S, 1)


def Y(u: float) -> float:
    return round(MY + u * S, 1)


def f(v: float) -> str:
    return f"{v:.1f}".rstrip("0").rstrip(".")


class Sheet:
    def __init__(self) -> None:
        self.out: list[str] = []

    def add(self, s: str) -> None:
        self.out.append(s)

    def line(self, x1, y1, x2, y2, cls="l", d=None) -> None:
        delay = f' style="--d:{d}s"' if d is not None else ""
        self.add(f'<line class="{cls}" x1="{f(x1)}" y1="{f(y1)}" x2="{f(x2)}" y2="{f(y2)}" pathLength="1"{delay}/>')

    def path(self, dpath, cls="l", d=None, extra="") -> None:
        delay = f' style="--d:{d}s"' if d is not None else ""
        self.add(f'<path class="{cls}" d="{dpath}" pathLength="1"{delay}{extra}/>')

    def text(self, x, y, s, cls="note", anchor="start") -> None:
        self.add(f'<text class="{cls}" x="{f(x)}" y="{f(y)}" text-anchor="{anchor}">{s}</text>')


# Photo cut-outs of real-looking people, standing in for scale figures.
# name: (body file, arm file or None, width / height, share of the image
# height that is the body from hat to boots, the feet's x as a share of the
# width, the shoulder pivot as shares of width and height, a tool tip that
# throws sparks, as shares too). An arm file is a separate layer that waves
# from the shoulder.
CUTOUTS = {
    "signal": ("/assets/img/crew-signal-body.webp", "/assets/img/crew-signal-arm.webp", 97 / 320, 0.85, 0.42, (318 / 425, 392 / 1398), None),
    "weld": ("/assets/img/crew-welder.webp", None, 176 / 320, 0.99, 0.29, None, (687 / 692, 196 / 1256)),
    "lookup": ("/assets/img/crew-lookup.webp", None, 143 / 320, 0.98, 0.50, None, None),
    "walk": ("/assets/img/crew-walker.webp", None, 139 / 320, 0.98, 0.67, None, None),
}


def photo_figure(sh: Sheet, name: str, x: float, y: float, body: float, flip: bool = False, d: float = 0, wave_delay: float = 3.2) -> None:
    """A cut-out person standing on (x, y), about `body` units from hat to boots."""
    body_href, arm_href, aspect, body_share, foot_x, pivot, tip = CUTOUTS[name]
    h = body / body_share
    w = h * aspect
    left = x - w * foot_x
    turn = f' transform="translate({f(2 * x)} 0) scale(-1 1)"' if flip else ""
    sh.add(f'<g class="person {name} fade" style="--d:{d}s;transform-origin:{f(x)}px {f(y)}px">')
    sh.add(f'<ellipse class="foot-shadow" cx="{f(x)}" cy="{f(y)}" rx="{f(w * 0.55)}" ry="2.2"/>')
    sh.add(f'<g{turn}><g class="step">')
    sh.add(f'<image href="{body_href}" x="{f(left)}" y="{f(y - h)}" width="{f(w)}" height="{f(h)}"/>')
    if arm_href and pivot:
        px, py = pivot
        sh.add(f'<g class="wave" style="transform-origin:{f(left + px * w)}px {f(y - h + py * h)}px;animation-delay:{wave_delay}s">')
        sh.add(f'<image href="{arm_href}" x="{f(left)}" y="{f(y - h)}" width="{f(w)}" height="{f(h)}"/>')
        sh.add("</g>")
    if tip:
        tx, ty = left + tip[0] * w + 1, y - h + tip[1] * h
        sh.add(f'<circle class="arc" cx="{f(tx)}" cy="{f(ty)}" r="5"/>')
        sh.add(f'<g class="sparks">')
        for k, (dx, dy) in enumerate(((16, -12), (22, 2), (12, 14), (6, -18), (19, 10), (10, -5), (24, -6))):
            sh.add(f'<line class="spark" x1="{f(tx)}" y1="{f(ty)}" x2="{f(tx + dx * 0.4)}" y2="{f(ty + dy * 0.4)}" '
                   f'style="--sx:{dx}px;--sy:{dy}px;animation-delay:{3.0 + k * 0.11:.2f}s"/>')
        sh.add("</g>")
    sh.add("</g></g></g>")


def scale_figure(sh: Sheet, x: float, y: float, h: float = 30, role: str = "idle", d: float = 0) -> None:
    """An architect's scale figure, built so its parts can move.

    Roles: "guide" (an arm raised, signalling), "weld" (an arm out with a
    torch and sparks), "walk" (crosses the ground with swinging legs) and
    "idle" (shifts its weight). Each moving part is its own group with its
    pivot set in sheet units; site.css moves them once the sheet has drawn.
    """
    head = h * 0.13
    neck, hip = y - h + 2 * head, y - h * 0.45
    shoulder = neck + 4
    o = lambda px, py: f"transform-origin:{f(px)}px {f(py)}px"
    sh.add(f'<g class="fig {role}" style="{o(x, y)}">')
    sh.add('<g class="body">')
    sh.add(f'<circle class="l fig" cx="{f(x)}" cy="{f(y - h + head)}" r="{f(head)}" pathLength="1" style="--d:{d}s"/>')
    sh.line(x, neck, x, hip, "l fig", d)
    for side, sign in (("leg-a", -1), ("leg-b", 1)):
        sh.add(f'<g class="{side}" style="{o(x, hip)}">')
        sh.line(x, hip, x + sign * h * 0.12, y, "l fig", d)
        sh.add("</g>")
    if role == "guide":
        sh.add(f'<g class="arm-up" style="{o(x, shoulder)}">')
        sh.line(x, shoulder, x + h * 0.24, neck - h * 0.26, "l fig", d)
        sh.add("</g>")
        sh.line(x, shoulder, x - h * 0.16, shoulder + h * 0.28, "l fig", d)
    elif role == "weld":
        tx, ty = x + h * 0.34, shoulder + h * 0.08
        sh.add(f'<g class="arm-work" style="{o(x, shoulder)}">')
        sh.line(x, shoulder, tx, ty, "l fig", d)
        sh.add(f'<g class="sparks" style="{o(tx, ty)}">')
        for k, (dx, dy) in enumerate(((14, -10), (18, 2), (10, 12), (4, -15), (16, 9), (8, -4))):
            sh.add(f'<line class="spark" x1="{f(tx)}" y1="{f(ty)}" x2="{f(tx + dx * 0.4)}" y2="{f(ty + dy * 0.4)}" '
                   f'style="--sx:{dx}px;--sy:{dy}px;animation-delay:{3.2 + k * 0.13:.2f}s"/>')
        sh.add("</g></g>")
        sh.line(x, shoulder, x - h * 0.16, shoulder + h * 0.3, "l fig", d)
    else:
        for side, sign in (("arm-a", -1), ("arm-b", 1)):
            sh.add(f'<g class="{side}" style="{o(x, shoulder)}">')
            sh.line(x, shoulder, x + sign * h * 0.16, shoulder + h * 0.3, "l fig", d)
            sh.add("</g>")
    sh.add("</g></g>")


def callout(sh: Sheet, x1, y1, x2, y2, lines: list[str], anchor="start", d=2.2) -> None:
    """A leader line from a dot on the drawing to a short note."""
    sh.add(f'<circle class="dot fade" cx="{f(x1)}" cy="{f(y1)}" r="3" style="--d:{d}s"/>')
    elbow = x2 - 20 if anchor == "end" else x2 + 20
    sh.path(f"M{f(x1)} {f(y1)} L{f(x2)} {f(y2)} L{f(elbow)} {f(y2)}", "l leader", d)
    tx = elbow - 8 if anchor == "end" else elbow + 8
    for i, s in enumerate(lines):
        sh.add(f'<text class="note fade{" strong" if i == 0 else ""}" x="{f(tx)}" y="{f(y2 + 5 + i * 20)}" text-anchor="{anchor}" style="--d:{d + 0.2}s">{s}</text>')


def draw(stage: int) -> str:
    sh = Sheet()
    p1_built = {1: 0.0, 2: 0.55, 3: 1, 4: 1, 5: 1}[stage]
    lift = {1: None, 2: None, 3: 112, 4: 0, 5: 0}[stage]
    filled = {1: 0, 2: 0, 3: 0, 4: 0.5, 5: 1}[stage]
    crane = stage <= 4

    sh.add(f'<svg class="sheet" viewBox="0 0 {W} {H}" role="img" aria-labelledby="sheet-t sheet-d" xmlns="http://www.w3.org/2000/svg">')
    sh.add(f'<title id="sheet-t">Construction drawing, sheet {stage} of 5: {STAGES[stage].lower()}</title>')
    desc = {
        1: "Foundations and scaffolding are going in where the two panels of the Primnox mark will stand.",
        2: "The tall stone panel of the Primnox mark is half built inside its scaffolding.",
        3: "The tall stone panel of the Primnox mark is finished. A crane is lowering the glass second panel into place while a worker on top guides it.",
        4: "Both panels of the Primnox mark are in place and colour is being poured into the glass panel.",
        5: "The Primnox mark is complete and the crane has gone.",
    }[stage]
    sh.add(f'<desc id="sheet-d">{desc}</desc>')
    sh.add('<defs>'
           f'<clipPath id="clip-a"><path transform="translate({f(MX)} {f(MY)}) scale({S})" d="{P1}"/></clipPath>'
           f'<clipPath id="clip-b"><path d="{P2}"/></clipPath>'
           '<pattern id="grid" width="25" height="25" patternUnits="userSpaceOnUse"><path d="M25 0H0V25" class="grid"/></pattern>'
           '<pattern id="grid-major" width="125" height="125" patternUnits="userSpaceOnUse"><path d="M125 0H0V125" class="grid major"/></pattern>'
           '<pattern id="earth" width="14" height="14" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="14" class="hatch"/></pattern>'
           '</defs>')

    # paper
    sh.add(f'<rect class="fade paper" width="{W}" height="{H}" fill="url(#grid)" style="--d:0s"/>')
    sh.add(f'<rect class="fade paper" width="{W}" height="{H}" fill="url(#grid-major)" style="--d:0s"/>')

    # ground and the earth under it
    sh.line(40, GROUND, BLOCK_X - 24, GROUND, "l strong", 0.1)
    sh.add(f'<rect class="fade" x="40" y="{GROUND}" width="{BLOCK_X - 64}" height="26" fill="url(#earth)" style="--d:0.3s"/>')

    # footings
    for u0, u1 in ((11.5, 23.5), (24.5, 37.5)):
        sh.add(f'<rect class="l" x="{X(u0)}" y="{GROUND}" width="{f((u1 - u0) * S)}" height="22" pathLength="1" style="--d:0.3s"/>')

    # scaffolding around panel A
    left, right, top = X(8.5), X(25), Y(4)
    for x in (left, X(12.1), X(23.2), right):
        sh.line(x, GROUND, x, top, "l faint", 0.5)
    y = GROUND - 100
    i = 0
    while y > top + 10:
        sh.line(left - 14, y, X(12.1), y, "l faint", 0.6)
        sh.line(X(23.2), y, right + 14, y, "l faint", 0.6)
        if i % 2 == 0:
            sh.line(left, y + 100, X(12.1), y, "l faint", 0.7)
        y -= 100
        i += 1
    sh.line(left - 40, GROUND - 300, X(12.1), GROUND - 300, "l", 0.8)  # working platform

    # panel A: stone, laid in courses up to how far it is built
    if p1_built > 0:
        top_u = 46 - p1_built * 41
        sh.add('<g clip-path="url(#clip-a)">')
        sh.add(f'<rect class="fade stone" x="{X(10)}" y="{Y(top_u)}" width="{f(16 * S)}" height="{f((46 - top_u) * S)}" style="--d:1.2s"/>')
        row, yu = 0, 46.0
        while yu > top_u:
            sh.line(X(10), Y(yu), X(26), Y(yu), "l course", 1.2 + row * 0.03)
            xu = 12.8 + (row % 2) * 2.3
            while xu < 22:
                sh.line(X(xu), Y(yu), X(xu), Y(max(yu - 2.2, top_u)), "l course", 1.25 + row * 0.03)
                xu += 4.6
            yu -= 2.2
            row += 1
        sh.add("</g>")
    # Outlines drawn in the mark's own units fade in rather than draw: a dash
    # animation and a non-scaling stroke disagree about the path's length.
    # Until panel A is finished, its full outline is dashed like a seat.
    a_cls = "l strong fade" if p1_built >= 1 else "seat fade"
    sh.add(f'<path class="{a_cls}" transform="translate({f(MX)} {f(MY)}) scale({S})" d="{P1}" vector-effect="non-scaling-stroke" style="--d:0.9s"/>')

    # panel B: its seat, dashed
    sh.add(f'<path class="seat fade" transform="translate({f(MX)} {f(MY)}) scale({S})" d="{P2}" vector-effect="non-scaling-stroke" style="--d:1.4s"/>')
    sh.line(X(23.8), Y(31.2), X(38.4), Y(31.2), "l", 1.4)  # the board under the seat

    hook_x, hook_y = X(31), Y(1.6) - (lift or 0) - 46
    if lift is not None or stage >= 4:
        # the glass panel, drawn with the glass symbol; it sways from the hook
        sway = ' class="sway"' if lift else ""
        sh.add(f'<g{sway} style="transform-origin:{f(hook_x)}px {f(hook_y)}px">')
        sh.add(f'<g class="drop" style="--d:1.8s"><g transform="translate({f(MX)} {f(MY - (lift or 0))}) scale({S})">')
        sh.add(f'<path class="glass" d="{P2}" vector-effect="non-scaling-stroke"/>')
        sh.add('<g clip-path="url(#clip-b)">')
        if filled:
            level = 31 - filled * 30
            sh.add(f'<rect class="poured" x="24" y="{f(level)}" width="14" height="{f(32 - level)}"/>')
        for a, b in ((27.5, 13), (29.5, 10.5), (32.5, 24)):
            sh.add(f'<line class="glint" x1="{a}" y1="{b}" x2="{a + 3.2}" y2="{b - 5}" vector-effect="non-scaling-stroke"/>')
        sh.add("</g></g></g>")
        if lift:
            sh.path(f"M{f(hook_x)} {f(hook_y)} L{X(27.2)} {f(Y(3) - lift)} M{f(hook_x)} {f(hook_y)} L{X(34.8)} {f(Y(5.8) - lift)}", "l", 1.9)
            sh.add(f'<rect class="l solid" x="{f(hook_x - 9)}" y="{f(hook_y - 14)}" width="18" height="14" rx="3" pathLength="1" style="--d:1.9s"/>')
        sh.add("</g>")

    if crane:
        tw = 44
        sh.line(TOWER - tw / 2, GROUND, TOWER - tw / 2, JIB, "l strong", 0.4)
        sh.line(TOWER + tw / 2, GROUND, TOWER + tw / 2, JIB, "l strong", 0.4)
        yy = GROUND
        while yy > JIB + 44:
            sh.line(TOWER - tw / 2, yy, TOWER + tw / 2, yy - 44, "l faint", 0.6)
            sh.line(TOWER - tw / 2, yy - 44, TOWER + tw / 2, yy - 44, "l faint", 0.6)
            yy -= 44
        jx0, jx1 = X(31) - 150, W - 70
        sh.line(jx0, JIB, jx1, JIB, "l strong", 0.7)
        sh.line(jx0, JIB + 22, TOWER + tw / 2, JIB + 22, "l", 0.7)
        xx = jx0
        while xx < TOWER - tw / 2 - 20:
            sh.path(f"M{f(xx)} {JIB + 22} L{f(xx + 15)} {JIB} L{f(xx + 30)} {JIB + 22}", "l faint", 0.8)
            xx += 30
        sh.path(f"M{f(jx0 + 60)} {JIB} L{TOWER} {JIB - 46} L{jx1 - 20} {JIB}", "l", 0.9)
        sh.line(TOWER, JIB, TOWER, JIB - 46, "l", 0.9)
        sh.add(f'<rect class="l" x="{jx1 - 70}" y="{JIB + 4}" width="58" height="34" pathLength="1" style="--d:1s"/>')
        sh.add(f'<rect class="l" x="{TOWER + tw / 2 + 4}" y="{JIB + 28}" width="40" height="30" rx="3" pathLength="1" style="--d:1s"/>')
        sh.add(f'<circle class="beacon" cx="{TOWER}" cy="{JIB - 52}" r="4"/>')
        cable_end = hook_y - 14 if lift else JIB + 220
        sh.add(f'<rect class="l solid" x="{f(hook_x - 16)}" y="{JIB + 18}" width="32" height="10" pathLength="1" style="--d:1.6s"/>')
        sh.line(hook_x - 3, JIB + 28, hook_x - 3, cable_end, "l", 1.7)
        sh.line(hook_x + 3, JIB + 28, hook_x + 3, cable_end, "l", 1.7)

    # the crew, as scale figures
    if p1_built >= 1:
        if lift:
            photo_figure(sh, "signal", X(17.2), Y(6.4), 68, d=2.0)
        else:
            scale_figure(sh, X(17.2), Y(6.4), 50, role="idle", d=2.0)
    photo_figure(sh, "weld", left + 22, GROUND - 300, 62, d=2.0)
    if lift:
        photo_figure(sh, "signal", X(31.6), Y(31.2), 64, flip=True, d=2.1, wave_delay=5.1)
    else:
        scale_figure(sh, X(31), Y(31.2), 46, role="idle", d=2.1)
    # on the open ground under the glass: one watches it come down, one walks past
    photo_figure(sh, "lookup", X(46), GROUND, 66, d=2.15)
    photo_figure(sh, "walk", TOWER - 70, GROUND, 66, d=2.1)

    # notes
    if p1_built:
        state = "Laid and set" if p1_built >= 1 else "Half built"
        callout(sh, X(12.8), Y(30), 250, Y(25), ["Panel A, stone", state], anchor="end", d=2.3)
    if lift:
        callout(sh, X(36), Y(14) - lift, X(36) + 110, Y(14) - lift - 40, ["Panel B, glass", "Being lowered into its seat"], d=2.5)
        callout(sh, X(36), Y(22), X(36) + 110, Y(24), ["Its seat"], d=2.6)
    elif stage >= 4:
        callout(sh, X(36), Y(14), X(36) + 110, Y(10), ["Panel B, glass", "In place, filling with colour" if stage == 4 else "Filled"], d=2.5)

    # title block
    bx, by, bw, bh = BLOCK_X, H - 196, 370, 156
    sh.add(f'<g class="fade" style="--d:2.4s"><rect class="block" x="{bx}" y="{by}" width="{bw}" height="{bh}"/>')
    sh.add(f'<line class="l" x1="{bx}" y1="{by + 58}" x2="{bx + bw}" y2="{by + 58}"/>')
    sh.add(f'<line class="l" x1="{bx}" y1="{by + 108}" x2="{bx + bw}" y2="{by + 108}"/>')
    sh.add(f'<line class="l" x1="{bx + 180}" y1="{by + 108}" x2="{bx + 180}" y2="{by + bh}"/>')
    sh.text(bx + 20, by + 40, "Primnox", "tb-name")
    sh.text(bx + 20, by + 90, STAGES[stage], "tb-row")
    sh.text(bx + 20, by + 140, f"Sheet {stage} of 5", "tb-small")
    sh.text(bx + 200, by + 140, "December 2026", "tb-small")
    sh.add("</g>")

    sh.add("</svg>")
    return "\n".join(sh.out)


def main() -> None:
    stage = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    if stage not in STAGES:
        raise SystemExit("stage must be 1 to 5")
    svg = draw(stage)
    page = PAGE.read_text()
    new, n = re.subn(r"(<!-- drawing:start -->\n).*?(<!-- drawing:end -->)", lambda m: m.group(1) + svg + "\n" + m.group(2), page, flags=re.S)
    if n != 1:
        raise SystemExit("drawing markers not found in website/index.html")
    new = re.sub(r'data-stage="\d"', f'data-stage="{stage}"', new)

    def mark_stage(m: re.Match) -> str:
        n = int(m.group(1))
        state = ' class="done"' if n < stage else ' class="now" aria-current="step"' if n == stage else ""
        return f'<li data-n="{n}"{state}>'

    new = re.sub(r'<li data-n="(\d)"[^>]*>', mark_stage, new)
    PAGE.write_text(new)
    print(f"sheet {stage} of 5 written ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
