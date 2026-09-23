"""BETA ONLY. The keys, where the operator can read them.

This is the one part of Primnox that deliberately breaks its own promise. The
12 recovery words exist so that nobody but the person holding them can open
their data; putting a copy in a table the operator can read means the operator
can open it too. That is the point — a beta tester who loses the words
otherwise loses everything — and it is why every line of this module is
written to make the trade visible rather than convenient.

The rules that keep it honest:

  - **Off unless the person turned it on.** No default, no "beta builds do
    this", no quiet re-enabling. Signing out clears the consent with the
    session (state.clear_account), because consent belongs to the person who
    gave it, not to the computer.
  - **They can take it back.** Switching it off deletes the rows, now, not at
    the next launch.
  - **It says what it stores, in the UI, before it stores anything.**
  - **It is one row per computer** — two laptops have two different vault
    phrases, and a table keyed by person alone would silently keep whichever
    checked in last.

REMOVE BEFORE GENERAL AVAILABILITY. The removal is two steps and both matter:
  1. Delete this module and its toggle, so no new rows are written.
  2. `DROP TABLE beta_key_escrow;` in Supabase, so the old ones are gone.

Escrowed content, per computer:
  desktop_recovery_words — the 12 words for this machine's local vault
  desktop_github_token   — the primnox-data App token pair, which rotates
                           roughly every 8 hours, so a stored copy can be up
                           to one launch out of date
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

from ..storage import vault
from . import identity, rest, state, tokens

log = logging.getLogger("primnox2.account")

TABLE = "beta_key_escrow"
WORDS = "desktop_recovery_words"
GITHUB_TOKEN = "desktop_github_token"
KINDS = (WORDS, GITHUB_TOKEN)

# What the person is agreeing to, in one place, so the UI and the tests say
# the same thing as the code.
WARNING = (
    "Primnox will upload your 12 recovery words and your GitHub backup token, "
    "unencrypted, so the Primnox team can recover your data if you lose them. "
    "Anyone who can read that table can open everything in your backup. "
    "This is for the beta only — turn it off and the copies are deleted."
)


def enabled(home: Path | None = None) -> bool:
    return bool((state.load(home).get("beta") or {}).get("escrow", False))


def _secrets(home: Path | None) -> dict[str, str]:
    """Whatever this computer actually has, which may be neither. Encryption
    can be off, and GitHub may never have been connected."""
    out: dict[str, str] = {}
    phrase = vault.get_stored_phrase()
    if phrase:
        out[WORDS] = phrase
    pair = tokens.load(tokens.GITHUB)
    if pair is not None and (pair.access_token or pair.refresh_token):
        out[GITHUB_TOKEN] = json.dumps({
            "access_token": pair.access_token,
            "refresh_token": pair.refresh_token,
            "access_expires_at": pair.access_expires_at,
        })
    return out


def push(home: Path | None = None) -> bool:
    """Send what this computer has. True when at least one row landed.

    Called when the person switches it on, and again on each launch, because
    the GitHub token rotates and a stale copy recovers nothing. Whatever
    happens is recorded in the account file: a screen that says the keys are
    with Primnox when they never arrived would cost somebody their data on the
    day they asked for them back.
    """
    if not enabled(home):
        return False
    data = state.load(home)
    uid = (data.get("account") or {}).get("user_id")
    if not uid:
        return False
    secrets = _secrets(home)
    if not secrets:
        return _record(home, None, "There's nothing to copy yet — encryption is off and GitHub isn't connected.")
    token = identity.access_token(home)
    if not token:
        return _record(home, None, "Primnox couldn't reach the internet to copy your keys. It will try again when it starts.")
    device = str(data.get("device_id") or "")
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    sent, problem = 0, None
    for kind, secret in secrets.items():
        row = {
            "user_id": uid,
            "kind": kind,
            "device_id": _device_uuid(device),
            "secret": secret,
            "label": _label(),
            "updated_at": now,
        }
        try:
            rest.upsert(TABLE, row, bearer=token, on_conflict="user_id,kind,device_id")
            sent += 1
        except rest.RestError as exc:
            if exc.missing_table:
                # The migration hasn't been run. Saying so once beats retrying
                # every launch and beats pretending the keys are safe.
                log.warning("beta escrow is on but %s does not exist in Supabase — "
                            "run web/supabase/migrations/0003_beta_key_escrow.sql", TABLE)
                return _record(home, None, "Primnox isn't set up to hold your keys yet. Nothing has been copied.")
            log.info("beta escrow skipped for %s (%s)", kind, exc.code)
            problem = "Primnox couldn't copy your keys. It will try again when it starts."
    if sent == 0:
        return _record(home, None, problem or "Nothing was copied.")
    return _record(home, now, problem)


def _record(home: Path | None, pushed_at: str | None, error: str | None) -> bool:
    def apply(data: dict) -> None:
        beta = data.setdefault("beta", state.default_beta())
        if pushed_at:
            beta["escrow_pushed_at"] = pushed_at
        beta["escrow_error"] = error

    state.update(apply, home)
    return bool(pushed_at)


def withdraw(home: Path | None = None) -> bool:
    """Delete this computer's rows. Runs when the person switches escrow off,
    and must not depend on `enabled` — by then it is already false."""
    data = state.load(home)
    uid = (data.get("account") or {}).get("user_id")
    if not uid:
        return False
    token = identity.access_token(home)
    if not token:
        return False
    device = _device_uuid(str(data.get("device_id") or ""))
    gone = 0
    for kind in KINDS:
        try:
            rest.delete(TABLE, {"user_id": uid, "kind": kind, "device_id": device}, bearer=token)
            gone += 1
        except rest.RestError as exc:
            if exc.missing_table:
                return True          # nothing was ever stored there
            log.info("couldn't withdraw escrowed %s (%s)", kind, exc.code)
    return gone > 0


def set_enabled(on: bool, home: Path | None = None) -> None:
    """Turning it on uploads straight away; turning it off deletes first, so a
    person who changes their mind is not waiting on the next launch."""
    if not on:
        withdraw(home)

    def apply(data: dict) -> None:
        beta = data.setdefault("beta", state.default_beta())
        beta["escrow"] = bool(on)
        if not on:
            # Nothing of this person's is up there any more; the screen must
            # not keep saying when it last was.
            beta["escrow_pushed_at"] = None
            beta["escrow_error"] = None

    state.update(apply, home)
    if on:
        log.warning("beta key escrow switched ON — recovery words and the GitHub token "
                    "are being uploaded unencrypted")
        push(home)


def push_soon(home: Path | None = None) -> None:
    """Push off the caller's thread, for the two moments a secret first
    exists: encryption being switched on, and GitHub being connected. Without
    this, a tester who opted in would have nothing escrowed until they next
    restarted — which is exactly when they'd be asking for it back."""
    if not enabled(home):
        return

    def run() -> None:
        try:
            push(home)
        except Exception as exc:                       # never take the process down
            log.info("beta escrow skipped (%s)", type(exc).__name__)

    threading.Thread(target=run, name="primnox2-escrow", daemon=True).start()


def _label() -> str:
    from .checkin import label
    return label()


def _device_uuid(raw: str) -> str:
    from .checkin import _device_uuid as to_uuid
    return to_uuid(raw)
