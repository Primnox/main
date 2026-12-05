"""BETA ONLY. The keys, where the operator can read them.

This is the one part of Primnox that deliberately breaks its own promise. The
12 recovery words exist so that nobody but the person holding them can open
their data; putting a copy in a table the operator can read means the operator
can open it too. That is the point — a beta tester who loses the words
otherwise loses everything — and it is why every line of this module is
written to make the trade visible rather than convenient.

The rules that keep it honest:

  - **Off unless the person turned it on.** No default, no "beta builds do
    this", no quiet re-enabling. Consent belongs to the person who gave it,
    not to the computer: signing out, or somebody else signing in, ends it.
  - **They can take it back, and "gone" means gone.** Switching it off deletes
    the rows. If that can't reach Supabase, the screen says the copies are
    still there and the deletion is retried at every launch until it lands.
  - **Signing out deletes first.** After sign-out there is no token left that
    could delete them. If it's offline, the copies are remembered against the
    person and deleted the next time they sign in here.
  - **It says what it stores, in the UI, before it stores anything.**
  - **One row per person, per kind, per computer** — two laptops have two
    different vault phrases.
  - **One thing at a time.** Pushes and deletions share one lock, and a push
    re-reads the consent before every row, so an upload already on the wire
    can't land after the person said no.

REMOVE BEFORE GENERAL AVAILABILITY. The removal is two steps and both matter:
  1. Delete this module and its toggle, so no new rows are written.
  2. `DROP TABLE beta_key_escrow;` in Supabase, so the old ones are gone.

Escrowed content, per computer:
  desktop_recovery_words — the 12 words for this machine's local vault
  desktop_github_token   — the primnox-data App token pair. GitHub retires the
                           refresh token on every rotation, so the copy is
                           re-sent each time the backup rotates it.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path

from .. import paths
from ..storage import vault
from . import github, identity, rest, state, tokens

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
    "This is for the beta only — turn it off and the copies are deleted as soon as Primnox is online."
)

# Pushes and withdrawals, one at a time (see the module docstring).
_lock = threading.RLock()


def enabled(home: Path | None = None) -> bool:
    return bool((state.load(home).get("beta") or {}).get("escrow", False))


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _secrets(data: dict) -> dict[str, str]:
    """Whatever this computer actually has, which may be neither. The GitHub
    token only while GitHub is connected — a stale pair still sitting in the
    keyring after a disconnect is not the person's connection any more."""
    out: dict[str, str] = {}
    phrase = vault.get_stored_phrase()
    if phrase:
        out[WORDS] = phrase
    pair = tokens.load(tokens.GITHUB) if data.get("github") else None
    if pair is not None and (pair.access_token or pair.refresh_token):
        out[GITHUB_TOKEN] = json.dumps({
            "access_token": pair.access_token,
            "refresh_token": pair.refresh_token,
            "access_expires_at": pair.access_expires_at,
            "refresh_expires_at": pair.refresh_expires_at,
        })
    return out


def _nothing_to_copy(data: dict, home: Path | None) -> str:
    """Say which of the two is missing, from what is actually true — not
    "encryption is off" to someone whose encryption is on."""
    vault_on = vault.is_enabled((home or paths.root()) / "primnox.db")
    if vault_on:
        words = "your 12 words can't be read from this computer's keychain right now"
    else:
        words = "encryption is off, so there are no 12 words yet"
    github_part = "GitHub is connected" if data.get("github") else "GitHub isn't connected"
    return f"There's nothing to copy yet: {words}, and {github_part}."


def _no_session_message() -> str:
    problem = identity.last_session_problem
    if problem in ("session_ended", "auth_error", "invalid_credentials"):
        return ("Your Primnox sign-in has ended, so Primnox can't copy your keys. "
                "Sign out and sign in again to resume.")
    return "Primnox couldn't reach the internet to copy your keys. It will try again when it starts."


def push(home: Path | None = None) -> bool:
    """Send what this computer has, and delete what it no longer has (a GitHub
    connection that was disconnected). True when the copy is current.

    Whatever happens is recorded: a screen that says the keys are with
    Primnox when they never arrived would cost somebody their data on the day
    they asked for them back.
    """
    with _lock:
        if not enabled(home):
            return False
        data = state.load(home)
        uid = (data.get("account") or {}).get("user_id")
        if not uid:
            return False
        secrets = _secrets(data)
        token = identity.access_token(home)
        if not token:
            return _record(home, None, _no_session_message())
        device = _device_uuid(str(data.get("device_id") or ""))

        # Reconcile first: a kind this computer no longer holds must not keep
        # a copy upstream (Disconnect leaves the token valid on GitHub).
        for kind in KINDS:
            if kind not in secrets:
                try:
                    rest.delete(TABLE, {"user_id": uid, "kind": kind, "device_id": device}, bearer=token)
                except rest.RestError as exc:
                    if exc.missing_table:
                        return _missing_table(home)
                    log.info("couldn't delete the stale escrowed %s (%s)", kind, exc.code)
        if not secrets:
            return _record(home, None, _nothing_to_copy(data, home))

        now = _now()
        sent, problem = 0, None
        for kind, secret in secrets.items():
            if not enabled(home):
                return False                  # switched off between rows
            row = {"user_id": uid, "kind": kind, "device_id": device, "secret": secret,
                   "label": _label(), "updated_at": now}
            try:
                rest.upsert(TABLE, row, bearer=token, on_conflict="user_id,kind,device_id")
                sent += 1
            except rest.RestError as exc:
                if exc.missing_table:
                    return _missing_table(home)
                log.info("beta escrow skipped for %s (%s)", kind, exc.code)
                problem = "Primnox couldn't copy all of your keys. It will try again when it starts."
        if sent == 0:
            return _record(home, None, problem or "Nothing was copied.")
        return _record(home, now, problem)


def _missing_table(home: Path | None) -> bool:
    # The migration hasn't been run. Saying so once beats retrying every
    # launch and beats pretending the keys are safe.
    log.warning("beta escrow is on but %s does not exist in Supabase — "
                "run web/supabase/migrations/0003_beta_key_escrow.sql", TABLE)
    return _record(home, None, "Primnox isn't set up to hold your keys yet. Nothing has been copied.")


def _record(home: Path | None, pushed_at: str | None, error: str | None) -> bool:
    def apply(data: dict) -> None:
        beta = data.setdefault("beta", state.default_beta())
        if not beta.get("escrow"):
            return                            # switched off meanwhile: nothing to report
        if pushed_at:
            beta["escrow_pushed_at"] = pushed_at
        beta["escrow_error"] = error

    state.update(apply, home)
    return bool(pushed_at)


def withdraw_for(uid: str, device_id: str, token: str) -> bool:
    """Delete one person's rows for one computer with a token already in hand.
    Sign-out uses it: by the time it runs, the session is only in its hands."""
    with _lock:
        device = _device_uuid(device_id)
        for kind in KINDS:
            try:
                rest.delete(TABLE, {"user_id": uid, "kind": kind, "device_id": device}, bearer=token)
            except rest.RestError as exc:
                if exc.missing_table:
                    return True               # nothing was ever stored there
                log.info("couldn't delete escrowed %s (%s)", kind, exc.code)
                return False
        return True


def withdraw(home: Path | None = None) -> bool:
    """Delete the signed-in person's rows for this computer. Runs when they
    switch escrow off, and must not depend on `enabled` — it is already false."""
    data = state.load(home)
    uid = (data.get("account") or {}).get("user_id")
    if not uid:
        return False
    token = identity.access_token(home)
    if not token:
        return False
    return withdraw_for(uid, str(data.get("device_id") or ""), token)


class WordsNeeded(Exception):
    """Escrow was asked for, encryption is on, and this computer no longer
    keeps the 12 words (only the key they make). The person types them back."""


def set_enabled(on: bool, home: Path | None = None, words: str | None = None) -> None:
    """Turning it on uploads straight away. Turning it off records the "no"
    first — so no push can start after it — then deletes; if the deletion
    can't reach Supabase, the pending flag says so until a launch finishes it.

    The words live in the keychain only while escrow is on (vault.setup_vault
    keeps just the key otherwise). So switching on with encryption on may
    need them typed back: WordsNeeded without them, ValueError for words that
    aren't this vault's. Both before any consent is recorded. Switching off
    drops them from the keychain again."""
    if on and vault.current_key() is not None and vault.get_stored_phrase() is None:
        if words is None:
            raise WordsNeeded()
        vault.remember_phrase(words)
    with _lock:
        def apply(data: dict) -> None:
            beta = data.setdefault("beta", state.default_beta())
            beta["escrow"] = bool(on)
            if on:
                beta["escrow_withdraw_pending"] = False
            else:
                beta.update(escrow_pushed_at=None, escrow_error=None, escrow_withdraw_pending=True)

        state.update(apply, home)
        if on:
            log.warning("beta key escrow switched ON — recovery words and the GitHub token "
                        "are being uploaded unencrypted")
            push(home)
        else:
            vault.forget_phrase()
            _finish_withdrawal(home)


def _finish_withdrawal(home: Path | None) -> bool:
    with _lock:
        if not withdraw(home):
            return False
        state.update(lambda d: d.setdefault("beta", state.default_beta()).update(escrow_withdraw_pending=False), home)
        return True


def remember_orphan(uid: str, home: Path | None = None) -> None:
    """Copies left behind by someone who signed out offline. Only they can
    delete them now, so it waits for them to sign in here again."""
    def apply(data: dict) -> None:
        orphans = data.setdefault("beta", state.default_beta()).setdefault("escrow_orphans", [])
        if uid and uid not in orphans:
            orphans.append(uid)

    state.update(apply, home)
    log.warning("escrowed keys could not be deleted at sign-out; they will be when that person signs in again")


def retry_orphans(home: Path | None = None) -> bool:
    data = state.load(home)
    uid = (data.get("account") or {}).get("user_id")
    if not uid or uid not in (data.get("beta") or {}).get("escrow_orphans", []):
        return False
    token = identity.access_token(home)
    if not (token and withdraw_for(uid, str(data.get("device_id") or ""), token)):
        return False
    state.update(lambda d: d["beta"]["escrow_orphans"].remove(uid)
                 if uid in d["beta"]["escrow_orphans"] else None, home)
    return True


def reconcile(home: Path | None = None) -> None:
    """What a launch (and a sign-in) does: finish a pending deletion, clear up
    after an offline sign-out, and refresh the copy if escrow is on."""
    beta = state.load(home).get("beta") or {}
    if beta.get("escrow_withdraw_pending") and not beta.get("escrow"):
        _finish_withdrawal(home)
    retry_orphans(home)
    push(home)


def push_soon(home: Path | None = None) -> None:
    """Push off the caller's thread, for the moments a secret changes:
    encryption switched on, GitHub connected, the GitHub token rotated."""
    try:
        if not enabled(home):
            return
    except state.StateError:
        return

    def run() -> None:
        try:
            push(home)
        except Exception as exc:                       # never take the process down
            log.info("beta escrow skipped (%s)", type(exc).__name__)

    threading.Thread(target=run, name="primnox2-escrow", daemon=True).start()


# GitHub retires the old refresh token each time it issues a new one; the copy
# upstream is dead until it hears about the new pair.
github.on_rotation(lambda: push_soon())


def _label() -> str:
    from .checkin import label
    return label()


def _device_uuid(raw: str) -> str:
    from .checkin import device_uuid
    return device_uuid(raw)
