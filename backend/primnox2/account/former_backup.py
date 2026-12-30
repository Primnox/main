"""What is left of the backup to GitHub, taken out on 2026-12-30 by the owner's decision.

Until 2.0.0-alpha.7.2 Primnox could keep an encrypted copy of its database in a private repository on the person's own GitHub.
Whoever had that on is told once, before the app opens (AccountGate.tsx), that it has ended and where their last copy is. It stays in their
repository until they delete it, and opens with their 12 words (backend/scripts/decrypt_backup.py).

Nothing here reaches GitHub, but for the two pages the person opens in their own browser.
"""
from __future__ import annotations

import json
import logging
import webbrowser
from pathlib import Path

from .. import paths
from ..storage import vault
from . import state, tokens

log = logging.getLogger("primnox2.account")

# Only the person can take Primnox's access away: the app has no secret to do it with, and never had.
REVOKE_URL = "https://github.com/settings/apps/authorizations"


def view(data: dict) -> "dict | None":
    """{"repo_full_name", "repo_url", "last_pushed_at"}, or None for everybody who never had one or has read this."""
    was = data.get("former_backup")
    if not was or data.get("account") is None:
        return None
    # Each computer had a branch of its own.
    return {**was, "repo_url": f"https://github.com/{was['repo_full_name']}/tree/backup/{data['device_id']}"}


def dismiss(home: Path | None = None) -> None:
    state.update(lambda d: d.update(former_backup=None), home)


def open_page(target: str, home: Path | None = None) -> bool:
    """One of two pages on GitHub, in the person's own browser, where they are signed in. False when there is no such page."""
    was = view(state.load(home))
    url = {"repo": was and was["repo_url"], "revoke": REVOKE_URL}.get(target)
    if url:
        webbrowser.open(url)
    return bool(url)


def clear_out(home: Path | None = None) -> None:
    """At each start. The key to their repository goes from this computer the first time, and so does a copy of the whole
    database, unencrypted, that a backup interrupted by a crash left behind: nothing else would ever remove that."""
    root = home or paths.root()
    for left in root.glob(".primnox-backup-*.db*"):
        try:
            vault.secure_delete(left)
            log.warning("removed an unencrypted copy left by an interrupted backup")
        except OSError:
            log.warning("an unencrypted copy left by an interrupted backup could not be removed: %s", left.name)
    try:
        raw = json.loads((root / state.FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(raw, dict) and ("github" in raw or "backup" in raw):
        tokens.clear(tokens.GITHUB)
        state.update(lambda d: None, home)              # written back without them (state._repair)
