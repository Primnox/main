"""Plans Primnox may not send requests through.

By itself, because the terminal client asks it too (cli.py), and must not bring half the engine along for it: that was 34 MB more in
the build.
"""
from __future__ import annotations

import os
import urllib.parse

BRIDGE_PORT = int(os.environ.get("CLAUDE_BRIDGE_PORT", "4119"))

_CLAUDE_PLAN = ("Primnox no longer sends messages through a Claude plan, because Anthropic doesn't let other apps do that. "
                "Pick another model, or add Claude with an API key in Settings › Models.")
_ANTIGRAVITY = ("Primnox no longer sends messages through Antigravity, because Google doesn't let other apps use it as "
                "their model. It can still do the work in a Code session. Here, pick another model, or add Gemini with an API key in "
                "Settings › Models.")
# The first part of each one's old address on the bridge. "v1" is Claude's, from before there were three.
_REFUSED = {"v1": _CLAUDE_PLAN, "claude": _CLAUDE_PLAN, "agy": _ANTIGRAVITY}


def plan_refused(base_url: str | None) -> str | None:
    """Why a saved address can't be used, or None when it can. By address, not
    by name: a profile can be renamed, and an imported one brings its address."""
    try:
        at = urllib.parse.urlsplit(str(base_url or ""))
        ours = at.port == BRIDGE_PORT and at.hostname in ("127.0.0.1", "localhost", "::1")
    except ValueError:
        return None
    return _REFUSED.get(at.path.strip("/").split("/")[0].lower()) if ours else None
