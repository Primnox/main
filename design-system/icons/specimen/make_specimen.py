#!/usr/bin/env python3
"""Calibration specimen for the Primnox icon family.

Six glyphs picked to stress different rules (round, rectangular, asymmetric,
overlapping/dense, a speech shape, and a product Concept: memory as a drop),
drawn from one set of points and re-emitted with ONE variable changed at a time:

  base    stroke 1.5, round caps and joins, corner radius 2   (20 grid)
  w125    stroke 1.25                                         (weight)
  w175    stroke 1.75                                         (weight)
  sharp   butt caps, miter joins, corner radius 0.5           (terminals)
  r1      corner radius 1                                     (corner radius)
  r4      corner radius 4                                     (corner radius)
  m16     a 16 grid master: geometry x0.8, stroke 1.5, detail simplified

Run:  python3 make_specimen.py   (writes ./candidates/*.svg)
"""
import math, pathlib

OUT = pathlib.Path(__file__).parent / "candidates"


def rpoly(pts, r, closed=True):
    """A polyline with rounded corners (arc of radius <= r at each corner)."""
    n = len(pts)
    if r <= 0.01:
        d = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in pts)
        return d + (" Z" if closed else "")
    segs = []
    for i in range(n):
        if not closed and i in (0, n - 1):
            segs.append(("pt", pts[i]))
            continue
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        v1 = (p0[0] - p1[0], p0[1] - p1[1]); v2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1 = math.hypot(*v1); l2 = math.hypot(*v2)
        u1 = (v1[0] / l1, v1[1] / l1); u2 = (v2[0] / l2, v2[1] / l2)
        cos = max(-1, min(1, u1[0] * u2[0] + u1[1] * u2[1]))
        ang = math.acos(cos)
        t = min(r / math.tan(ang / 2) if ang > 1e-3 else 0, l1 / 2, l2 / 2)
        rr = t * math.tan(ang / 2)
        a = (p1[0] + u1[0] * t, p1[1] + u1[1] * t); b = (p1[0] + u2[0] * t, p1[1] + u2[1] * t)
        cross = u1[0] * u2[1] - u1[1] * u2[0]
        segs.append(("arc", a, b, rr, 0 if cross > 0 else 1))
    d = ""
    for i, s in enumerate(segs):
        if s[0] == "pt":
            d += ("M" if i == 0 else "L") + f"{s[1][0]:.2f} {s[1][1]:.2f} "
        else:
            _, a, b, rr, sweep = s
            d += ("M" if i == 0 else "L") + f"{a[0]:.2f} {a[1]:.2f} A{rr:.2f} {rr:.2f} 0 0 {sweep} {b[0]:.2f} {b[1]:.2f} "
    return d.strip() + (" Z" if closed else "")


def glyphs(r, detail=True, k=1.0):
    """All coordinates are multiplied by k, so a 16 master is real 16-grid geometry
    (an SVG transform would hide its true stroke width from the audit)."""
    P = lambda pts: [(x * k, y * k) for x, y in pts]
    n = lambda v: f"{v * k:.2f}"
    g = {}
    g["search"] = [f'<circle cx="{n(8.6)}" cy="{n(8.6)}" r="{n(5.6)}"/>', f'<path d="M{n(12.8)} {n(12.8)} L{n(17)} {n(17)}"/>']
    g["document"] = [
        f'<path d="{rpoly(P([(5,2.5),(11.5,2.5),(15,6),(15,17.5),(5,17.5)]), r)}"/>',
        f'<path d="{rpoly(P([(11.5,2.5),(11.5,6),(15,6)]), min(r,1), False)}"/>',
        f'<path d="M{n(7.8)} {n(11)} H{n(12.2)}"/>',
    ] + ([f'<path d="M{n(7.8)} {n(14)} H{n(10.4)}"/>'] if detail else [])
    g["send"] = [f'<path d="{rpoly(P([(3,3.2),(17,10),(3,16.8),(6,10)]), min(r,2.2))}"/>', f'<path d="M{n(6)} {n(10)} H{n(11)}"/>']
    g["copy"] = [
        f'<path d="{rpoly(P([(3,7.5),(12.5,7.5),(12.5,17.5),(3,17.5)]), r)}"/>',
        f'<path d="{rpoly(P([(7.5,7.5),(7.5,2.5),(17,2.5),(17,12.5),(12.5,12.5)]), r, False)}"/>',
    ]
    g["chat"] = [f'<path d="{rpoly(P([(3,4),(17,4),(17,13.5),(9.5,13.5),(6,17),(6,13.5),(3,13.5)]), max(r,1.5) * 1.2)}"/>']
    g["memory"] = [
        f'<path d="M{n(10)} {n(2.6)} C{n(10)} {n(2.6)} {n(4.6)} {n(8)} {n(4.6)} {n(12)} a{n(5.4)} {n(5.4)} 0 0 0 {n(10.8)} 0 C{n(15.4)} {n(8)} {n(10)} {n(2.6)} {n(10)} {n(2.6)} Z"/>',
    ] + ([f'<path d="M{n(7.6)} {n(12.4)} a{n(2.4)} {n(2.4)} 0 0 0 {n(2.4)} {n(2.4)}"/>'] if detail else [])
    return g


# Fluid redraw: same 20 grid, 1.5 round stroke, but corners are soft curves (radius ~3.5) and
# shapes lean on the drop: leaf-shaped plane, blob bubble with a drip tail, curved search handle.
FLUID = {
    "search": ['<circle cx="8.5" cy="8.5" r="5.5"/>', '<path d="M12.6 12.8 C14.2 14.2 15.4 15.6 17 17.2"/>'],
    "document": ['<path d="M5 6 A3.5 3.5 0 0 1 8.5 2.5 H10.8 A3.5 3.5 0 0 1 13.3 3.5 L14 4.2 A3.5 3.5 0 0 1 15 6.7 V14 A3.5 3.5 0 0 1 11.5 17.5 H8.5 A3.5 3.5 0 0 1 5 14 Z"/>',
                 '<path d="M11.2 2.8 V5.2 A1.2 1.2 0 0 0 12.4 6.4 H14.8"/>',
                 '<path d="M7.6 11 C8.8 10 10 12 11.2 11 S12.4 10.4 12.6 11"/>', '<path d="M7.6 14 H10.4"/>'],
    "send": ['<path d="M3.6 4.4 C3.4 3.4 4.4 2.9 5.2 3.4 L16 9.2 C16.9 9.7 16.9 10.3 16 10.8 L5.2 16.6 C4.4 17.1 3.4 16.6 3.6 15.6 C3.9 13.8 4.6 11.6 6 10 C4.6 8.4 3.9 6.2 3.6 4.4 Z"/>'],
    "copy": ['<path d="M3 11 A3.5 3.5 0 0 1 6.5 7.5 H9 A3.5 3.5 0 0 1 12.5 11 V14 A3.5 3.5 0 0 1 9 17.5 H6.5 A3.5 3.5 0 0 1 3 14 Z"/>',
             '<path d="M7.5 7.5 V6 A3.5 3.5 0 0 1 11 2.5 H13.5 A3.5 3.5 0 0 1 17 6 V9 A3.5 3.5 0 0 1 13.5 12.5 H12.5"/>'],
    "chat": ['<path d="M10 3.5 C13.8 3.5 17 6 17 9.4 C17 12.8 13.8 15.3 10 15.3 C9.3 15.3 8.6 15.2 8 15 L5.2 16.8 C4.7 17.1 4.2 16.6 4.4 16.1 L5.2 13.9 C3.9 12.9 3 11.3 3 9.4 C3 6 6.2 3.5 10 3.5 Z"/>'],
    "memory": glyphs(2.0)["memory"],
    "add": ['<path d="M10 4.5 V15.5"/>', '<path d="M4.5 10 H15.5"/>'],
    "dismiss": ['<path d="M5.2 5.2 C8 8 12 12 14.8 14.8"/>', '<path d="M14.8 5.2 C12 8 8 12 5.2 14.8"/>'],
    "check": ['<path d="M4.5 10.5 C6.2 12 7.2 13.2 8.2 14.8 C10 11 12.5 7.8 15.5 5.5"/>'],
    "chevron-down": ['<path d="M5 7.5 C7 9.5 8.5 11 10 12.5 C11.5 11 13 9.5 15 7.5"/>'],
    "chevron-right": ['<path d="M7.5 5 C9.5 7 11 8.5 12.5 10 C11 11.5 9.5 13 7.5 15"/>'],
    "refresh": ['<path d="M15.6 10 A5.6 5.6 0 1 1 14.2 6.3"/>', '<path d="M14.2 3.4 V6.3 H11.3"/>'],
    "refresh-ccw": ['<path d="M4.4 10 A5.6 5.6 0 1 0 5.8 6.3"/>', '<path d="M5.8 3.4 V6.3 H8.7"/>'],
    "open": ['<path d="M8.5 4.5 H7 A2.5 2.5 0 0 0 4.5 7 V13 A2.5 2.5 0 0 0 7 15.5 H13 A2.5 2.5 0 0 0 15.5 13 V11.5"/>',
             '<path d="M11 4.5 H15.5 V9"/>', '<path d="M15.5 4.5 L9.5 10.5"/>'],
    "download": ['<path d="M10 3.5 V12"/>', '<path d="M6.5 8.8 C8 10.2 9 11.2 10 12.2 C11 11.2 12 10.2 13.5 8.8"/>',
                 '<path d="M4 13 V14 A2.5 2.5 0 0 0 6.5 16.5 H13.5 A2.5 2.5 0 0 0 16 14 V13"/>'],
    "edit": ['<path d="M12.9 4.1 C13.5 3.5 14.5 3.5 15.1 4.1 L15.9 4.9 C16.5 5.5 16.5 6.5 15.9 7.1 L7.8 15.2 C7.5 15.5 7.1 15.7 6.7 15.8 L3.9 16.3 L4.4 13.4 C4.5 13 4.7 12.6 5 12.3 Z"/>',
             '<path d="M11.2 5.8 L14.2 8.8"/>'],
    "more": ['<circle cx="4.5" cy="10" r="0.75"/>', '<circle cx="10" cy="10" r="0.75"/>', '<circle cx="15.5" cy="10" r="0.75"/>'],
    "globe": ['<circle cx="10" cy="10" r="6.5"/>', '<path d="M10 3.5 C7.5 5.5 7 8 7 10 C7 12 7.5 14.5 10 16.5 C12.5 14.5 13 12 13 10 C13 8 12.5 5.5 10 3.5 Z"/>', '<path d="M3.5 10 H16.5"/>'],
    "folder": ['<path d="M3 6.5 A2.5 2.5 0 0 1 5.5 4 H8 C8.8 4 9.3 4.3 9.8 4.9 L10.4 5.6 C10.7 5.9 11 6 11.4 6 H14.5 A2.5 2.5 0 0 1 17 8.5 V13.5 A2.5 2.5 0 0 1 14.5 16 H5.5 A2.5 2.5 0 0 1 3 13.5 Z"/>'],
    "chevron-left": ['<path d="M12.5 5 C10.5 7 9 8.5 7.5 10 C9 11.5 10.5 13 12.5 15"/>'],
    "code": ['<path d="M7.5 6 C5.8 7.7 4.8 8.8 3.8 10 C4.8 11.2 5.8 12.3 7.5 14"/>', '<path d="M12.5 6 C14.2 7.7 15.2 8.8 16.2 10 C15.2 11.2 14.2 12.3 12.5 14"/>', '<path d="M11 4.5 C10.4 7.5 9.6 12.5 9 15.5"/>'],
    "warning": ['<path d="M8.4 4.4 C9.1 3.2 10.9 3.2 11.6 4.4 L16.6 13.4 C17.2 14.5 16.4 15.8 15.2 15.8 H4.8 C3.6 15.8 2.8 14.5 3.4 13.4 Z"/>', '<path d="M10 8 V11"/>', '<path d="M10 13.3 H10.01"/>'],
    "delete": ['<path d="M4 5.5 H16"/>', '<path d="M8 5.5 V4.5 A1 1 0 0 1 9 3.5 H11 A1 1 0 0 1 12 4.5 V5.5"/>',
               '<path d="M5.5 5.5 L6.2 14.8 A2.5 2.5 0 0 0 8.7 17 H11.3 A2.5 2.5 0 0 0 13.8 14.8 L14.5 5.5"/>',
               '<path d="M8.6 9 V13.5"/>', '<path d="M11.4 9 V13.5"/>'],
}


def scale_path_d(d, k):
    """Scale an absolute-command path string (M L H V C S A Z) by k; arc flags untouched."""
    import re
    out = []
    for cmd, args in re.findall(r"([MLHVCSAZ])([^MLHVCSAZ]*)", d):
        nums = [float(x) for x in re.findall(r"-?\d+\.?\d*", args)]
        if cmd == "A":
            nums = [v * k if i % 7 in (0, 1, 5, 6) else v for i, v in enumerate(nums)]
        else:
            nums = [v * k for v in nums]
        out.append(cmd + " ".join(f"{v:.2f}".rstrip("0").rstrip(".") for v in nums))
    return " ".join(out)


def scale_parts(parts, k):
    import re
    res = []
    for e in parts:
        e = re.sub(r' d="([^"]+)"', lambda m: f' d="{scale_path_d(m.group(1), k)}"', e)
        e = re.sub(r'(cx|cy|r)="([\d.]+)"', lambda m: f'{m.group(1)}="{float(m.group(2)) * k:.2f}"', e)
        res.append(e)
    return res


CANDIDATES = {
    "base":  dict(sw=1.5,  cap="round", join="round", r=2.0),
    "w125":  dict(sw=1.25, cap="round", join="round", r=2.0),
    "w175":  dict(sw=1.75, cap="round", join="round", r=2.0),
    "sharp": dict(sw=1.5,  cap="butt",  join="miter", r=0.5),
    "r1":    dict(sw=1.5,  cap="round", join="round", r=1.0),
    "r4":    dict(sw=1.5,  cap="round", join="round", r=4.0),
}


def svg(parts, sw, cap, join, size=20):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" fill="none" '
            f'stroke="currentColor" stroke-width="{sw:g}" stroke-linecap="{cap}" stroke-linejoin="{join}">'
            f'{"".join(parts)}</svg>\n')


def main():
    OUT.mkdir(exist_ok=True)
    for f in OUT.glob("*.svg"):
        f.unlink()
    for name, c in CANDIDATES.items():
        for gname, parts in glyphs(c["r"]).items():
            (OUT / f"{gname}-{name}-20.svg").write_text(svg(parts, c["sw"], c["cap"], c["join"]))
    for gname, parts in FLUID.items():
        (OUT / f"{gname}-fluid-20.svg").write_text(svg(parts, 1.5, "round", "round"))
    # the 16 master: geometry x0.8 (so 20 grid -> 16), stroke kept at 1.5 in 16 units, detail simplified
    for gname, parts in glyphs(1.6, detail=False, k=0.8).items():
        (OUT / f"{gname}-m16-16.svg").write_text(svg(parts, 1.5, "round", "round", size=16))
    for gname, parts in FLUID.items():
        if gname == "document":
            parts = [parts[0], parts[1], '<path d="M7.6 12.5 H12.4"/>']   # one line at 16
        if gname == "delete":
            parts = parts[:3]   # no inner lines at 16
        scaled = glyphs(2.0, detail=False, k=0.8)["memory"] if gname == "memory" else scale_parts(parts, 0.8)
        (OUT / f"{gname}-fluid16-16.svg").write_text(svg(scaled, 1.5, "round", "round", size=16))
    print("wrote", len(list(OUT.glob("*.svg"))), "svgs to", OUT)


if __name__ == "__main__":
    main()
