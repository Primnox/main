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


# Fluid redraw: same 20 grid, 1.5 round stroke. Papers and cards keep a radius of 2 to 2.5: at 3.5
# the two sheets of Copy were two circles and a document was a phone (redrawn 2026-12-16). Other
# corners are soft curves, and
# shapes lean on the drop: leaf-shaped plane, blob bubble with a drip tail, curved search handle.
FLUID = {
    "search": ['<circle cx="8.5" cy="8.5" r="5.5"/>', '<path d="M12.6 12.8 C14.2 14.2 15.4 15.6 17 17.2"/>'],
    "document": ['<path d="M5 4.5 A2 2 0 0 1 7 2.5 H11 L15 6.5 V15.5 A2 2 0 0 1 13 17.5 H7 A2 2 0 0 1 5 15.5 Z"/>', '<path d="M11 2.5 V5.5 A1 1 0 0 0 12 6.5 H15"/>', '<path d="M7.8 10.5 H12.2"/>', '<path d="M7.8 13.7 H10.6"/>'],
    "send": ['<path d="M3.6 4.4 C3.4 3.4 4.4 2.9 5.2 3.4 L16 9.2 C16.9 9.7 16.9 10.3 16 10.8 L5.2 16.6 C4.4 17.1 3.4 16.6 3.6 15.6 C3.9 13.8 4.6 11.6 6 10 C4.6 8.4 3.9 6.2 3.6 4.4 Z"/>'],
    "copy": ['<path d="M3 9.5 A2 2 0 0 1 5 7.5 H10.5 A2 2 0 0 1 12.5 9.5 V15.5 A2 2 0 0 1 10.5 17.5 H5 A2 2 0 0 1 3 15.5 Z"/>', '<path d="M7.5 7.5 V4.5 A2 2 0 0 1 9.5 2.5 H15 A2 2 0 0 1 17 4.5 V10.5 A2 2 0 0 1 15 12.5 H12.5"/>'],
    "chat": ['<path d="M10 3.5 C13.8 3.5 17 6 17 9.4 C17 12.8 13.8 15.3 10 15.3 C9.3 15.3 8.6 15.2 8 15 L5.2 16.8 C4.7 17.1 4.2 16.6 4.4 16.1 L5.2 13.9 C3.9 12.9 3 11.3 3 9.4 C3 6 6.2 3.5 10 3.5 Z"/>'],
    "memory": glyphs(2.0)["memory"],
    "add": ['<path d="M10 4.5 V15.5"/>', '<path d="M4.5 10 H15.5"/>'],
    "dismiss": ['<path d="M5.2 5.2 C8 8 12 12 14.8 14.8"/>', '<path d="M14.8 5.2 C12 8 8 12 5.2 14.8"/>'],
    "check": ['<path d="M4.5 10.6 L8.2 14.3 L15.5 6.2"/>'],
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
    "pin": ['<path d="M7.2 3 H12.8"/>', '<path d="M8 3 V7.6 L5.9 10.6 A1 1 0 0 0 6.7 12.2 H13.3 A1 1 0 0 0 14.1 10.6 L12 7.6 V3"/>', '<path d="M10 12.2 V17"/>'],
    "history": ['<path d="M4.4 10 A5.6 5.6 0 1 0 5.8 6.3"/>', '<path d="M5.8 3.4 V6.3 H8.7"/>', '<path d="M10 7 V10 L12.2 11.4"/>'],
    "eye": ['<path d="M2.8 10 C4.4 6.8 7 5.2 10 5.2 C13 5.2 15.6 6.8 17.2 10 C15.6 13.2 13 14.8 10 14.8 C7 14.8 4.4 13.2 2.8 10 Z"/>', '<circle cx="10" cy="10" r="2.2"/>'],
    "eye-off": ['<path d="M8 5.4 C8.6 5.3 9.3 5.2 10 5.2 C13 5.2 15.6 6.8 17.2 10 C16.7 11 16.1 11.9 15.4 12.6"/>', '<path d="M12.9 14.3 C12 14.6 11 14.8 10 14.8 C7 14.8 4.4 13.2 2.8 10 C3.6 8.4 4.7 7.2 6 6.4"/>', '<path d="M8.5 8.5 A2.2 2.2 0 0 0 11.5 11.5"/>', '<path d="M4 4 L16 16"/>'],
    "shield": ['<path d="M10 3 C12 4.4 14 5 16 5.1 V9.5 C16 13 13.5 15.6 10 17 C6.5 15.6 4 13 4 9.5 V5.1 C6 5 8 4.4 10 3 Z"/>', '<path d="M7.4 10 L9.2 11.8 L12.8 8.2"/>'],
    "keyboard": ['<path d="M3 7.5 A2.5 2.5 0 0 1 5.5 5 H14.5 A2.5 2.5 0 0 1 17 7.5 V12.5 A2.5 2.5 0 0 1 14.5 15 H5.5 A2.5 2.5 0 0 1 3 12.5 Z"/>', '<path d="M6.3 8.3 H6.31"/>', '<path d="M8.8 8.3 H8.81"/>', '<path d="M11.3 8.3 H11.31"/>', '<path d="M13.7 8.3 H13.71"/>', '<path d="M6.5 11.8 H13.5"/>'],
    "lightbulb": ['<path d="M10 2.8 C7 2.8 5 5 5 7.6 C5 9.3 5.8 10.3 6.7 11.3 C7.3 12 7.6 12.6 7.6 13.4 H12.4 C12.4 12.6 12.7 12 13.3 11.3 C14.2 10.3 15 9.3 15 7.6 C15 5 13 2.8 10 2.8 Z"/>', '<path d="M8 15.6 H12"/>', '<path d="M8.8 17.4 H11.2"/>'],
    "check-circle": ['<circle cx="10" cy="10" r="6.8"/>', '<path d="M6.8 10.2 L9 12.4 L13.2 8"/>'],
    "help": ['<circle cx="10" cy="10" r="6.8"/>', '<path d="M8.2 8 C8.3 6.9 9.1 6.3 10 6.3 C11 6.3 11.8 7 11.8 7.9 C11.8 9.3 10 9.3 10 10.8"/>', '<path d="M10 13.4 H10.01"/>'],
    "upload": ['<path d="M10 12.5 V4"/>', '<path d="M6.5 7.2 C8 5.8 9 4.8 10 3.8 C11 4.8 12 5.8 13.5 7.2"/>', '<path d="M4 13 V14 A2.5 2.5 0 0 0 6.5 16.5 H13.5 A2.5 2.5 0 0 0 16 14 V13"/>'],
    "sync": ['<path d="M4.5 9 A5.5 5.5 0 0 1 14.6 6.4"/>', '<path d="M14.8 3.6 V6.6 H11.8"/>', '<path d="M15.5 11 A5.5 5.5 0 0 1 5.4 13.6"/>', '<path d="M5.2 16.4 V13.4 H8.2"/>'],
    "undo": ['<path d="M4.5 9 H12 A3.5 3.5 0 0 1 12 16 H8"/>', '<path d="M7.5 5.5 C6.2 6.9 5.5 7.8 4.5 9 C5.5 10.2 6.2 11.1 7.5 12.5"/>'],
    "sparkle": ['<path d="M10 3 C10.4 7 11.6 8.4 16 10 C11.6 11.6 10.4 13 10 17 C9.6 13 8.4 11.6 4 10 C8.4 8.4 9.6 7 10 3 Z"/>'],
    "settings": ['<path d="M10.00 2.35 L10.66 2.51 L11.25 2.93 L11.73 3.53 L12.13 4.15 L12.48 4.67 L12.88 5.02 L13.37 5.19 L14.00 5.23 L14.74 5.26 L15.50 5.39 L16.16 5.69 L16.63 6.17 L16.82 6.82 L16.74 7.55 L16.47 8.27 L16.13 8.92 L15.85 9.49 L15.75 10.00 L15.85 10.51 L16.13 11.08 L16.47 11.73 L16.74 12.45 L16.82 13.18 L16.63 13.82 L16.16 14.31 L15.50 14.61 L14.74 14.74 L14.00 14.77 L13.37 14.81 L12.88 14.98 L12.48 15.33 L12.13 15.85 L11.73 16.47 L11.25 17.07 L10.66 17.49 L10.00 17.65 L9.34 17.49 L8.75 17.07 L8.27 16.47 L7.87 15.85 L7.52 15.33 L7.12 14.98 L6.63 14.81 L6.00 14.77 L5.26 14.74 L4.50 14.61 L3.84 14.31 L3.37 13.83 L3.18 13.18 L3.26 12.45 L3.53 11.73 L3.87 11.08 L4.15 10.51 L4.25 10.00 L4.15 9.49 L3.87 8.92 L3.53 8.27 L3.26 7.55 L3.18 6.82 L3.37 6.18 L3.84 5.69 L4.50 5.39 L5.26 5.26 L6.00 5.23 L6.63 5.19 L7.13 5.02 L7.52 4.67 L7.87 4.15 L8.27 3.53 L8.75 2.93 L9.34 2.51 Z"/>', '<circle cx="10" cy="10" r="2.4"/>'],
    "tasklist": ['<path d="M4 6.5 A2.5 2.5 0 0 1 6.5 4 H13.5 A2.5 2.5 0 0 1 16 6.5 V13.5 A2.5 2.5 0 0 1 13.5 16 H6.5 A2.5 2.5 0 0 1 4 13.5 Z"/>', '<path d="M7.5 8 H12.5"/>', '<path d="M7.5 12 H11"/>'],
    "document-edit": ['<path d="M15 8 V6.5 L11 2.5 H7 A2 2 0 0 0 5 4.5 V15.5 A2 2 0 0 0 7 17.5 H8.8"/>', '<path d="M11 2.5 V5.5 A1 1 0 0 0 12 6.5 H15"/>', '<path d="M11 16.5 L11.4 14.4 L15.2 10.6 C15.6 10.2 16.3 10.2 16.7 10.6 C17.1 11 17.1 11.7 16.7 12.1 L12.9 15.9 Z"/>'],
    "terminal": ['<path d="M3 6.5 A2.5 2.5 0 0 1 5.5 4 H14.5 A2.5 2.5 0 0 1 17 6.5 V13.5 A2.5 2.5 0 0 1 14.5 16 H5.5 A2.5 2.5 0 0 1 3 13.5 Z"/>', '<path d="M6.5 8.5 L8.8 10.4 L6.5 12.3"/>', '<path d="M10.5 12.5 H13.5"/>'],
    "desktop": ['<path d="M3 5.5 A2 2 0 0 1 5 3.5 H15 A2 2 0 0 1 17 5.5 V12 A2 2 0 0 1 15 14 H5 A2 2 0 0 1 3 12 Z"/>', '<path d="M7.5 16.5 H12.5"/>', '<path d="M10 14 V16.5"/>'],
    "cursor": ['<path d="M4.6 4.1 C4.4 3.5 5 3 5.6 3.3 L16.2 8.7 C16.8 9 16.7 9.8 16.1 10 L11.4 11.4 L9.5 15.9 C9.2 16.5 8.4 16.4 8.2 15.8 Z"/>'],
    "branch": ['<circle cx="6" cy="5.5" r="1.8"/>', '<circle cx="6" cy="14.5" r="1.8"/>', '<circle cx="14" cy="8" r="1.8"/>', '<path d="M6 7.3 V12.7"/>', '<path d="M14 9.8 C14 12.6 9 11 6.4 12.8"/>'],
    "rename": ['<path d="M10 4 V16"/>', '<path d="M7.5 4 H12.5"/>', '<path d="M7.5 16 H12.5"/>'],
    "panel-left": ['<path d="M3 6.5 A2.5 2.5 0 0 1 5.5 4 H14.5 A2.5 2.5 0 0 1 17 6.5 V13.5 A2.5 2.5 0 0 1 14.5 16 H5.5 A2.5 2.5 0 0 1 3 13.5 Z"/>', '<path d="M7.5 4 V16"/>', '<path d="M10.7 8 L12.7 10 L10.7 12"/>'],
    "panel-left-close": ['<path d="M3 6.5 A2.5 2.5 0 0 1 5.5 4 H14.5 A2.5 2.5 0 0 1 17 6.5 V13.5 A2.5 2.5 0 0 1 14.5 16 H5.5 A2.5 2.5 0 0 1 3 13.5 Z"/>', '<path d="M7.5 4 V16"/>', '<path d="M12.7 8 L10.7 10 L12.7 12"/>'],
    "panel-right": ['<path d="M3 6.5 A2.5 2.5 0 0 1 5.5 4 H14.5 A2.5 2.5 0 0 1 17 6.5 V13.5 A2.5 2.5 0 0 1 14.5 16 H5.5 A2.5 2.5 0 0 1 3 13.5 Z"/>', '<path d="M12.5 4 V16"/>'],
    "folder-open": ['<path d="M3 13.5 V6.5 A2.5 2.5 0 0 1 5.5 4 H8 C8.8 4 9.3 4.3 9.8 4.9 L10.4 5.6 C10.7 5.9 11 6 11.4 6 H14.5 A2.5 2.5 0 0 1 17 8 V9"/>', '<path d="M3.2 15.5 L4.7 10.5 C4.9 9.8 5.5 9.3 6.2 9.3 H16.2 C17 9.3 17.6 10 17.4 10.8 L16.4 14.8 C16.2 15.5 15.6 16 14.8 16 H4.5 A1.3 1.3 0 0 1 3.2 15.5 Z"/>'],
    "wand": ['<path d="M3.8 16.2 L10.4 9.6"/>', '<path d="M13.8 2.8 C14.1 5 14.9 5.9 17.2 6.2 C14.9 6.5 14.1 7.4 13.8 9.6 C13.5 7.4 12.7 6.5 10.4 6.2 C12.7 5.9 13.5 5 13.8 2.8 Z"/>', '<path d="M5.5 4 V6.4"/>', '<path d="M4.3 5.2 H6.7"/>'],
    "stop": ['<path d="M5 6.8 A1.8 1.8 0 0 1 6.8 5 H13.2 A1.8 1.8 0 0 1 15 6.8 V13.2 A1.8 1.8 0 0 1 13.2 15 H6.8 A1.8 1.8 0 0 1 5 13.2 Z"/>'],
    "lock": ['<path d="M5 10 A2 2 0 0 1 7 8 H13 A2 2 0 0 1 15 10 V14.5 A2 2 0 0 1 13 16.5 H7 A2 2 0 0 1 5 14.5 Z"/>', '<path d="M7.5 8 V6.5 A2.5 2.5 0 0 1 12.5 6.5 V8"/>', '<path d="M10 11.8 V12.6"/>'],
    "lock-open": ['<path d="M5 10 A2 2 0 0 1 7 8 H13 A2 2 0 0 1 15 10 V14.5 A2 2 0 0 1 13 16.5 H7 A2 2 0 0 1 5 14.5 Z"/>', '<path d="M7.5 8 V5.2 A2.5 2.5 0 0 1 12.4 4.5"/>', '<path d="M10 11.8 V12.6"/>'],
    "image": ['<path d="M3.5 7 A2.5 2.5 0 0 1 6 4.5 H14 A2.5 2.5 0 0 1 16.5 7 V13 A2.5 2.5 0 0 1 14 15.5 H6 A2.5 2.5 0 0 1 3.5 13 Z"/>', '<circle cx="12.7" cy="8" r="1.1"/>', '<path d="M3.8 13.4 L6.8 10.5 C7.4 9.9 8.3 9.9 8.9 10.5 L13.6 15.2"/>'],
    "clock": ['<circle cx="10" cy="10" r="6.8"/>', '<path d="M10 6.2 V10 L12.6 11.6"/>'],
    "archive": ['<path d="M3 5.5 A1 1 0 0 1 4 4.5 H16 A1 1 0 0 1 17 5.5 V7 A1 1 0 0 1 16 8 H4 A1 1 0 0 1 3 7 Z"/>', '<path d="M4.5 8 V13.5 A2.5 2.5 0 0 0 7 16 H13 A2.5 2.5 0 0 0 15.5 13.5 V8"/>', '<path d="M8.5 11 H11.5"/>'],
    "arrow-up": ['<path d="M10.00 16.00 L10.00 4.00"/>', '<path d="M5.50 8.50 C7.00 7.00 8.70 5.50 10.00 4.00 C11.30 5.50 13.00 7.00 14.50 8.50"/>'],
    "arrow-right": ['<path d="M4.00 10.00 L16.00 10.00"/>', '<path d="M11.50 5.50 C13.00 7.00 14.50 8.70 16.00 10.00 C14.50 11.30 13.00 13.00 11.50 14.50"/>'],
    "arrow-down": ['<path d="M10.00 4.00 L10.00 16.00"/>', '<path d="M14.50 11.50 C13.00 13.00 11.30 14.50 10.00 16.00 C8.70 14.50 7.00 13.00 5.50 11.50"/>'],
    "arrow-left": ['<path d="M16.00 10.00 L4.00 10.00"/>', '<path d="M8.50 14.50 C7.00 13.00 5.50 11.30 4.00 10.00 C5.50 8.70 7.00 7.00 8.50 5.50"/>'],
    "chevron-up": ['<path d="M5 12.5 C7 10.5 8.5 9 10 7.5 C11.5 9 13 10.5 15 12.5"/>'],
    "minus": ['<path d="M4.5 10 H15.5"/>'],
    "play": ['<path d="M7 4.9 C7 4 8 3.5 8.7 4 L15.6 8.9 C16.3 9.4 16.3 10.6 15.6 11.1 L8.7 16 C8 16.5 7 16 7 15.1 Z"/>'],
    "circle": ['<circle cx="10" cy="10" r="6.8"/>'],
    "calendar": ['<path d="M3.5 6.5 A2.5 2.5 0 0 1 6.0 4 H14.0 A2.5 2.5 0 0 1 16.5 6.5 V13.5 A2.5 2.5 0 0 1 14.0 16 H6.0 A2.5 2.5 0 0 1 3.5 13.5 Z"/>', '<path d="M3.5 8.5 H16.5"/>', '<path d="M7 2.8 V5.2"/>', '<path d="M13 2.8 V5.2"/>'],
    "info": ['<circle cx="10" cy="10" r="6.8"/>', '<path d="M10 9 V13"/>', '<path d="M10 6.8 H10.01"/>'],
    "error-circle": ['<circle cx="10" cy="10" r="6.8"/>', '<path d="M10 6.5 V10.5"/>', '<path d="M10 13.2 H10.01"/>'],
    "bookmark": ['<path d="M6 4.5 A1.5 1.5 0 0 1 7.5 3 H12.5 A1.5 1.5 0 0 1 14 4.5 V16.5 C12.4 15.2 11.3 14.2 10 13.5 C8.7 14.2 7.6 15.2 6 16.5 Z"/>'],
    "sun": ['<circle cx="10" cy="10" r="3"/>', '<path d="M15.40 10.00 L17.20 10.00"/>', '<path d="M13.82 13.82 L15.09 15.09"/>', '<path d="M10.00 15.40 L10.00 17.20"/>', '<path d="M6.18 13.82 L4.91 15.09"/>', '<path d="M4.60 10.00 L2.80 10.00"/>', '<path d="M6.18 6.18 L4.91 4.91"/>', '<path d="M10.00 4.60 L10.00 2.80"/>', '<path d="M13.82 6.18 L15.09 4.91"/>'],
    "moon": ['<path d="M15.5 11.5 A6 6 0 1 1 8.5 4.5 A4.7 4.7 0 0 0 15.5 11.5 Z"/>'],
    "attach": ['<path d="M14.8 9.2 L9.2 14.8 C7.9 16.1 5.8 16.1 4.5 14.8 C3.2 13.5 3.2 11.4 4.5 10.1 L10.8 3.8 C11.9 2.7 13.7 2.7 14.8 3.8 C15.9 4.9 15.9 6.7 14.8 7.8 L8.8 13.8 C8.2 14.4 7.2 14.4 6.6 13.8 C6 13.2 6 12.2 6.6 11.6 L11.8 6.4"/>'],
    "flash": ['<path d="M11.2 2.8 L5 11 H9.4 L8.6 17.2 L15 8.8 H10.5 Z"/>'],
    "location": ['<path d="M10 17 C10 17 4.5 12.2 4.5 8.3 A5.5 5.5 0 0 1 15.5 8.3 C15.5 12.2 10 17 10 17 Z"/>', '<circle cx="10" cy="8.3" r="1.9"/>'],
    "wrench": ['<path d="M12.6 3.6 A3.8 3.8 0 0 0 9.4 8.8 L3.9 14.3 A1.7 1.7 0 0 0 6.3 16.7 L11.8 11.2 A3.8 3.8 0 0 0 16.4 7.4 L13.9 9.9 L10.1 6.1 Z"/>'],
    "plug": ['<path d="M7.5 3.5 V7.5"/>', '<path d="M12.5 3.5 V7.5"/>', '<path d="M5.5 7.5 H14.5 V10 A4.5 4.5 0 0 1 5.5 10 Z"/>', '<path d="M10 14.5 V16.5"/>'],
    "organization": ['<path d="M4.5 16.5 V5.5 A1.5 1.5 0 0 1 6 4 H11 A1.5 1.5 0 0 1 12.5 5.5 V16.5"/>', '<path d="M12.5 9 H14 A1.5 1.5 0 0 1 15.5 10.5 V16.5"/>', '<path d="M3.5 16.5 H16.5"/>', '<path d="M7.3 7 H7.31"/>', '<path d="M9.7 7 H9.71"/>', '<path d="M7.3 10 H7.31"/>', '<path d="M9.7 10 H9.71"/>'],
    "note": ['<path d="M4 6.5 A2.5 2.5 0 0 1 6.5 4 H13.5 A2.5 2.5 0 0 1 16 6.5 V11 L11 16 H6.5 A2.5 2.5 0 0 1 4 13.5 Z"/>', '<path d="M16 11 H13.5 A2.5 2.5 0 0 0 11 13.5 V16"/>'],
    "expand": ['<path d="M4 7.5 V6.5 A2.5 2.5 0 0 1 6.5 4 H7.5"/>', '<path d="M12.5 4 H13.5 A2.5 2.5 0 0 1 16 6.5 V7.5"/>', '<path d="M16 12.5 V13.5 A2.5 2.5 0 0 1 13.5 16 H12.5"/>', '<path d="M7.5 16 H6.5 A2.5 2.5 0 0 1 4 13.5 V12.5"/>'],
    "collapse": ['<path d="M7.5 4 V5.5 A2 2 0 0 1 5.5 7.5 H4"/>', '<path d="M16 7.5 H14.5 A2 2 0 0 1 12.5 5.5 V4"/>', '<path d="M12.5 16 V14.5 A2 2 0 0 1 14.5 12.5 H16"/>', '<path d="M4 12.5 H5.5 A2 2 0 0 1 7.5 14.5 V16"/>'],
    "usage": ['<circle cx="10" cy="10" r="6.5"/>', '<path d="M10 10 V3.5"/>', '<path d="M10 10 H16.5"/>'],
    "thumb-up": ['<path d="M7 9 V16 H5 A1 1 0 0 1 4 15 V10 A1 1 0 0 1 5 9 Z"/>', '<path d="M7 9 L9.6 3.8 C10.4 3.6 11.5 4.3 11.4 5.4 L11 8 H15 A1.5 1.5 0 0 1 16.4 9.9 L15.4 14.6 A2 2 0 0 1 13.4 16 H7"/>'],
    "thumb-down": ['<path d="M13.00 11.00 V4.00 H15.00 A1.00 1.00 0 0 1 16.00 5.00 V10.00 A1.00 1.00 0 0 1 15.00 11.00 Z"/>', '<path d="M13.00 11.00 L10.40 16.20 C9.60 16.40 8.50 15.70 8.60 14.60 L9.00 12.00 H5.00 A1.50 1.50 0 0 1 3.60 10.10 L4.60 5.40 A2.00 2.00 0 0 1 6.60 4.00 H13.00"/>'],
    "text-t": ['<path d="M5 6.5 V5 H15 V6.5"/>', '<path d="M10 5 V15"/>', '<path d="M8.3 15 H11.7"/>'],
    "text-font": ['<path d="M5.5 15.5 L10 4.5 L14.5 15.5"/>', '<path d="M7.2 11.8 H12.8"/>'],
    "list": ['<path d="M5 6 H5.01"/>', '<path d="M5 10 H5.01"/>', '<path d="M5 14 H5.01"/>', '<path d="M8.5 6 H15.5"/>', '<path d="M8.5 10 H15.5"/>', '<path d="M8.5 14 H15.5"/>'],
    "share": ['<circle cx="14.5" cy="5.5" r="1.9"/>', '<circle cx="5.5" cy="10" r="1.9"/>', '<circle cx="14.5" cy="14.5" r="1.9"/>', '<path d="M7.2 9.1 L12.8 6.4"/>', '<path d="M7.2 10.9 L12.8 13.6"/>'],
    "record": ['<circle cx="10" cy="10" r="6.8"/>', '<circle cx="10" cy="10" r="2.6"/>'],
    "ban": ['<circle cx="10" cy="10" r="6.8"/>', '<path d="M5.2 5.2 L14.8 14.8"/>'],
    "key": ['<circle cx="6.8" cy="13.2" r="2.9"/>', '<path d="M8.9 11.1 L16 4"/>', '<path d="M13.4 6.6 L15.4 8.6"/>'],
    "emoji": ['<circle cx="10" cy="10" r="6.8"/>', '<path d="M7.6 8.3 H7.61"/>', '<path d="M12.4 8.3 H12.41"/>', '<path d="M7.3 11.6 C8 13 9 13.6 10 13.6 C11 13.6 12 13 12.7 11.6"/>'],
    "folder-add": ['<path d="M3 6.5 A2.5 2.5 0 0 1 5.5 4 H8 C8.8 4 9.3 4.3 9.8 4.9 L10.4 5.6 C10.7 5.9 11 6 11.4 6 H14.5 A2.5 2.5 0 0 1 17 8.5 V13.5 A2.5 2.5 0 0 1 14.5 16 H5.5 A2.5 2.5 0 0 1 3 13.5 Z"/>', '<path d="M10 9.5 V13.5"/>', '<path d="M8 11.5 H12"/>'],
    "options": ['<path d="M3.5 7 H7.3"/>', '<path d="M12.7 7 H16.5"/>', '<circle cx="10" cy="7" r="2.2"/>', '<path d="M3.5 13 H7.3"/>', '<path d="M12.7 13 H16.5"/>', '<circle cx="10" cy="13" r="2.2"/>'],
    "shield-error": ['<path d="M10 3 C12 4.4 14 5 16 5.1 V9.5 C16 13 13.5 15.6 10 17 C6.5 15.6 4 13 4 9.5 V5.1 C6 5 8 4.4 10 3 Z"/>', '<path d="M10 7.5 V10.5"/>', '<path d="M10 12.6 H10.01"/>'],
    "shield-key": ['<path d="M10 3 C12 4.4 14 5 16 5.1 V9.5 C16 13 13.5 15.6 10 17 C6.5 15.6 4 13 4 9.5 V5.1 C6 5 8 4.4 10 3 Z"/>', '<circle cx="10" cy="9.2" r="1.5"/>', '<path d="M10 10.7 V13"/>'],
    "document-search": ['<path d="M15 8.5 V6.5 L11 2.5 H7 A2 2 0 0 0 5 4.5 V15.5 A2 2 0 0 0 7 17.5 H9"/>', '<path d="M11 2.5 V5.5 A1 1 0 0 0 12 6.5 H15"/>', '<circle cx="12.8" cy="13.2" r="2.6"/>', '<path d="M14.7 15.1 L16.8 17.2"/>'],
    "book": ['<path d="M5 15.5 V5 A2 2 0 0 1 7 3 H14 A1 1 0 0 1 15 4 V13.5 H7 A2 2 0 0 0 5 15.5 A2 2 0 0 0 7 17 H15"/>'],
    "box": ['<path d="M10 3 L16 6.2 V13.8 L10 17 L4 13.8 V6.2 Z"/>', '<path d="M4 6.2 L10 9.4 L16 6.2"/>', '<path d="M10 9.4 V17"/>'],
    "bug": ['<path d="M10 6 A3.5 3.5 0 0 1 13.5 9.5 V11.5 A3.5 3.5 0 0 1 6.5 11.5 V9.5 A3.5 3.5 0 0 1 10 6 Z"/>', '<path d="M8.5 4.5 L10 6 L11.5 4.5"/>', '<path d="M6.5 10 H3.5"/>', '<path d="M13.5 10 H16.5"/>', '<path d="M6.7 13.3 L4 14.8"/>', '<path d="M13.3 13.3 L16 14.8"/>'],
    "comment": ['<path d="M4 6 A2 2 0 0 1 6 4 H14 A2 2 0 0 1 16 6 V11 A2 2 0 0 1 14 13 H9 L6 16 V13 A2 2 0 0 1 4 11 Z"/>'],
    "chat-multiple": ['<path d="M7 5 A2 2 0 0 1 9 3 H15 A2 2 0 0 1 17 5 V9 A2 2 0 0 1 15 11"/>', '<path d="M3 9.5 A2 2 0 0 1 5 7.5 H11 A2 2 0 0 1 13 9.5 V13 A2 2 0 0 1 11 15 H8 L5 17 V15 A2 2 0 0 1 3 13 Z"/>'],
    "chat-add": ['<path d="M10 3.5 C13.8 3.5 17 6 17 9.4 C17 12.8 13.8 15.3 10 15.3 C9.3 15.3 8.6 15.2 8 15 L5.2 16.8 C4.7 17.1 4.2 16.6 4.4 16.1 L5.2 13.9 C3.9 12.9 3 11.3 3 9.4 C3 6 6.2 3.5 10 3.5 Z"/>', '<path d="M10 6.8 V11.8"/>', '<path d="M7.5 9.3 H12.5"/>'],
    "print": ['<path d="M6.5 7 V3.5 H13.5 V7"/>', '<path d="M6.5 13 H5 A2 2 0 0 1 3 11 V9 A2 2 0 0 1 5 7 H15 A2 2 0 0 1 17 9 V11 A2 2 0 0 1 15 13 H13.5"/>', '<path d="M6.5 11 H13.5 V16.5 H6.5 Z"/>'],
    "square": ['<path d="M3.5 6.0 A2.5 2.5 0 0 1 6.0 3.5 H14.0 A2.5 2.5 0 0 1 16.5 6.0 V14.0 A2.5 2.5 0 0 1 14.0 16.5 H6.0 A2.5 2.5 0 0 1 3.5 14.0 Z"/>'],
    "speaker": ['<path d="M3.5 8.8 A0.8 0.8 0 0 1 4.3 8 H6.6 L9.8 5.2 C10.2 4.8 10.8 5.1 10.8 5.6 V14.4 C10.8 14.9 10.2 15.2 9.8 14.8 L6.6 12 H4.3 A0.8 0.8 0 0 1 3.5 11.2 Z"/>', '<path d="M13.3 7.8 C14.4 9 14.4 11 13.3 12.2"/>', '<path d="M15.4 5.8 C17.6 8.2 17.6 11.8 15.4 14.2"/>'],
    "music": ['<path d="M8 14.5 V5 L15 3.5 V13"/>', '<circle cx="6.2" cy="14.5" r="1.8"/>', '<circle cx="13.2" cy="13" r="1.8"/>'],
    "video": ['<path d="M3 7.5 A2.5 2.5 0 0 1 5.5 5 H14.5 A2.5 2.5 0 0 1 17 7.5 V12.5 A2.5 2.5 0 0 1 14.5 15 H5.5 A2.5 2.5 0 0 1 3 12.5 Z"/>', '<path d="M8.8 8 L12.2 10 L8.8 12 Z"/>'],
    "paintbrush": ['<path d="M16 4 C13 6 10.5 8.5 9 10.5 L11 12.5 C13 11 15.5 8 16 4 Z"/>', '<path d="M8.4 11.4 C6.5 11.4 5.5 12.5 5.5 14 C5.5 15.2 4.8 15.8 4 16 C6.5 17 9.5 16 9.8 13.5"/>'],
    "mention": ['<circle cx="10" cy="10" r="2.6"/>', '<path d="M12.6 8.2 V11.4 A1.7 1.7 0 0 0 16 11.4 V10 A6 6 0 1 0 12.4 15.4"/>'],
    "person": ['<circle cx="10" cy="7" r="3"/>', '<path d="M4.5 16.5 C4.7 13.5 7 12 10 12 C13 12 15.3 13.5 15.5 16.5"/>'],
    "people": ['<circle cx="7.5" cy="7.5" r="2.4"/>', '<path d="M3 16 C3.2 13.4 5 12 7.5 12 C10 12 11.8 13.4 12 16"/>', '<circle cx="13.5" cy="8.5" r="1.9"/>', '<path d="M13.2 12.2 C15.4 12.2 16.8 13.4 17 15.5"/>'],
    "pin-off": ['<path d="M7.2 3 H12.8"/>', '<path d="M8 3 V7.6 L5.9 10.6 A1 1 0 0 0 6.7 12.2 H13.3 A1 1 0 0 0 14.1 10.6 L12 7.6 V3"/>', '<path d="M10 12.2 V17"/>', '<path d="M4 4 L16 16"/>'],
    "record-stop": ['<circle cx="10" cy="10" r="6.8"/>', '<path d="M7.5 8.5 A1 1 0 0 1 8.5 7.5 H11.5 A1 1 0 0 1 12.5 8.5 V11.5 A1 1 0 0 1 11.5 12.5 H8.5 A1 1 0 0 1 7.5 11.5 Z"/>'],
    "shield-prohibited": ['<path d="M10 3 C12 4.4 14 5 16 5.1 V9.5 C16 13 13.5 15.6 10 17 C6.5 15.6 4 13 4 9.5 V5.1 C6 5 8 4.4 10 3 Z"/>', '<path d="M7 7 L13 13"/>'],
    "text-lines": ['<path d="M4.5 5.5 H15.5"/>', '<path d="M4.5 9 H15.5"/>', '<path d="M4.5 12.5 H11"/>'],
    "quote": ['<path d="M5 5 V15"/>', '<path d="M8.5 7 H15.5"/>', '<path d="M8.5 10 H15.5"/>', '<path d="M8.5 13 H13.5"/>'],
    "arrow-swap": ['<path d="M4 7 H15"/>', '<path d="M12.3 4.2 C13.3 5.4 14.2 6.2 15 7 C14.2 7.8 13.3 8.6 12.3 9.8"/>', '<path d="M16 13 H5"/>', '<path d="M7.7 10.2 C6.7 11.4 5.8 12.2 5 13 C5.8 13.8 6.7 14.6 7.7 15.8"/>'],
    "contrast": ['<circle cx="10" cy="10" r="6.8"/>', '<path d="M10 3.2 V16.8"/>', '<path d="M10 6 A4 4 0 0 1 10 14"/>'],
    "chip": ['<path d="M5.5 7.5 A2 2 0 0 1 7.5 5.5 H12.5 A2 2 0 0 1 14.5 7.5 V12.5 A2 2 0 0 1 12.5 14.5 H7.5 A2 2 0 0 1 5.5 12.5 Z"/>', '<path d="M8.5 3 V5.5"/>', '<path d="M11.5 3 V5.5"/>', '<path d="M8.5 14.5 V17"/>', '<path d="M11.5 14.5 V17"/>', '<path d="M3 8.5 H5.5"/>', '<path d="M3 11.5 H5.5"/>', '<path d="M14.5 8.5 H17"/>', '<path d="M14.5 11.5 H17"/>'],
    "window-new": ['<path d="M3 7.0 A2.5 2.5 0 0 1 5.5 4.5 H14.5 A2.5 2.5 0 0 1 17 7.0 V13.0 A2.5 2.5 0 0 1 14.5 15.5 H5.5 A2.5 2.5 0 0 1 3 13.0 Z"/>', '<path d="M10 7.8 V12.2"/>', '<path d="M7.8 10 H12.2"/>'],
    "slides": ['<path d="M3 7.0 A2.5 2.5 0 0 1 5.5 4.5 H14.5 A2.5 2.5 0 0 1 17 7.0 V13.0 A2.5 2.5 0 0 1 14.5 15.5 H5.5 A2.5 2.5 0 0 1 3 13.0 Z"/>', '<path d="M7 8.5 H13"/>', '<path d="M7 11.5 H11"/>'],
    "hand": ['<path d="M6.5 10.5 V6 A1 1 0 0 1 8.5 6 V9.5 V4.5 A1 1 0 0 1 10.5 4.5 V9.5 V5 A1 1 0 0 1 12.5 5 V10 V7 A1 1 0 0 1 14.5 7 V12 C14.5 15 12.5 17 10 17 C8 17 6.8 16 5.8 14.5 L3.8 11.5 A1 1 0 0 1 5.5 10.5 L6.5 12"/>'],
    "phone": ['<path d="M6 5.5 A2.5 2.5 0 0 1 8.5 3 H11.5 A2.5 2.5 0 0 1 14 5.5 V14.5 A2.5 2.5 0 0 1 11.5 17 H8.5 A2.5 2.5 0 0 1 6 14.5 Z"/>', '<path d="M9 14.5 H11"/>'],
    "table": ['<path d="M3.5 6 A2.5 2.5 0 0 1 6 3.5 H14 A2.5 2.5 0 0 1 16.5 6 V14 A2.5 2.5 0 0 1 14 16.5 H6 A2.5 2.5 0 0 1 3.5 14 Z"/>', '<path d="M3.5 7.8 H16.5"/>', '<path d="M3.5 12.2 H16.5"/>', '<path d="M8.5 3.5 V16.5"/>'],
    "palette": ['<path d="M10 3.3 C6.2 3.3 3.2 6.3 3.2 10 C3.2 13.7 6.2 16.7 9.6 16.7 C10.9 16.7 11.5 15.8 11.2 14.8 C10.8 13.5 11.6 12.4 13 12.4 H14.6 C16 12.4 16.8 11.4 16.8 9.8 C16.8 6.2 13.8 3.3 10 3.3 Z"/>', '<path d="M6.8 9.6 H6.81"/>', '<path d="M9 6.8 H9.01"/>', '<path d="M12.6 7.6 H12.61"/>'],
    "chart": ['<path d="M4 11 A1 1 0 0 1 5 10 H7.3 V16 H5 A1 1 0 0 1 4 15 Z"/>', '<path d="M7.3 5 A1 1 0 0 1 8.3 4 H11.7 A1 1 0 0 1 12.7 5 V16 H7.3 Z"/>', '<path d="M12.7 8 H15 A1 1 0 0 1 16 9 V15 A1 1 0 0 1 15 16 H12.7 Z"/>'],
    "board": ['<path d="M7.8 12.5 H5.5 A2 2 0 0 1 3.5 10.5 V5.5 A2 2 0 0 1 5.5 3.5 H10.5 A2 2 0 0 1 12.5 5.5 V7.8"/>', '<circle cx="12.2" cy="12.2" r="4.6"/>'],
    "redo": ['<path d="M13 4.5 C14.1 5.7 15.1 6.5 16 7.3 C15.1 8.1 14.1 8.9 13 10.1"/>', '<path d="M16 7.3 H8.5 A4.2 4.2 0 0 0 8.5 15.7 H11.5"/>'],
    "list-number": ['<path d="M4.4 4.6 L5.4 4 V7.8"/>', '<path d="M4.2 12.6 C4.4 11.4 6.4 11.5 6.2 12.9 C6.1 13.7 4.8 14.4 4.2 15.5 H6.4"/>', '<path d="M9 6 H16"/>', '<path d="M9 10 H16"/>', '<path d="M9 14 H16"/>'],
    "frame": ['<path d="M6.5 3.5 V16.5"/>', '<path d="M13.5 3.5 V16.5"/>', '<path d="M3.5 6.5 H16.5"/>', '<path d="M3.5 13.5 H16.5"/>'],
    "timer": ['<circle cx="10" cy="11" r="5.8"/>', '<path d="M10 8 V11 L12 12.4"/>', '<path d="M8.3 2.8 H11.7"/>'],
    "connector": ['<circle cx="5.2" cy="14.8" r="1.8"/>', '<circle cx="14.8" cy="5.2" r="1.8"/>', '<path d="M7 14.8 H8 A2 2 0 0 0 10 12.8 V7.2 A2 2 0 0 1 12 5.2 H13"/>'],
    "line": ['<path d="M4 16 L16 4"/>'],
    "align-left": ['<path d="M4 5 H16"/>', '<path d="M4 8.4 H11"/>', '<path d="M4 11.8 H16"/>', '<path d="M4 15.2 H11"/>'],
    "align-center": ['<path d="M4 5 H16"/>', '<path d="M6.5 8.4 H13.5"/>', '<path d="M4 11.8 H16"/>', '<path d="M6.5 15.2 H13.5"/>'],
    "align-right": ['<path d="M4 5 H16"/>', '<path d="M9 8.4 H16"/>', '<path d="M4 11.8 H16"/>', '<path d="M9 15.2 H16"/>'],
    "bold": ['<path d="M6.5 4.5 H10.8 A2.7 2.7 0 0 1 10.8 9.9 H6.5 Z"/>', '<path d="M6.5 9.9 H11.4 A2.8 2.8 0 0 1 11.4 15.5 H6.5 Z"/>'],
    "italic": ['<path d="M8.5 4.5 H13.5"/>', '<path d="M6.5 15.5 H11.5"/>', '<path d="M11.2 4.5 L8.8 15.5"/>'],
    "underline": ['<path d="M6 4 V9 A4 4 0 0 0 14 9 V4"/>', '<path d="M5 16.5 H15"/>'],
    "strike": ['<path d="M13.6 6.6 C13 4.9 11.7 4.2 10 4.2 C7.9 4.2 6.5 5.3 6.5 7 C6.5 8.6 7.6 9.4 10 10"/>', '<path d="M4 10 H16"/>', '<path d="M12.6 11.2 C13.3 11.7 13.6 12.3 13.6 13.1 C13.6 14.8 12.1 15.8 10 15.8 C8.1 15.8 6.7 15 6.2 13.4"/>'],
    "fill": ['<path d="M8.8 3.5 L15.2 9.9 L10.2 14.9 A1.6 1.6 0 0 1 7.9 14.9 L4.4 11.4 A1.6 1.6 0 0 1 4.4 9.1 L9.8 4.5"/>', '<path d="M4.2 10.2 H14.9"/>', '<path d="M16.4 13 C17.2 14.2 17.4 14.7 17.4 15.3 A1.1 1.1 0 0 1 15.2 15.3 C15.2 14.7 15.6 14.2 16.4 13 Z"/>'],
    "dropdown": ['<path d="M3 7.5 A2.5 2.5 0 0 1 5.5 5 H14.5 A2.5 2.5 0 0 1 17 7.5 V12.5 A2.5 2.5 0 0 1 14.5 15 H5.5 A2.5 2.5 0 0 1 3 12.5 Z"/>', '<path d="M7.8 9 L10 11.2 L12.2 9"/>'],
    "checkbox": ['<path d="M3.5 6 A2.5 2.5 0 0 1 6 3.5 H14 A2.5 2.5 0 0 1 16.5 6 V14 A2.5 2.5 0 0 1 14 16.5 H6 A2.5 2.5 0 0 1 3.5 14 Z"/>', '<path d="M6.8 10.2 L9 12.4 L13.2 8"/>'],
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
