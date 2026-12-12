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
    # the 16 master: geometry x0.8 (so 20 grid -> 16), stroke kept at 1.5 in 16 units, detail simplified
    for gname, parts in glyphs(1.6, detail=False, k=0.8).items():
        (OUT / f"{gname}-m16-16.svg").write_text(svg(parts, 1.5, "round", "round", size=16))
    print("wrote", len(list(OUT.glob("*.svg"))), "svgs to", OUT)


if __name__ == "__main__":
    main()
