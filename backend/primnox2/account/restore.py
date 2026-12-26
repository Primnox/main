"""Bringing a backup back: the way out of what backup.py puts in.

Until 2026-12-26 only scripts/decrypt_backup.py could open a backup, and that
needs Python and a copy of the source: somebody whose laptop had died had the
file, and the words, and no way in.

What is restored takes the place of everything in this computer's database, at
the next start (storage/vault.py `_place_restore`): the running app holds the
database open. Until then nothing has changed and it can be called off. The
database that was there is not kept beside it. There is one database, and a
second copy would be out of reach of "forget" and "delete".

After it, this computer is encrypted with the backup's words. They open the
backup, so they are the ones the person has.

Nothing here writes the words down. An error may name one that was mistyped, on the screen only.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import threading
import uuid
from pathlib import Path

from .. import paths
from ..storage import db as storage_db
from ..storage import vault
from . import backup, github, state

log = logging.getLogger("primnox2.account")

BackupError = backup.BackupError
_PREFIX = "backup/"
_one_at_a_time = threading.Lock()


def _failed(home: Path | None, exc: github.GitHubError) -> BackupError:
    if isinstance(exc, github.ReauthNeeded):
        state.update(lambda d: d["github"].update(reauth_needed=True) if d.get("github") else None, home)
        return BackupError("reauth_needed", "GitHub has disconnected Primnox. Connect GitHub again, then restore.", 401)
    if isinstance(exc, github.Unreachable):
        return BackupError("github_unreachable",
                           "Can't reach GitHub right now. Check the internet connection and try again.", 502)
    log.warning("GitHub refused a restore step: %s", exc.message)
    return BackupError("github_error", "GitHub didn't hand over the backup. Try again in a few minutes.", 502)


def _repo(home: Path | None) -> str:
    """The repository backups are in, on a computer that may never have made one."""
    data = state.load(home)
    if data.get("account") is None:
        raise BackupError("signed_out", "Sign in to Primnox first.", 401)
    if data.get("github") is None:
        raise BackupError("github_not_connected",
                          "Connect GitHub first. Your backup is in a private repository in your GitHub account.", 409)
    login = data["github"]["login"]
    repo = github.get_repo(login, backup.REPO_NAME)
    if repo is None:
        raise BackupError(
            "no_backup",
            f"Primnox can't find a backup in @{login}'s GitHub. If you made it with another GitHub account, connect "
            f"that one. If you took {backup.REPO_NAME} away from Primnox on GitHub, allow it again.", 404)
    return repo["full_name"]


def _meta(repo: str, files: dict[str, str]) -> dict | None:
    """What backup.py wrote beside the data, or None when this branch holds no backup of ours."""
    if backup.VAULT_PATH not in files or backup.META_PATH not in files:
        return None
    try:
        meta = json.loads(github.read_blob(repo, files[backup.META_PATH]))
    except ValueError:
        return None
    return meta if isinstance(meta, dict) and meta.get("format") == backup.FORMAT else None


def _whats_wrong_with(words: str) -> str:
    typed, known = words.lower().split(), set(vault.load_wordlist())
    if len(typed) != 12:
        return f"A backup opens with 12 words, and that is {len(typed)}."
    strange = [w for w in typed if w not in known]
    if strange:
        return f"\"{strange[0]}\" isn't one of the words Primnox gives out. Check the spelling."
    return "Those 12 words don't belong together. Check each of them, and that they are in the right order."


def _chats_here() -> int:
    try:
        return storage_db.connect().execute(
            "SELECT count(DISTINCT conversation_id) FROM turns").fetchone()[0]
    except (sqlite3.Error, RuntimeError):
        return 0


def listed(home: Path | None = None) -> dict:
    """The backups there are, one a computer, newest first; and how many chats one would replace here."""
    try:
        repo = _repo(home)
        mine = state.load(home)["device_id"]
        found = []
        for branch, commit in github.branches(repo, _PREFIX).items():
            meta = _meta(repo, github.tree_files(repo, commit))
            if meta:
                device = branch.removeprefix(_PREFIX)
                found.append({"id": device, "this_computer": device == mine, "created_at": meta.get("created_at"),
                              "bytes": meta.get("bytes"),
                              "newer": int(meta.get("schema_version") or 0) > storage_db.SCHEMA_VERSION})
    except github.GitHubError as exc:
        raise _failed(home, exc) from exc
    found.sort(key=lambda b: str(b["created_at"] or ""), reverse=True)
    return {"backups": found, "chats_here": _chats_here()}


def stage(device: str, words: str, home: Path | None = None) -> None:
    """Fetch one, open it with its words, check it, and lay it ready for the next start."""
    if not _one_at_a_time.acquire(blocking=False):
        raise BackupError("restore_running", "A backup is being fetched already. Wait for it to finish.", 409)
    try:
        _stage(device, words, home)
    finally:
        _one_at_a_time.release()


def _stage(device: str, words: str, home: Path | None) -> None:
    if storage_db.sqlcipher is None:
        raise BackupError("no_encryption", "This build of Primnox can't open encrypted data, so it can't restore a "
                                           "backup. Install Primnox from its website and try there.", 501)
    if not vault.validate_mnemonic(words)[0]:
        raise BackupError("wrong_words", _whats_wrong_with(words), 422)
    try:
        repo = _repo(home)
        commit = github.branches(repo, f"{_PREFIX}{device}").get(f"{_PREFIX}{device}")
        files = github.tree_files(repo, commit) if commit else {}
        meta = _meta(repo, files)
        if meta is None:
            raise BackupError("no_backup", "That backup is no longer on GitHub. Look at the list again.", 404)
        if int(meta.get("schema_version") or 0) > storage_db.SCHEMA_VERSION:
            raise BackupError("newer_backup", "That backup was made by a newer Primnox. Update Primnox, then restore it.", 409)
        sealed = github.read_blob(repo, files[backup.VAULT_PATH])
    except github.GitHubError as exc:
        raise _failed(home, exc) from exc
    if hashlib.sha256(sealed).hexdigest() != meta.get("sha256"):
        raise BackupError("damaged", "The backup didn't arrive whole, so nothing was changed. Try again.", 502)

    key = vault.derive_key(words)
    try:
        plain = vault.open_sealed(sealed, key)
    except Exception:                                    # noqa: BLE001: GCM says only that it doesn't open
        raise BackupError("wrong_words", "Those words don't open this backup. They are the 12 you wrote down when "
                                         "encryption was turned on, on the computer that made it.", 422) from None
    del sealed
    db_path = (home or paths.root()) / "primnox.db"
    # The name snapshot.cleanup_stale() sweeps at every start, should this one stop half way.
    temp = db_path.with_name(f".primnox-backup-{uuid.uuid4().hex}.db")
    try:
        temp.write_bytes(plain)
        del plain
        if not vault.stage_restore(db_path, temp, key):
            raise BackupError("damaged", "The backup opened but Primnox couldn't get it ready, so nothing was changed. "
                                         "Try again, or pick another backup.", 500)
    finally:
        for leftover in (temp, *(temp.with_name(temp.name + s) for s in ("-journal", "-wal", "-shm"))):
            if leftover.exists():
                vault.secure_delete(leftover)
    state.update(lambda d: d["backup"].update(restore_from=str(meta.get("created_at") or "")), home)
    log.info("a backup is ready to take the database's place at the next start")


def cancel(home: Path | None = None) -> None:
    vault.drop_restore((home or paths.root()) / "primnox.db")
    state.update(lambda d: d["backup"].update(restore_from=None), home)
