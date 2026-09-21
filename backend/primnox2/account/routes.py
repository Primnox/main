"""HTTP for sign-in and backup.

A router rather than more of app.py, the way integrations/routes.py is: this is
a new surface with no state shared with the conversation runtime.

Handlers that can reach GitHub are plain `def`, so FastAPI runs them on its
thread pool — a slow GitHub must not stall the websocket streaming a reply.
`GET /account` never reaches GitHub at all: it is what the sign-in gate asks on
every launch, and a signed-in user who is offline must get an answer at once.

Every route answers with the whole account view, so the UI replaces its state
with whatever came back instead of patching pieces of it. Errors are
`{"detail": {"code", "message"}}` — the UI switches on `code` and shows
`message`, which is written for a person.
"""
from __future__ import annotations

import webbrowser

from fastapi import APIRouter, Body, HTTPException

from . import backup, github, signin, state

router = APIRouter()


def _fail(code: str, message: str, status: int):
    raise HTTPException(status_code=status, detail={"code": code, "message": message})


def account_view() -> dict:
    try:
        data = state.load()
    except state.StateError as exc:
        _fail("account_file_newer", str(exc), 500)
    acct = data.get("account")
    device = signin.device_view()
    if acct is not None:
        status = "signed_in"
    elif device is not None and device["status"] == signin.PENDING:
        status = "signing_in"
    else:
        status = "signed_out"
    return {
        "state": status,
        "user": {"login": acct.get("login"), "name": acct.get("name"), "avatar_url": acct.get("avatar_url")}
        if acct else None,
        "reauth_needed": bool(acct and acct.get("reauth_needed")),
        "credentials_saved": bool(acct.get("credentials_saved", True)) if acct else True,
        # Present while a flow runs — including a re-sign-in from Settings while
        # already signed in — and kept after it ends badly (expired, denied,
        # switched off) so the screen can say which. Gone once it succeeds.
        "device": device,
        "backup": backup.view(data),
        "revoke_url": github.AUTHORIZATIONS_URL,
    }


def _backup_call(fn) -> dict:
    try:
        fn()
    except backup.BackupError as exc:
        _fail(exc.code, exc.message, exc.status)
    return account_view()


@router.get("/account")
def get_account() -> dict:
    return account_view()


@router.post("/account/signin/start")
def signin_start() -> dict:
    try:
        signin.start()
    except github.Unreachable:
        _fail("github_unreachable", "Can't reach GitHub. Primnox needs the internet once, to sign you in.", 502)
    except github.GitHubError as exc:
        if exc.code == "device_flow_disabled":
            _fail("device_flow_disabled",
                  "Sign-in isn't switched on for this build of Primnox. This is a setup problem on "
                  "Primnox's side, not something you did.", 503)
        _fail("github_error", exc.message, 502)
    return account_view()


@router.post("/account/signin/open")
def signin_open() -> dict:
    if not signin.open_browser():
        _fail("no_signin_in_progress", "Start signing in first.", 409)
    return account_view()


def _page_url(target: str, data: dict) -> str | None:
    if target == "install":
        return github.INSTALL_URL
    if target == "revoke":
        return github.AUTHORIZATIONS_URL
    if target == "repo":
        return backup.view(data)["repo_url"]
    raise KeyError(target)


@router.post("/account/open")
def open_page(payload: dict = Body(...)) -> dict:
    """Open one of a fixed set of GitHub pages in the user's own browser —
    where they are already signed in to GitHub, which a webview popup is not.
    The client names a page; it never supplies a URL, so this cannot be turned
    into "open anything"."""
    target = str(payload.get("target") or "")
    try:
        url = _page_url(target, state.load())
    except KeyError:
        _fail("unknown_page", f"There is no page called {target!r}.", 400)
    if not url:
        _fail("no_repo", "Backup hasn't set up a repo yet.", 409)
    webbrowser.open(url)
    return account_view()


@router.post("/account/signin/cancel")
def signin_cancel() -> dict:
    signin.cancel()
    return account_view()


@router.post("/account/signout")
def signout() -> dict:
    signin.sign_out()
    return account_view()


@router.post("/account/backup/enable")
def backup_enable() -> dict:
    return _backup_call(backup.enable)


@router.post("/account/backup/disable")
def backup_disable() -> dict:
    return _backup_call(backup.disable)


@router.post("/account/backup/run")
def backup_run() -> dict:
    return _backup_call(backup.run_now)


@router.post("/account/backup/confirm_owner")
def backup_confirm_owner() -> dict:
    return _backup_call(backup.confirm_owner)
