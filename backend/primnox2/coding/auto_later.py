"""Auto mode goes on working where a command needs the person's yes.

It stopped the whole session: the question stood on the screen, and whoever had left Auto to work came back an hour later to
a task that had waited since its third minute. The owner, 2026-12-30: "like actual auto mode". So a command that
command_risk.py stops is left out the first time, nobody is asked, and the model is told why and to go on with the rest. Sent
again as it was, it is put to the person as ever: by then the rest is done, and the question is a real one.

Nothing runs here that didn't before. What is left out has not run, and what runs in the end has the person's yes. The model is
told not to get the same done by another way, since a script of its own says less on its command line than the command did.

A project's own "ask" rule still asks at once: the person wrote it to be asked (tools/runtime.py). So do Antigravity and Claude
Code, whose own programs wait for a yes or a no and take no reason with it.
"""
from __future__ import annotations

import re
import threading

CODE = "left_for_later"
# In one request. With this many left out the task is made of such commands, and going round them helps nobody.
MAX_LEFT = 6
# Requests whose left out commands are remembered. One forgotten is left out once more, and no worse.
MAX_TURNS = 200

# What to do instead, where there is something that isn't a way round.
_INSTEAD = (
    ("it is too long to check", "Send it as several short commands instead."),
    ("it hides what it runs", "Write out plainly what it runs."),
    ("it may show a password or key", "To know which keys there are, read `.env.example`, or look in the code for the names."),
    ("it changes this computer", "If the project can have it to itself (a dev dependency, a virtual environment), install it there."),
    ("outside the project folder", "If a place inside the project folder does as well, use that."),
    ("it downloads something from the internet", "If the project has a dependency that does it, use that."),
)

_left: "dict[str, set[str]]" = {}
_lock = threading.Lock()


def _same(command: str) -> str:
    return re.sub(r"\s+", " ", command).strip()


def summary(why: str) -> str:
    """For the step on the screen."""
    return f"left for later: {why}"


def leave(ctx, command: str, why: str) -> "str | None":
    """What the model is told in place of a result, or None when the person is to be asked now."""
    if not (ctx.conversation_id and ctx.turn_id) or "no project folder" in why:
        return None
    with _lock:
        left = _left.setdefault(ctx.turn_id, set())
        if _same(command) in left or len(left) >= MAX_LEFT:
            return None
        left.add(_same(command))
        while len(_left) > MAX_TURNS:
            _left.pop(next(iter(_left)))
    instead = next((words for part, words in _INSTEAD if part in why), "")
    return (f"This did not run, and the user has not been asked yet: Auto mode leaves it for later because {why}. "
            f"{instead + ' ' if instead else ''}"
            "Otherwise go on with everything that can be done without it. Do not get the same done by another way, such as a script "
            "or another program: the user is to see this one first. When the rest is finished and the task still needs it, send exactly "
            "this command again, and the user is asked. If it turns out not to be needed, leave it, and say in your reply what you left out.")
