"""draw — the model says what shapes, Primnox draws them in Paint.

Asked to "draw a perfect sun in the Paint app" on 2026-09-25, a local model
spent ten of its sixteen steps re-reading Paint's toolbar, mistyped a window
handle, dragged a circle with no height and planned four short diagonal lines
as rays, and ran out of steps with the canvas empty. The parts it got right
were the parts only it could do: Paint, and "a circle with rays around it".

So the split is: the model writes shapes in canvas terms (fractions of the
canvas, colours by name — `computer/shapes.py`), and this finds the canvas in
Paint's accessibility tree, selects Paint's own tool and colour for each
shape, draws the strokes with the real mouse behind one approval, and checks
the canvas afterwards, attaching a picture of it to the chat.

Paint only for now: its tool and colour names are read from the live window,
and any other app is refused in a sentence rather than guessed at.
"""
from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

import win32con
import win32gui
from PIL import ImageChops

from ..assets import service as assets
from ..chat import ephemeral
from ..computer import actions, cua_driver, failures, input_watch, presence, shapes, targets, tree, vision
from . import computer as computer_tools
from .registry import HIGH, ToolContext, ToolSpec, register

PAINT_PROCESS = "mspaint.exe"
PAINT_TOOLS = {"oval": "Oval", "rectangle": "Rectangle", "line": "Line", "pencil": "Pencil",
               "fill": "Fill"}
CANVAS_SUFFIX = "on canvas"          # "Using Brush tool on Canvas"
# Paint's default canvas, used to check a plan before the user is asked.
NOMINAL_CANVAS = (0, 0, 1152, 648)
STROKE_MS = 300
STROKE_STEPS = 20
SETTLE_S = 0.4
# A mark counts as drawn if anything changed this close to where it should be.
CHECK_RADIUS = 4


def _frame_origin(hwnd: int) -> tuple[int, int]:
    """Where the Cua Driver's window-local pixels start: the visible frame,
    which sits inside GetWindowRect by the invisible resize border."""
    frame = wintypes.RECT()
    ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(frame), ctypes.sizeof(frame))
    return frame.left, frame.top


def _canvas(snapshot: tree.Snapshot) -> "tree.Element | None":
    return next((e for e in snapshot.elements
                 if (e.name or "").strip().lower().endswith(CANVAS_SUFFIX)), None)


def _named(snapshot: tree.Snapshot, name: str, role: str) -> "tree.Element | None":
    wanted = name.strip().lower()
    return next((e for e in snapshot.elements
                 if e.role == role and (e.name or "").strip().lower() == wanted and e.patterns), None)


# Colour names people use — and small models, measured: "blue" — for colours
# Paint names otherwise. Its palette is Black, Grey, Dark red, Red, Orange,
# Yellow, Green, Turquoise, Indigo, Purple, White, Light grey, Brown, Rose,
# Gold, Light yellow, Lime, Light turquoise, Blue-grey, Lavender.
COLOUR_NAMES = {
    "blue": "Indigo", "dark blue": "Indigo", "navy": "Indigo",
    "light blue": "Turquoise", "sky blue": "Turquoise", "cyan": "Turquoise",
    "pink": "Rose", "gray": "Grey", "light gray": "Light grey", "dark grey": "Grey",
    "violet": "Purple", "magenta": "Purple", "light purple": "Lavender",
    "dark green": "Green", "light green": "Lime", "maroon": "Dark red",
    "beige": "Light yellow", "cream": "Light yellow", "tan": "Brown",
}


def _in_palette(colour: str, palette: list[str]) -> "str | None":
    """Paint's own name for a colour, or None when it has no such colour."""
    names = {name.lower(): name for name in palette}
    wanted = colour.strip().lower()
    if wanted in names:
        return names[wanted]
    alias = COLOUR_NAMES.get(wanted)
    return names.get(alias.lower()) if alias else None


def _palette(snapshot: tree.Snapshot) -> list[str]:
    return [e.name for e in snapshot.elements if e.role == "ListItem" and "invoke" in e.patterns]


def _describe(args: dict) -> str:
    listed = args.get("shapes") if isinstance(args.get("shapes"), list) else []
    words = shapes.describe([s for s in listed if isinstance(s, dict)])
    strokes = sum(len(step.strokes) + (1 if step.fill_at else 0)
                  for step in _nominal(args) or [])
    seconds = max(2, round(strokes * (STROKE_MS / 1000 + 0.15)))
    return ("Primnox wants to draw in Paint: " + ", ".join(words) + ".\n\n"
            f"Paint will come to the front and Primnox will draw with your mouse for about "
            f"{seconds} seconds. Your mouse and keyboard are held for that time, so nothing "
            "you do gets mixed into the drawing; hold Esc to stop it at any time. Your "
            "window comes back afterwards.")


def _nominal(args: dict) -> "list[shapes.Step] | None":
    try:
        return shapes.plan(args.get("shapes"), NOMINAL_CANVAS)
    except shapes.Refused:
        return None


def _precheck(args: dict, ctx: ToolContext) -> "str | None":
    try:
        shapes.plan(args.get("shapes"), NOMINAL_CANVAS)
    except shapes.Refused as exc:
        return f"{exc} Nothing was drawn."
    return computer_tools._window_precheck(args, ctx)


def _tools_needed(args: dict) -> set[str]:
    """The Paint buttons a drawing will press, from its plan on a nominal canvas."""
    steps = _nominal(args) or []
    names = {PAINT_TOOLS[step.tool] for step in steps}
    return names | ({PAINT_TOOLS["fill"]} if any(step.fill_at for step in steps) else set())


def _has_tools(snapshot: tree.Snapshot, names: set[str]) -> bool:
    return all(_named(snapshot, name, "Button") is not None for name in names)


def _choose(active, snapshot: tree.Snapshot, name: str, role: str) -> None:
    """Press a tool or colour, unless it is already the one selected — a
    toggle pressed twice is switched back off."""
    element = _named(snapshot, name, role)
    if element is None:
        raise shapes.Refused(f"Paint has no {name!r} {role.lower()} in this window.")
    if element.state == "checked":
        return
    active.act("click", f"choose {name} in Paint", lambda: actions.invoke(element),
               route=actions.ROUTE_PATTERN)


def _primary_colour(active, snapshot: tree.Snapshot) -> None:
    """Make the palette set the drawing colour. Its button is named after the
    colour it holds ("Colour 1: Black"), so it is found by the prefix."""
    element = next((e for e in snapshot.elements if e.role == "RadioButton"
                    and (e.name or "").lower().startswith("colour 1")), None)
    if element is None or "selected" in (element.state or "") or "checked" in (element.state or ""):
        return
    active.act("click", "choose Colour 1 in Paint", lambda: actions.select(element),
               route=actions.ROUTE_PATTERN)


def _stroke(active, target: targets.Target, stroke: shapes.Stroke) -> str:
    origin = _frame_origin(target.hwnd)
    (x1, y1), (x2, y2) = stroke.start, stroke.end
    held = {"modifier": ["shift"]} if stroke.shift else {}

    def gesture() -> str:
        cua_driver.call("drag", pid=target.pid, window_id=target.hwnd,
                        from_x=x1 - origin[0], from_y=y1 - origin[1],
                        to_x=x2 - origin[0], to_y=y2 - origin[1],
                        duration_ms=STROKE_MS, steps=STROKE_STEPS,
                        delivery_mode="foreground", **held)
        return f"drew from ({x1}, {y1}) to ({x2}, {y2})"

    return active.act("drag", f"draw from ({x1}, {y1}) to ({x2}, {y2})", gesture,
                      at=(x1, y1), route=actions.ROUTE_FOREGROUND)


def _marks(step: shapes.Step) -> list[tuple[int, int]]:
    """Points on the canvas where this step must have left something: its
    outline, and its fill. Checking the fill point alone passed a star whose
    fill had flooded the whole canvas."""
    if step.tool == "oval":
        (x1, y1), (x2, y2) = step.strokes[0].start, step.strokes[0].end
        marks = [((x1 + x2) // 2, min(y1, y2))]         # the top of the outline
    else:
        marks = []
        for s in step.strokes:
            middle = ((s.start[0] + s.end[0]) // 2, (s.start[1] + s.end[1]) // 2)
            # A sealed outline draws each edge twice, a pixel apart: one place.
            if all(abs(middle[0] - x) + abs(middle[1] - y) > 2 for x, y in marks):
                marks.append(middle)
    return marks + ([step.fill_at] if step.fill_at else [])


# How far past its outline a fill may change pixels: the outline's own
# antialiasing. Anything further out is the fill leaking through a gap.
SPILL_MARGIN = 3


def _outline_box(step: shapes.Step) -> tuple[int, int, int, int]:
    xs = [p[0] for s in step.strokes for p in (s.start, s.end)]
    ys = [p[1] for s in step.strokes for p in (s.start, s.end)]
    return min(xs), min(ys), max(xs), max(ys)


def _spilled(pre, post, box, canvas, origin, scale) -> bool:
    """Whether a fill changed anything outside its outline's box. Compared
    inside the canvas only: Paint's status bar follows the pointer."""
    def image(rect):
        return tuple(int(round((v - origin[i % 2]) * scale)) for i, v in enumerate(rect))

    area = image(canvas)
    changed = ImageChops.difference(pre.convert("RGB").crop(area), post.convert("RGB").crop(area)).getbbox()
    if changed is None:
        return False
    left, top, right, bottom = image(box)
    m = SPILL_MARGIN * scale
    return (changed[0] + area[0] < left - m or changed[1] + area[1] < top - m
            or changed[2] + area[0] > right + m or changed[3] + area[1] > bottom + m)


def _undo(active) -> bool:
    button = _named(active.read_tree(), "Undo", "Button")
    if button is None:
        return False
    active.act("click", "undo the fill in Paint", lambda: actions.invoke(button),
               route=actions.ROUTE_PATTERN)
    return True


def _changed_near(before, after, point: tuple[int, int], origin: tuple[int, int], scale: float) -> bool:
    x, y = (point[0] - origin[0]) * scale, (point[1] - origin[1]) * scale
    r = CHECK_RADIUS
    box = (max(0, int(x - r)), max(0, int(y - r)), int(x + r) + 1, int(y + r) + 1)
    return ImageChops.difference(before.crop(box), after.crop(box)).getbbox() is not None


def _draw(args: dict, ctx: ToolContext) -> dict:
    def run() -> dict:
        active = computer_tools._session(ctx, args)
        target = active.target
        if (target.process or "").lower() != PAINT_PROCESS:
            return computer_tools._fail(
                f"draw works in Paint for now, and {target.label()} is not Paint. Start "
                "Paint with launch_app and control its window instead.")
        if target.minimized:
            win32gui.ShowWindow(target.hwnd, win32con.SW_RESTORE)
            time.sleep(SETTLE_S * 2)
            target = active.target = targets.resolve(target.handle)

        # Paint folds its Tools and Shapes groups into dropdowns when its window
        # is narrow (measured at 900 px wide), and then there is no Oval or
        # Pencil button to press. The window is maximised for the drawing and
        # put back exactly as it was afterwards.
        snapshot = active.read_tree()
        placement = None
        if not _has_tools(snapshot, _tools_needed(args)):
            placement = win32gui.GetWindowPlacement(target.hwnd)
            win32gui.ShowWindow(target.hwnd, win32con.SW_MAXIMIZE)
            time.sleep(SETTLE_S * 3)
            target = active.target = targets.resolve(target.handle)
            snapshot = active.read_tree()
        try:
            canvas = _canvas(snapshot)
            if canvas is None:
                return computer_tools._fail("Paint's canvas is not in this window's accessibility tree.")
            left, top, right, bottom = canvas.bounds
            steps = shapes.plan(args.get("shapes"), (left, top, right - left, bottom - top))
            palette = [name for name in _palette(snapshot) if name.lower() != "empty"]
            for step in steps:
                named = _in_palette(step.color, palette)
                if named is None:
                    return computer_tools._fail(
                        f"Paint has no colour called {step.color!r}. Its colours are: "
                        f"{', '.join(palette)}. Nothing was drawn.")
                step.color = named

            before = vision.capture(target)
            rect = win32gui.ClientToScreen(target.hwnd, (0, 0))          # a capture is of the window's inside
            scale = before.width / max(1, win32gui.GetClientRect(target.hwnd)[2])

            total = sum(len(s.strokes) + (1 if s.fill_at else 0) for s in steps)
            drawn = 0
            spills: list[str] = []
            # Tool and colour choices go through UIA, so the hold covers them too:
            # the user's clicks are held back from the first choice to the last stroke.
            # The strokes all land on the canvas, so the Primnox panel keeps off
            # it, and the foreground comes back to it when the drawing is done.
            with presence.borrowing(target.hwnd, [canvas.bounds]), \
                    input_watch.holding_input(computer_tools._hold_seconds(total) + 2 * len(steps)) as held:
                for step in steps:
                    snapshot = active.read_tree()
                    _primary_colour(active, snapshot)
                    _choose(active, snapshot, PAINT_TOOLS[step.tool], "Button")
                    _choose(active, active.read_tree(), step.color, "ListItem")
                    strokes = list(step.strokes)
                    if step.fill_at:
                        strokes.append(None)                  # the fill, after its outline
                    for stroke in strokes:
                        if held is not None and held.released:
                            return computer_tools._fail(
                                computer_tools._taken_back_note(drawn, total), failures.USER_INTERVENED)
                        if stroke is None:
                            _choose(active, active.read_tree(), PAINT_TOOLS["fill"], "Button")
                            pre = vision.capture(target)
                            _stroke(active, target, shapes.Stroke(step.fill_at, step.fill_at))
                            drawn += 1
                            time.sleep(SETTLE_S)
                            if _spilled(pre, vision.capture(target), _outline_box(step), canvas.bounds,
                                        (rect[0], rect[1]), scale):
                                undone = _undo(active)
                                spills.append(f"The fill of {step.words} leaked out through a gap in its "
                                              "outline" + (" and was undone" if undone else
                                                           ", and Paint's Undo could not be found")
                                              + ".")
                            continue
                        _stroke(active, target, stroke)
                        drawn += 1

            time.sleep(SETTLE_S)
            after = vision.capture(target)
            report, confirmed, total = [], 0, 0
            for step in steps:
                marks = _marks(step)
                seen = sum(_changed_near(before, after, m, (rect[0], rect[1]), scale) for m in marks)
                confirmed, total = confirmed + seen, total + len(marks)
                report.append(f"{step.words}: {seen} of {len(marks)} checked on the canvas")

            picture = None
            if not ephemeral.is_incognito(ctx.conversation_id):
                picture = assets.ingest_bytes(vision.to_png(after), "Paint drawing.png", source="screenshot",
                                              conversation_id=ctx.conversation_id, turn_id=ctx.turn_id)["id"]
            summary = (f"drew {', '.join(s.words for s in steps)} in Paint — "
                       f"{confirmed} of {total} marks confirmed on the canvas")
            if spills:
                return {**computer_tools._fail(
                    f"{summary}, but {' '.join(spills)} Tell the user plainly; do not call the "
                    "drawing finished.", failures.POSTCONDITION_FAILED), "result_ref": picture}
            return computer_tools._ok(
                summary, "\n".join(report) + ("\n\nA picture of the canvas is attached for the user." if picture else ""),
                result_ref=picture)
        finally:
            if placement is not None:
                win32gui.SetWindowPlacement(target.hwnd, placement)

    return computer_tools._guard(run, verb="drag", ctx=ctx, args=args)


def _available() -> bool:
    return cua_driver.available()


# Measured through the app on 2026-09-25: with draw listed as one of 27 tools,
# huihui qwen3.5 9B read Paint's toolbar sixteen times over and never called
# it. A small model acts on the result in front of it far more than on a
# catalogue line, so the controlled window's own reads carry the pointer.
PAINT_HINT = ("\nThis is Paint. To draw, call draw with the shapes you want, e.g. "
              '{"shapes": [{"shape": "circle", "center": [0.5, 0.5], "radius": 0.2, '
              '"color": "blue", "fill": true}]} — no need to read its toolbar or work '
              "out coordinates.")


def hint_for(target: targets.Target) -> str:
    """The line a controlled window's reads end with, when there is one."""
    if (target.process or "").lower() == PAINT_PROCESS and _available():
        return PAINT_HINT
    return ""


register(ToolSpec(
    name="draw",
    description=("Draw shapes on the canvas of a controlled Paint window. Say what to draw "
                 "in canvas terms; Primnox finds the canvas, picks Paint's tools and "
                 "colours, and does all the geometry. Never work out pixel coordinates."),
    parameters={
        **computer_tools._window_argument(),
        "shapes": {"type": "array", "required": True,
                   "description": (
                       "Each shape, e.g. {\"shape\": \"circle\", \"center\": [0.5, 0.5], "
                       "\"radius\": 0.2, \"color\": \"yellow\", \"fill\": true}. Positions "
                       "and sizes are fractions of the canvas: [0.5, 0.5] is the middle, "
                       "radius 0.2 is a fifth of its height. Shapes: circle (center, "
                       "radius), ellipse (center, size [w, h]), rectangle (from, to), line "
                       "(from, to), rays (center, from, to, count — lines spaced evenly "
                       "around a centre), polygon (center, radius, sides), star (center, "
                       "radius, points). color is a Paint colour name like yellow, orange, "
                       "red, blue, green, black.")},
    },
    danger=HIGH,
    always_ask=True,
    available=_available,
    prompt=_describe,
    precheck=_precheck,
    handler=_draw,
))
