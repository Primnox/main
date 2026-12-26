"""The encrypted backup: primnox.db, sealed with the 12-word vault key, in a
private `primnox-data` repo in the user's own GitHub account.

The rule this module exists to keep: nothing unencrypted leaves the machine.
No vault key, no snapshot, no request — checked on every run, not only when
backup is switched on, so the vault being turned off by any path stops the
backup too.

Repo layout. `main` belongs to Primnox Web (docs/ARCHITECTURE_WEB.md §9.2) and
is never touched here. Each machine owns one branch, `backup/{device_id}`,
holding exactly one parentless commit that is force-moved on every push — so
two machines never race, and the repo stays the size of one snapshot per
machine instead of growing by the whole database every day.
"""
from __future__ import annotations

import calendar
import hashlib
import json
import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .. import paths
from ..settings import tunables
from ..storage import db as storage_db
from ..storage import vault
from . import github, snapshot, state

log = logging.getLogger("primnox2.account")

# Where a user grants Primnox its one repository. Re-exported so the router
# never has to reach past this manager into the GitHub client.
INSTALL_URL = github.INSTALL_URL
REPO_NAME = "primnox-data"
REPO_DESCRIPTION = "Encrypted Primnox data. Payloads are AES-256-GCM ciphertext."
FORMAT = "primnox-desktop-backup/1"
VAULT_PATH = "desktop/primnox.db.vault"
META_PATH = "desktop/meta.json"
# GitHub rejects any single file over 100 MB. Staying clear of the edge means a
# refusal is ours, with a readable message, instead of GitHub's.
MAX_CIPHERTEXT_BYTES = 95 * 1024 * 1024
_MB = 1024 * 1024

OFF = "off"
NEEDS_INSTALL = "needs_install"
READY = "ready"
RUNNING = "running"
ERROR = "error"
BLOCKED = "blocked_account_mismatch"


class BackupError(Exception):
    def __init__(self, code: str, message: str, status: int):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


_push_lock = threading.Lock()
_running = threading.Event()
_stopping = threading.Event()
_wake = threading.Event()
_scheduler_started = False
_scheduler_guard = threading.Lock()


def _db(home: Path | None) -> Path:
    return (home or paths.root()) / "primnox.db"


def _iso(ts: float | None = None) -> str:
    return datetime.fromtimestamp(time.time() if ts is None else ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _epoch(iso: str | None) -> float | None:
    if not iso:
        return None
    return float(calendar.timegm(time.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")))


def branch_for(data: dict) -> str:
    return f"backup/{data['device_id']}"


# ── what the UI sees ─────────────────────────────────────────────────────────
def view(data: dict) -> dict:
    b = data["backup"]
    if data.get("account") is None:
        status = OFF
    elif b["owner_mismatch"]:
        status = BLOCKED
    elif _running.is_set():
        status = RUNNING
    elif not b["enabled"]:
        status = NEEDS_INSTALL if b["needs_install"] else OFF
    elif b["last_error"]:
        status = ERROR
    else:
        status = READY
    repo = b["repo_full_name"]
    return {
        "state": status,
        "repo_full_name": repo,
        "repo_url": f"https://github.com/{repo}/tree/{branch_for(data)}" if repo else None,
        "install_url": INSTALL_URL if status == NEEDS_INSTALL else None,
        "last_pushed_at": b["last_pushed_at"],
        # Every screen says Primnox reaches one repository. With "All
        # repositories" chosen on GitHub that isn't true, and it's said.
        "access_warning": (
            "On GitHub, Primnox is installed on all of your repositories, not only primnox-data. "
            "Change it to \"Only select repositories\" to limit what it can reach."
            if b.get("all_repos") and status != OFF else None),
        # A backup is ready and takes the place of what is here at the next start.
        "restore_from": b["restore_from"] if vault.restore_waiting(_db(None)) else None,
        # disable() clears the error, so one still present while "off" is the
        # reason backup switched itself off (encryption was turned off).
        "last_error": b["last_error"] if status in (ERROR, OFF, NEEDS_INSTALL) else None,
    }


# ── setup ────────────────────────────────────────────────────────────────────
def _require_ready(data: dict, home: Path | None) -> None:
    if data.get("account") is None:
        raise BackupError("signed_out", "Sign in to Primnox first.", 401)
    if data.get("github") is None:
        raise BackupError("github_not_connected",
                          "Connect GitHub first — backup writes to a private repository in your GitHub account.", 409)
    if data["backup"]["owner_mismatch"]:
        raise BackupError(
            "account_mismatch",
            "The data on this computer belonged to a different Primnox account. Confirm it should "
            "go to this account's backup before backup can start.", 409)
    if not vault.is_enabled(_db(home)):
        raise BackupError(
            "vault_off",
            "Backup only stores encrypted data. Turn on encryption (the 12 words) first.", 409)
    if vault.current_key() is None:
        # Encryption is on; only its key can't be read this moment (a locked
        # session, the keyring service restarting). Not a reason to switch
        # anything off, and not "turn encryption on" — it is on.
        raise BackupError(
            "key_unreadable",
            "Primnox can't read your encryption key from this computer's keychain right now. "
            "Backup will try again.", 409)


def _record(home: Path | None, **fields) -> None:
    state.update(lambda d: d["backup"].update(**fields), home)


def _plain(exc: github.GitHubError) -> str:
    """GitHub's own words name endpoints and integrations; a person needs to
    know what to do. The detail stays in the log, not on the screen."""
    if exc.status in (401, 403) and "rate limit" in exc.message.lower():
        return "GitHub is asking Primnox to slow down. Backup will try again later."
    if exc.status == 403:
        return ("GitHub won't let Primnox write to the backup repository. On GitHub, check Primnox is still "
                "installed on primnox-data, then try again.")
    if exc.status == 404:
        return ("Primnox can't find the backup repository any more. Turn backup off and on again to set it up.")
    if exc.status == 422:
        return "GitHub refused the backup. Turn backup off and on again to set it up."
    if exc.status >= 500:
        return "GitHub is having trouble. Backup will try again."
    return "Backup couldn't reach the repository. Backup will try again."


def _github_failure(home: Path | None, exc: github.GitHubError) -> BackupError:
    if not isinstance(exc, (github.ReauthNeeded, github.Unreachable)):
        log.warning("GitHub refused a backup step: %s", exc.message)
    if isinstance(exc, github.ReauthNeeded):
        def mark(d: dict) -> None:
            if d.get("github"):
                d["github"]["reauth_needed"] = True
            d["backup"]["last_error"] = exc.message
        state.update(mark, home)
        return BackupError("reauth_needed", exc.message, 401)
    if isinstance(exc, github.Unreachable):
        _record(home, last_error="Can't reach GitHub right now. Backup will try again.")
        return BackupError("github_unreachable", "Can't reach GitHub right now.", 502)
    message = _plain(exc)
    _record(home, last_error=message)
    return BackupError("github_error", message, 502)


def enable(home: Path | None = None) -> dict:
    data = state.load(home)
    _require_ready(data, home)
    login = data["github"]["login"]
    try:
        inst = github.find_installation(login)
        if inst is None:
            _record(home, needs_install=True, last_error=None)
            return view(state.load(home))
        repo = github.get_repo(login, REPO_NAME)
        if repo is None:
            try:
                repo = github.create_repo(REPO_NAME, REPO_DESCRIPTION)
            except github.GitHubError as exc:
                if exc.status == 422:
                    # The repo exists but this installation can't see it — the
                    # usual cause is "Only select repositories" without it.
                    message = (f"You already have a repository called {REPO_NAME}, but Primnox can't see it. "
                               "On GitHub, add it to Primnox's installation, then try again.")
                    _record(home, needs_install=True, last_error=message)
                    raise BackupError("repo_out_of_reach", message, 409) from exc
                raise
        if not repo.get("private"):
            message = (f"{repo.get('full_name', REPO_NAME)} is public. Primnox only backs up to a private "
                       "repo — make it private on GitHub, then try again.")
            _record(home, last_error=message)
            raise BackupError("repo_public", message, 409)
        every_repo = inst.get("repository_selection") == "all"
        github.attach_repo(int(inst["id"]), int(repo["id"]))
        # "All repositories" already covers primnox-data; its repository list
        # is every repo the person owns, and checking it for one of them was
        # both pointless and, past a hundred, wrong.
        if not every_repo and not any(int(r.get("id", 0)) == int(repo["id"])
                                      for r in github.installation_repos(int(inst["id"]))):
            message = (f"Primnox isn't allowed to write to {repo['full_name']}. On GitHub, open Primnox's "
                       "installation and add the primnox-data repository, then try again.")
            _record(home, needs_install=True, last_error=message)
            raise BackupError("repo_out_of_reach", message, 409)
    except github.GitHubError as exc:
        raise _github_failure(home, exc) from exc

    _record(home, enabled=True, needs_install=False, installation_id=int(inst["id"]),
            repo_full_name=repo["full_name"], repo_id=int(repo["id"]), last_error=None,
            all_repos=every_repo)
    push(home, force=True)
    _wake.set()
    return view(state.load(home))


def disable(home: Path | None = None) -> dict:
    _record(home, enabled=False, needs_install=False, last_error=None)
    _wake.set()
    return view(state.load(home))


def confirm_owner(home: Path | None = None) -> dict:
    def accept(d: dict) -> None:
        if d.get("account") is None:
            raise BackupError("signed_out", "Sign in to Primnox first.", 401)
        d["last_owner_id"] = d["account"]["user_id"]
        d["backup"]["owner_mismatch"] = False
    state.update(accept, home)
    return view(state.load(home))


# ── push ─────────────────────────────────────────────────────────────────────
def push(home: Path | None = None, *, force: bool = False) -> dict:
    """Snapshot, seal, upload, move the branch. `force` pushes even when the
    data has not changed since the last push — what "Back up now" means."""
    if not _push_lock.acquire(blocking=False):
        return view(state.load(home))           # one already running
    _running.set()
    try:
        return _push(home, force)
    finally:
        _running.clear()
        _push_lock.release()


def _push(home: Path | None, force: bool) -> dict:
    data = state.load(home)
    b = data["backup"]
    if data.get("account") is None or data.get("github") is None or not b["enabled"]:
        raise BackupError("backup_off", "Backup is off.", 409)
    if _stopping.is_set():
        return view(data)
    try:
        _require_ready(data, home)
    except BackupError as exc:
        if exc.code == "vault_off":
            _record(home, enabled=False,
                    last_error="Encryption was turned off, so backup stopped. Turn it back on to resume.")
        elif exc.code == "key_unreadable":
            _record(home, last_attempt_at=_iso(), last_error=exc.message)   # stays on; retried
        raise

    _record(home, last_attempt_at=_iso())
    try:
        snap = snapshot.take(_db(home))
    except snapshot.DatabaseUnavailable as exc:
        # Shutting down, or the file is momentarily locked. Backup stays on.
        _record(home, last_error=str(exc))
        raise BackupError("database_busy", str(exc), 409) from exc
    except snapshot.VaultUnavailable as exc:
        if vault.is_enabled(_db(home)):
            # The key vanished between the check above and the snapshot — the
            # same momentary hiccup, not encryption being turned off.
            message = ("Primnox can't read your encryption key from this computer's keychain right now. "
                       "Backup will try again.")
            _record(home, last_error=message)
            raise BackupError("key_unreadable", message, 409) from exc
        _record(home, enabled=False, last_error=str(exc))
        raise BackupError("vault_off", str(exc), 409) from exc

    if not force and snap.plaintext_sha256 == b["last_snapshot_sha256"] and snap.key_id == b["last_key_id"]:
        _record(home, last_error=None)
        return view(state.load(home))

    size = len(snap.ciphertext)
    if size > MAX_CIPHERTEXT_BYTES:
        message = (f"Your encrypted data is {size / _MB:.0f} MB; GitHub takes at most "
                   f"{MAX_CIPHERTEXT_BYTES // _MB} MB per file. Backup can't split it yet.")
        _record(home, last_error=message)
        raise BackupError("snapshot_too_large", message, 413)

    repo = b["repo_full_name"]
    if not repo:
        message = "Backup hasn't finished setting up. Turn it on again."
        _record(home, enabled=False, last_error=message)
        raise BackupError("not_set_up", message, 409)
    try:
        owner, _, name = repo.partition("/")
        current = github.get_repo(owner, name)
    except github.GitHubError as exc:
        raise _github_failure(home, exc) from exc
    if current is None:
        message = "Primnox can't find the backup repository any more. Turn backup off and on again to set it up."
        _record(home, last_error=message)
        raise BackupError("repo_missing", message, 409)
    if not current.get("private"):
        # Checked at setup, and again here: making a repository public is one
        # click on GitHub, and nothing else would notice.
        message = (f"{repo} is public now. Primnox only backs up to a private repository — "
                   "make it private on GitHub and backup carries on by itself.")
        _record(home, last_error=message)
        raise BackupError("repo_public", message, 409)

    meta = json.dumps({
        "format": FORMAT,
        # What a restore needs to know before it opens the file: storage/db.py
        # refuses a database newer than the build that opens it.
        "schema_version": storage_db.SCHEMA_VERSION,
        "created_at": _iso(),
        "bytes": size,
        "sha256": hashlib.sha256(snap.ciphertext).hexdigest(),
    }, indent=2).encode("utf-8")
    try:
        files = {VAULT_PATH: github.create_blob(repo, snap.ciphertext),
                 META_PATH: github.create_blob(repo, meta)}
        tree = github.create_tree(repo, files)
        commit = github.create_commit(repo, f"Primnox backup from {data['device_id'][:8]}", tree)
        github.set_branch(repo, branch_for(data), commit)
    except github.GitHubError as exc:
        raise _github_failure(home, exc) from exc

    _record(home, last_pushed_at=_iso(), last_snapshot_sha256=snap.plaintext_sha256,
            last_key_id=snap.key_id, last_error=None)
    log.info("backup pushed (%d bytes)", size)
    return view(state.load(home))


def run_now(home: Path | None = None) -> dict:
    return push(home, force=True)


# ── schedule ─────────────────────────────────────────────────────────────────
def seconds_until_due(b: dict, *, now: float, interval_s: float, retry_s: float) -> float | None:
    """None when nothing is ever due (backup off). A failed attempt retries
    after `retry_s` rather than waiting out the whole interval."""
    if not b["enabled"]:
        return None
    last_push = _epoch(b["last_pushed_at"])
    if last_push is None and not b["last_error"]:
        return 0.0
    if b["last_error"] and b["last_attempt_at"]:
        due = _epoch(b["last_attempt_at"]) + retry_s
    else:
        due = (last_push or 0.0) + interval_s
    return max(0.0, due - now)


# However far away the next push is, wake at least this often: the interval is
# a tunable, and a sleeping thread would otherwise hold yesterday's value.
MAX_SLEEP_S = 3600.0


def next_sleep(delay: float | None) -> float | None:
    return None if delay is None else min(delay, MAX_SLEEP_S)


def reschedule() -> None:
    """Recompute the next backup now — after a settings change, say."""
    _wake.set()


def _loop() -> None:
    while True:
        if _stopping.is_set():
            # Shutting down. Park until a new startup wakes us — looping here
            # with a push already due would spin a core until the process ends.
            _wake.wait()
            _wake.clear()
            continue
        try:
            data = state.load()
            delay = seconds_until_due(
                data["backup"], now=time.time(),
                interval_s=float(tunables.get("backup.interval_hours")) * 3600.0,
                retry_s=float(tunables.get("backup.retry_minutes")) * 60.0,
            ) if data.get("account") else None
        except Exception as exc:                 # never let the thread die
            log.warning("backup schedule could not be computed: %s", exc)
            delay = 3600.0
        woke = _wake.wait(timeout=next_sleep(delay))
        _wake.clear()
        if woke or _stopping.is_set():
            continue                             # settings changed: recompute first
        try:
            push()
        except BackupError as exc:
            log.info("scheduled backup did not run: %s", exc.message)
        except Exception as exc:
            log.warning("scheduled backup failed: %s", exc)


def cleanup_stale_snapshots(home: Path | None = None) -> int:
    """Remove any unencrypted snapshot left behind by a crash."""
    return snapshot.cleanup_stale(home or paths.root())


def start_scheduler(home: Path | None = None) -> None:
    """Once per process. Sleeps until the next push is due, or until enable,
    disable or Back up now wakes it — no polling timer."""
    global _scheduler_started
    resume()
    try:
        cleanup_stale_snapshots(home)
    except Exception as exc:                       # never block startup on housekeeping
        log.warning("could not sweep old snapshots: %s", type(exc).__name__)
    with _scheduler_guard:
        if _scheduler_started:
            _wake.set()
            return
        _scheduler_started = True
    threading.Thread(target=_loop, name="primnox2-backup", daemon=True).start()


def stop(timeout: float = 30.0) -> bool:
    """Before shutdown locks the vault: no new snapshot may start, and one in
    progress must finish reading primnox.db before the plaintext is deleted.
    An upload in flight is unaffected — it only holds bytes in memory.

    The door is shut inside the snapshot lock (snapshot.close), so a push that
    passed its own check a moment ago still cannot open the database after
    this returns."""
    _stopping.set()
    got = snapshot.LOCK.acquire(timeout=timeout)
    if got:
        snapshot.LOCK.release()
    snapshot.close()
    return got


def resume() -> None:
    _stopping.clear()
    snapshot.reopen()
