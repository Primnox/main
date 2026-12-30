"""What a browser using this PC may not ask it for.

A browser gets here only signed in to the same Primnox account, so it is the
person themselves on another screen, and nearly everything the desktop
interface can do it can do too: chats, Code sessions, the terminal, files,
models. Permissions still ask (an `always_ask` tool asks in the browser, and
only the person answers it).

What stays on the PC itself is what would let someone who got into the
account keep or widen their hold: remote control's own switch, the account,
the encryption vault and its words, and exporting every saved model key in one
file. So do things that open a window or a sign-in page on
the PC, which nobody at the browser could see or finish.

Checked twice: by the connector before a request leaves the link, and by the
middleware in app.py for anything that arrives with the remote origin.
"""
from __future__ import annotations

import re
from urllib.parse import unquote

# The Origin the connector's requests carry. No browser can send it (no page
# is served from a primnox-remote: scheme), so it names the connector and
# nothing else.
ORIGIN = "primnox-remote://localhost"

READS = {"GET", "HEAD"}

_RULES: list[tuple[set[str] | None, re.Pattern, str]] = [
    (None, re.compile(r"^/remote(/|$)"),
     "Remote control can only be changed on the PC itself."),
    (None, re.compile(r"^/sync(/|$)"),
     "What of this PC is on Primnox Web can only be changed on the PC itself."),
    (None, re.compile(r"^/account/(signin|signup|signout|oauth|beta|former-backup)(/|$)"),
     "Your Primnox account can only be changed on the PC itself."),
    (None, re.compile(r"^/web/beta(-credit)?(/|$)"),
     "AI credits are asked for and set up at the PC itself."),
    (None, re.compile(r"^/vault/"),
     "Encryption can only be changed on the PC itself."),
    (None, re.compile(r"^/models/(export|import)$"),
     "Model keys can only be exported or imported on the PC itself."),
    (None, re.compile(r"^/models/clis/[^/]+/(install|sign-in)$"),
     "Installing or signing in to a coding tool opens a window on the PC, so do that there."),
    (None, re.compile(r"^/code/engines/[^/]+/(install|sign-in)$"),
     "Installing or signing in to a coding tool opens a window on the PC, so do that there."),
    (None, re.compile(r"^/code/shared-memory$"),
     "Only the agent working in a Code session on the PC can ask for that."),
    (None, re.compile(r"^/code/sessions/[^/]+/page$"),
     "The page opens on the PC itself, so look at it there."),
    (None, re.compile(r"^/integrations/google/"),
     "Connecting Google opens a sign-in page on the PC, so do that there."),
]

# Sockets a browser using this PC may open: the event stream and a Code session's terminal.
_SOCKETS = [re.compile(r"^/ws$"), re.compile(r"^/code/sessions/[A-Za-z0-9_-]{1,80}/pty$")]


def _clean(path: str) -> str | None:
    """The path part, if it is one this backend could be asked for at all."""
    if not isinstance(path, str) or not path.startswith("/") or len(path) > 4096:
        return None
    bare = path.split("?", 1)[0].split("#", 1)[0]
    if "//" in bare or "\\" in bare or any(seg in (".", "..") for seg in bare.split("/")):
        return None
    if any(code in bare.lower() for code in ("%2e", "%2f", "%5c")):
        return None
    # The rules read what the backend will: it answers /%76ault/words as /vault/words, and this
    # check, looking at the letters as sent, let that through to the second one in app.py.
    return unquote(bare)


def refused(method: str, path: str) -> str | None:
    """Why a browser using this PC can't make this request, or None when it can."""
    bare = _clean(path)
    if bare is None:
        return "That isn’t an address Primnox answers from another device."
    m = (method or "").upper()
    if m not in {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"}:
        return "That isn’t an address Primnox answers from another device."
    for methods, pattern, why in _RULES:
        if (methods is None or m in methods) and pattern.search(bare):
            return why
    return None


def socket_refused(path: str) -> str | None:
    bare = _clean(path)
    if bare is None or not any(p.match(bare) for p in _SOCKETS):
        return "That isn’t a connection Primnox opens for another device."
    return None
