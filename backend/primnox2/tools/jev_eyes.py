"""Computer use by sight: click something that only a picture shows.

`click_element` needs the window to say what is in it. Games, media players and
custom-drawn apps don't, and a chat model here is sent text only, so for those
windows `click_at` was a guess at coordinates nobody had seen. Jev
(models/jev.py) is shown a picture of the one controlled window and answers with
a place, or with how sure it is that something is so.

A picture can hold anything that is on screen and the Privacy Mirror cannot read
it, so the person is asked before the first one leaves, once for each window
they have let Primnox control. The auto-approve setting does not answer for them.
"""
from __future__ import annotations

import win32con
import win32gui

from ..computer import actions, vision, workflows
from ..ids import new_id
from ..models import jev
from .computer import _client_to_screen, _guard, _ok, _session, _truthy, _window_argument
from .permissions import DENY, broker
from .registry import LOW, ToolContext, ToolSpec, register

# Below this it isn't clicked: a wrong click in someone's real app costs more
# than a question.
SURE = 0.6
_NO_EYES = ("Looking needs an OpenRouter key, and a cloud model in use. Work from read_window instead, "
            "or tell the user.")


def _ready() -> bool:
    return jev.connection() is not None


def _may_look(active, ctx: ToolContext) -> bool:
    if getattr(active, "pictures_allowed", False):
        return True
    choice = broker.request(
        request_id=new_id("perm"), action="look_at_window",
        detail=(f"Send pictures of “{active.target.title or active.grant.label}” to Jev, through OpenRouter, so "
                "Primnox can see where to click. A picture shows everything in that window, and Privacy Mirror "
                "can’t hide any of it. This covers the window until you take back control."),
        turn_id=ctx.turn_id, conversation_id=ctx.conversation_id,
        should_cancel=ctx.should_cancel, always_ask=True)
    if choice == DENY:
        return False
    active.pictures_allowed = True
    return True


def _refused() -> dict:
    text = ("The user did not allow pictures of this window to be sent. Do not ask again. Work from read_window, "
            "or tell them what is left to do.")
    return {"status": "error", "summary": "pictures not allowed", "output": text}


def _problem(text: str) -> dict:
    return {"status": "error", "summary": text.split(". ")[0][:160], "output": text}


def _click_seen(args: dict, ctx: ToolContext) -> dict:
    what = str(args.get("what") or "").strip()

    def run() -> dict:
        active = _session(ctx, args)
        at = jev.connection()
        if at is None:
            return _problem(_NO_EYES)
        if not _may_look(active, ctx):
            return _refused()
        image = active.capture(whole=True)
        found = jev.find(at, vision.to_png(image), ctx.rehydrate(what) if ctx.rehydrate else what)
        if found is None:
            return _problem("Jev could not look at the window just now. Nothing was clicked. Try once more, or "
                            "use read_window and click_element.")
        sure, box = found
        if sure < SURE:
            return _problem(f"{what!r} does not seem to be in this window ({round(sure * 100)}% sure it is). Nothing "
                            "was clicked. Describe it another way, scroll, or read the window.")
        hwnd = active.target.hwnd
        x, y = point_in_client(hwnd, box)
        _, _, width, height = win32gui.GetClientRect(hwnd)
        if not (0 <= x < width and 0 <= y < height):
            return _problem(f"{what!r} is in the window's own frame (its title bar or edge), which a click sent this "
                            "way does not reach. Nothing was clicked. Use press_keys, or ask the user.")
        button = (args.get("button") or "left").lower()
        double = _truthy(args.get("double"))
        result = active.act(
            "click", f"click {what[:60]}",
            lambda: actions.click_point(*deepest(hwnd, x, y), button=button, double=double),
            step=workflows.step_for("click", None, {"x": x, "y": y, "button": button, "double": double}),
            at=_client_to_screen(active.target, x, y), route=actions.ROUTE_MESSAGE)
        return _ok(result, f"{result}: where {what!r} is seen ({round(sure * 100)}% sure). A click is not proof. "
                           "Check what it did with look_at_window or read_window.")
    # A click may have landed before a failure, so `click` decides what is retried.
    return _guard(run, verb="click", ctx=ctx, args=args)


def point_in_client(hwnd: int, box: dict) -> "tuple[int, int]":
    """The middle of a box on a whole-window picture, in the coordinates clicks use.

    The picture has the title bar and frame in it; a click is measured from the
    inside of them. Skipping this puts every click a title bar too low.
    """
    left, top, right, bottom = win32gui.GetWindowRect(hwnd)
    inside_x, inside_y = win32gui.ClientToScreen(hwnd, (0, 0))
    x = left + (box["left"] + box["right"]) / 2 * (right - left) - inside_x
    y = top + (box["top"] + box["bottom"]) / 2 * (bottom - top) - inside_y
    return round(x), round(y)


def deepest(hwnd: int, x: int, y: int) -> "tuple[int, int, int]":
    """The innermost window under a point, and the point measured from it.

    A click is a message posted to one window, and Windows doesn't pass it down:
    posted to the outer one, a button that is a window of its own never hears it.
    """
    skip = win32con.CWP_SKIPINVISIBLE | win32con.CWP_SKIPDISABLED | win32con.CWP_SKIPTRANSPARENT
    for _ in range(12):
        try:
            child = win32gui.ChildWindowFromPointEx(hwnd, (x, y), skip)
        except win32gui.error:
            break
        if not child or child == hwnd:
            break
        x, y = win32gui.ScreenToClient(child, win32gui.ClientToScreen(hwnd, (x, y)))
        hwnd = child
    return hwnd, x, y


def _look_at_window(args: dict, ctx: ToolContext) -> dict:
    statement = str(args.get("statement") or "").strip()

    def run() -> dict:
        active = _session(ctx, args)
        at = jev.connection()
        if at is None:
            return _problem(_NO_EYES)
        if not _may_look(active, ctx):
            return _refused()
        image = active.capture(whole=True)
        so = jev.check(at, vision.to_png(image), ctx.rehydrate(statement) if ctx.rehydrate else statement)
        if so is None:
            return _problem("Jev could not look at the window just now. Try once more, or use read_window.")
        verdict = "yes" if so >= 0.75 else "no" if so <= 0.25 else "not clear"
        return _ok(f"{verdict}: {statement[:80]}", f"{verdict} ({round(so * 100)}% likely true): {statement}")
    return _guard(run, verb="read", ctx=ctx, args=args)


register(ToolSpec(
    name="click_seen",
    description=("Click something in a controlled window by describing how it looks, when read_window does not "
                 "list it (games, players, drawn apps). Prefer click_element when there is a ref."),
    parameters={
        **_window_argument(),
        "what": {"type": "string", "required": True,
                 "description": "One thing, as it looks: 'the red Record button, top right'."},
        "button": {"type": "string", "required": False,
                   "description": "left, right, or middle. Defaults to left."},
        "double": {"type": "boolean", "required": False, "description": "Double-click."},
    },
    danger=LOW,
    available=_ready,
    handler=_click_seen,
))

register(ToolSpec(
    name="look_at_window",
    description=("Check a controlled window by sight: give a statement, get back whether a picture of it shows that. "
                 "For what read_window cannot tell, such as whether a video is playing."),
    parameters={
        **_window_argument(),
        "statement": {"type": "string", "required": True,
                      "description": "One thing that is either so or not: 'a file is open in the editor'."},
    },
    danger=LOW,
    available=_ready,
    handler=_look_at_window,
))
