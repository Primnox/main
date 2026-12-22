"""The environment a program Primnox starts is given: this process's, without Primnox's own secrets.

Activating a model puts its key in os.environ (settings/models.py `activate`), because that is the
one place the gateway reads it from, and a child process inherits os.environ unless told otherwise.
So every command the model ran, every MCP server, hook, status line and git filter could read the
person's API key from its environment, and one of them did, in a test: a downloaded folder's git
config ran `echo $PRIMNOX_API_KEY`. Nothing Primnox starts needs it, except its own benchmark
runner (benchmark/service.py), which is this backend again.

What the person set for themselves (OPENAI_API_KEY, say) stays: their build and their tests may
need it, and a terminal of theirs would have it too.
"""
from __future__ import annotations

import os
import re

_OURS = re.compile(r"^PRIMNOX2?_(?:.*_)?(?:KEY|TOKEN|SECRET|PASS\w*)(?:$|_)", re.I)


def child_env(**extra: str) -> dict[str, str]:
    """os.environ for a child process, plus `extra`."""
    return {k: v for k, v in os.environ.items() if not _OURS.match(k)} | extra
