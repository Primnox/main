"""Primnox as a whole screen in the terminal: `primnox`, and `primnox code` in a project.

The line-by-line client (cli.py) stays for pipes, scripts and terminals that can't draw this, and has what both share: the
connection, the event stream, sessions. Nothing here thinks either; the engine does.
"""
from __future__ import annotations


def run(cli, *, code: "dict | None" = None, first: str = "") -> int:
    from .app import PrimnoxTerminal
    app = PrimnoxTerminal(cli, code=code, first=first)
    app.run()
    return app.return_code or 0


def check(cli, words: str) -> int:
    """Does it draw, and does an answer get onto it? For scripts/packaged_check.py, where there is no screen: what the toolkit loads
    only when it needs it can be missing from a build, and only this says so."""
    import asyncio
    import time

    from .app import PrimnoxTerminal

    async def go() -> str:
        app = PrimnoxTerminal(cli, first=words)
        async with app.run_test(size=(120, 40)) as pilot:
            until = time.monotonic() + 60
            while time.monotonic() < until and not (app.turns and app.now is None and list(app.turns.values())[-1].status != "queued"):
                await pilot.pause(0.1)
            for key in ("f1", "escape", "ctrl+k", "escape", "slash", "escape"):
                await pilot.press(key)
            await pilot.pause(0.2)
            return "\n".join("".join(seg.text for seg in strip) for strip in app.screen._compositor.render_strips())
    print(asyncio.run(go()))
    return 0
