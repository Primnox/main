"""GitHub, as the `primnox-data` GitHub App's user — HTTP only.

No disk and no keyring here beyond asking tokens.py for the current pair: this
module is the service layer, and the managers (github_connect.py, backup.py) decide
what to store.

Everything runs from the App's PUBLIC client id. GitHub's device flow needs no
client secret, and a token that came from the device flow refreshes without
one either (docs: "Refreshing user access tokens", client_secret "Required
unless the user access token was generated using the device flow"). That is
the whole reason the desktop needs no server: nothing secret ships.
"""
from __future__ import annotations

import base64
import logging
import os
import threading
import time
from typing import Any, Callable

import httpx

from . import tokens

log = logging.getLogger("primnox2.account")

WEB = "https://github.com"
API = "https://api.github.com"
# Public by design — the client id is printed in every authorize URL. The env
# override exists so a fork can point at its own App without a code change.
CLIENT_ID = os.getenv("PRIMNOX2_GITHUB_CLIENT_ID", "Iv23linRbZTuOBh9z7HD")
APP_ID = int(os.getenv("PRIMNOX2_GITHUB_APP_ID", "4795192"))
APP_SLUG = os.getenv("PRIMNOX2_GITHUB_APP_SLUG", "primnox-data")
INSTALL_URL = f"{WEB}/apps/{APP_SLUG}/installations/new"
AUTHORIZATIONS_URL = f"{WEB}/settings/apps/authorizations"
DEVICE_GRANT = "urn:ietf:params:oauth:grant-type:device_code"

# A blob upload of a large encrypted database is the slowest call this makes;
# the read timeout has to survive that on a slow uplink.
_TIMEOUT = httpx.Timeout(connect=15.0, read=300.0, write=300.0, pool=15.0)
# Refresh a little before GitHub says the token dies, so a call started just
# before expiry does not land just after it.
_EXPIRY_MARGIN_S = 60.0

_transport: httpx.BaseTransport | None = None      # tests swap in a MockTransport
_now = time.time
_refresh_lock = threading.Lock()
# Called after each successful rotation. GitHub retires the old refresh token
# when it issues a new one, so anything holding a copy (the beta escrow) is
# holding a dead key until it hears about the new one.
_rotation_hooks: list[Callable[[], None]] = []
_PAGE = 100
# However many repositories someone has, stop somewhere.
_MAX_PAGES = 50


def on_rotation(hook: Callable[[], None]) -> None:
    _rotation_hooks.append(hook)


class GitHubError(Exception):
    def __init__(self, message: str, *, status: int = 0, code: str = ""):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


class ReauthNeeded(GitHubError):
    """The stored token is gone, revoked, or past its refresh window. The app
    keeps working; only backup waits for GitHub to be connected again."""


class Unreachable(GitHubError):
    """GitHub could not be reached at all — offline, DNS, TLS, timeout."""


def _client() -> httpx.Client:
    # follow_redirects: GitHub answers a renamed account's (or a transferred
    # repo's) old paths with 301/307. Not following them failed every backup
    # for ever. httpx drops the Authorization header on a redirect that leaves
    # api.github.com, so this can't hand the token to another host.
    return httpx.Client(transport=_transport, timeout=_TIMEOUT, follow_redirects=True, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "Primnox-Desktop",
    })


def _send(method: str, url: str, **kwargs) -> httpx.Response:
    try:
        with _client() as c:
            return c.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise Unreachable(f"Could not reach GitHub ({type(exc).__name__}).") from exc


# ── device flow (no token yet) ────────────────────────────────────────────────
def _oauth(path: str, form: dict) -> dict:
    resp = _send("POST", f"{WEB}{path}", data=form, headers={"Accept": "application/json"})
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code >= 400 and not body.get("error"):
        raise GitHubError(f"GitHub answered {resp.status_code}.", status=resp.status_code)
    return body


def request_device_code() -> dict:
    body = _oauth("/login/device/code", {"client_id": CLIENT_ID})
    if body.get("error"):
        raise GitHubError(body.get("error_description") or body["error"], code=body["error"])
    return body


def poll_device_token(device_code: str) -> dict:
    """One poll. Returns GitHub's body as-is — `error` values such as
    `authorization_pending` are states of the flow, not failures, and the
    caller (github_connect.py) owns that state machine."""
    return _oauth("/login/oauth/access_token", {
        "client_id": CLIENT_ID, "device_code": device_code, "grant_type": DEVICE_GRANT})


def tokens_from(body: dict) -> tokens.Tokens:
    now = _now()
    expires_in = body.get("expires_in")
    refresh_in = body.get("refresh_token_expires_in")
    return tokens.Tokens(
        access_token=body["access_token"],
        refresh_token=body.get("refresh_token"),
        access_expires_at=now + float(expires_in) if expires_in else None,
        refresh_expires_at=now + float(refresh_in) if refresh_in else None,
    )


# ── token lifecycle ──────────────────────────────────────────────────────────
def _refresh(stale: tokens.Tokens) -> tokens.Tokens:
    with _refresh_lock:
        current = tokens.load()
        if current is not None and current.access_token != stale.access_token:
            return current                  # another thread already refreshed it
        if not stale.refresh_token:
            raise ReauthNeeded("GitHub has disconnected Primnox. Connect GitHub again to resume backup.")
        if stale.refresh_expires_at is not None and _now() >= stale.refresh_expires_at:
            raise ReauthNeeded("GitHub has disconnected Primnox. Connect GitHub again to resume backup.")
        body = _oauth("/login/oauth/access_token", {
            "client_id": CLIENT_ID, "grant_type": "refresh_token", "refresh_token": stale.refresh_token})
        if body.get("error") or not body.get("access_token"):
            raise ReauthNeeded("GitHub no longer accepts Primnox's connection. Connect GitHub again to resume backup.",
                               code=body.get("error", ""))
        fresh = tokens_from(body)
        if not tokens.replace_if_present(fresh):
            # Disconnected (or signed out) while GitHub was answering.
            raise ReauthNeeded("GitHub isn't connected.")
    for hook in list(_rotation_hooks):
        try:
            hook()
        except Exception as exc:                  # a listener must never break the refresh
            log.info("a token-rotation listener failed (%s)", type(exc).__name__)
    return fresh


def _usable() -> tokens.Tokens:
    pair = tokens.load()
    if pair is None:
        raise ReauthNeeded("GitHub isn't connected.")
    if pair.access_expires_at is not None and _now() >= pair.access_expires_at - _EXPIRY_MARGIN_S:
        pair = _refresh(pair)
    return pair


def _api(method: str, path: str, *, json: Any = None, ok: tuple[int, ...] = (200, 201),
         missing_ok: bool = False) -> Any:
    pair = _usable()
    for attempt in (1, 2):
        resp = _send(method, f"{API}{path}", json=json,
                     headers={"Authorization": f"Bearer {pair.access_token}"})
        if resp.status_code == 401 and attempt == 1:
            # Clock skew or a token revoked mid-life: refresh once, retry once.
            pair = _refresh(pair)
            continue
        break
    if resp.status_code == 401:
        raise ReauthNeeded("GitHub no longer accepts Primnox's connection. Connect GitHub again to resume backup.",
                           status=401)
    if missing_ok and resp.status_code == 404:
        return None
    if resp.status_code not in ok:
        try:
            detail = resp.json().get("message") or ""
        except ValueError:
            detail = ""
        raise GitHubError(f"GitHub refused {method} {path}: {detail or resp.status_code}",
                          status=resp.status_code)
    if resp.status_code == 204 or not resp.content:
        return {}
    return resp.json()


# ── account, installation, repo ──────────────────────────────────────────────
def get_user() -> dict:
    return _api("GET", "/user")


def find_installation(login: str | None = None) -> dict | None:
    """This App's installation on the person's own account.

    /user/installations lists every installation the person can reach,
    organisations included. Taking the first one with this App's id picked an
    organisation's installation when there was one — and then refused, because
    the person's own primnox-data isn't in it."""
    mine = [inst for inst in _paged("/user/installations", "installations")
            if int(inst.get("app_id", 0)) == APP_ID]
    for inst in mine:
        account = inst.get("account") or {}
        if login and str(account.get("login", "")).lower() == login.lower():
            return inst
    personal = [inst for inst in mine if (inst.get("account") or {}).get("type") == "User"]
    if personal:
        return personal[0]
    return mine[0] if mine else None


def installation_repos(installation_id: int) -> list[dict]:
    """The repositories this installation may touch, as the signed-in user
    sees them. Used to check that attaching worked rather than assuming it."""
    return _paged(f"/user/installations/{installation_id}/repositories", "repositories")


def _paged(path: str, key: str) -> list[dict]:
    """Every page, not just the first hundred. Someone with a hundred and one
    repositories was told Primnox couldn't see primnox-data."""
    out: list[dict] = []
    for page in range(1, _MAX_PAGES + 1):
        body = _api("GET", f"{path}?per_page={_PAGE}&page={page}")
        items = body.get(key, []) if isinstance(body, dict) else []
        out.extend(items)
        total = body.get("total_count") if isinstance(body, dict) else None
        if len(items) < _PAGE or (isinstance(total, int) and len(out) >= total):
            break
    return out


def get_repo(owner: str, name: str) -> dict | None:
    return _api("GET", f"/repos/{owner}/{name}", missing_ok=True)


def create_repo(name: str, description: str) -> dict:
    return _api("POST", "/user/repos", json={
        "name": name, "private": True, "auto_init": True, "description": description})


def attach_repo(installation_id: int, repo_id: int) -> bool:
    """Add the repo to a selected-repositories installation. GitHub answers
    4xx when the installation already covers every repository — that is not a
    failure, so it is reported rather than raised."""
    try:
        _api("PUT", f"/user/installations/{installation_id}/repositories/{repo_id}", ok=(204, 200))
        return True
    except ReauthNeeded:
        raise
    except GitHubError as exc:
        if 400 <= exc.status < 500:
            return False
        raise


# ── reading a backup back ────────────────────────────────────────────────────
def branches(repo: str, prefix: str) -> dict[str, str]:
    """Every branch whose name starts with `prefix` → the commit it points at."""
    refs = _api("GET", f"/repos/{repo}/git/matching-refs/heads/{prefix}?per_page={_PAGE}")
    return {r["ref"].removeprefix("refs/heads/"): r["object"]["sha"] for r in refs} if isinstance(refs, list) else {}


def tree_files(repo: str, commit_sha: str) -> dict[str, str]:
    """The files of a commit: path → blob sha."""
    body = _api("GET", f"/repos/{repo}/git/trees/{commit_sha}?recursive=1")
    return {f["path"]: f["sha"] for f in body.get("tree", []) if f.get("type") == "blob"}


def read_blob(repo: str, sha: str) -> bytes:
    return base64.b64decode(_api("GET", f"/repos/{repo}/git/blobs/{sha}")["content"])


# ── git data: one orphan commit per push ─────────────────────────────────────
def create_blob(repo: str, data: bytes) -> str:
    body = _api("POST", f"/repos/{repo}/git/blobs", json={
        "content": base64.b64encode(data).decode("ascii"), "encoding": "base64"})
    return body["sha"]


def create_tree(repo: str, files: dict[str, str]) -> str:
    """`files` maps path → blob sha. No base_tree: the tree is exactly these
    files, so an old snapshot can never linger beside a new one."""
    body = _api("POST", f"/repos/{repo}/git/trees", json={"tree": [
        {"path": path, "mode": "100644", "type": "blob", "sha": sha} for path, sha in files.items()]})
    return body["sha"]


def create_commit(repo: str, message: str, tree_sha: str) -> str:
    body = _api("POST", f"/repos/{repo}/git/commits", json={
        "message": message, "tree": tree_sha, "parents": []})
    return body["sha"]


def set_branch(repo: str, branch: str, commit_sha: str) -> None:
    """Point `branch` at `commit_sha`, creating it or force-moving it. This is
    the only write anyone can see — until it lands, the previous snapshot is
    the branch."""
    existing = _api("GET", f"/repos/{repo}/git/ref/heads/{branch}", missing_ok=True)
    if existing is None:
        _api("POST", f"/repos/{repo}/git/refs", json={"ref": f"refs/heads/{branch}", "sha": commit_sha})
    else:
        _api("PATCH", f"/repos/{repo}/git/refs/heads/{branch}", json={"sha": commit_sha, "force": True})
