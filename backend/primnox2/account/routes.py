"""HTTP for the Primnox account, the GitHub connection, and backup.

A router rather than more of app.py, the way integrations/routes.py is: this is
a new surface with no state shared with the conversation runtime.

Handlers that reach Supabase or GitHub are plain `def`, so FastAPI runs them on
its thread pool — a slow network must not stall the websocket streaming a
reply. `GET /account` reaches nothing: it is what the sign-in gate asks on
every launch, and a signed-in user who is offline must get an answer at once.

Every POST answers with the whole account view, so the UI replaces its state
with whatever came back instead of patching pieces of it. Errors are
`{"detail": {"code", "message"}}` — the UI switches on `code` and shows
`message`, which is written for a person. A password is read from the request
body and handed on; nothing here ever puts it in a response.
"""
from __future__ import annotations

import html
import webbrowser

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import HTMLResponse

from . import backup, checkin, escrow, github_connect, identity, restore, state

router = APIRouter()


_ERRORS = (identity.IdentityError, github_connect.ConnectError, backup.BackupError)


def _fail(code: str, message: str, status: int):
    raise HTTPException(status_code=status, detail={"code": code, "message": message})


def account_view() -> dict:
    try:
        data = state.load()
    except state.StateError as exc:
        _fail("account_file_newer", str(exc), 500)
    acct = data.get("account")
    gh = data.get("github")
    pending = identity.pending_view()
    if acct is not None:
        status = "signed_in"
    elif pending is not None and pending["status"] == identity.PENDING:
        status = "signing_in"
    else:
        status = "signed_out"
    return {
        "state": status,
        "user": {k: acct.get(k) for k in ("name", "email", "avatar_url", "provider")} if acct else None,
        "credentials_saved": bool(acct.get("credentials_saved", True)) if acct else True,
        # A browser sign-in in progress, or the reason the last one failed.
        "pending": pending,
        "github": {
            "connected": gh is not None,
            "login": gh.get("login") if gh else None,
            "avatar_url": gh.get("avatar_url") if gh else None,
            "reauth_needed": bool(gh and gh.get("reauth_needed")),
            "credentials_saved": bool(gh.get("credentials_saved", True)) if gh else True,
            # Present while a connect runs, and kept after it ends badly
            # (expired, denied, switched off) so the screen can say which.
            "device": github_connect.device_view(),
        },
        "backup": backup.view(data),
        "revoke_url": github_connect.REVOKE_URL,
        # Beta only, and both are the person's own choice. The warning travels
        # with the state so the words the UI shows and the ones the escrow
        # module acts on cannot drift apart.
        "beta": {
            # Per person: the list holds who switched it off.
            "checkin": (acct or {}).get("user_id") not in (data.get("beta") or {}).get("checkin_off", []),
            "escrow": bool((data.get("beta") or {}).get("escrow", False)),
            # Switched off, but the copies aren't confirmed deleted yet.
            "escrow_withdraw_pending": bool((data.get("beta") or {}).get("escrow_withdraw_pending", False)),
            # Agreeing to escrow and the keys having arrived are two different
            # facts, and only the second one is a reason to stop worrying.
            "escrow_pushed_at": (data.get("beta") or {}).get("escrow_pushed_at"),
            "escrow_error": (data.get("beta") or {}).get("escrow_error"),
            "escrow_warning": escrow.WARNING,
        },
    }


def _call(fn, *args) -> dict:
    try:
        fn(*args)
    except _ERRORS as exc:
        _fail(exc.code, exc.message, exc.status)
    return account_view()


def _credentials(payload: dict) -> tuple[str, str]:
    email, password = payload.get("email"), payload.get("password")
    if not isinstance(email, str) or not isinstance(password, str):
        _fail("invalid_input", "Enter your email address and password.", 422)
    return email, password


@router.get("/account")
def get_account() -> dict:
    return account_view()


# ── the Primnox account ──────────────────────────────────────────────────────
@router.post("/account/signin/password")
def signin_password(payload: dict = Body(...)) -> dict:
    return _call(identity.sign_in_password, *_credentials(payload))


@router.post("/account/signup/password")
def signup_password(payload: dict = Body(...)) -> dict:
    email, password = _credentials(payload)
    try:
        notice = identity.sign_up_password(email, password)
    except identity.IdentityError as exc:
        _fail(exc.code, exc.message, exc.status)
    return {**account_view(), "notice": notice}


@router.post("/account/signin/github")
def signin_github() -> dict:
    return _call(identity.start_github)


@router.post("/account/signin/cancel")
def signin_cancel() -> dict:
    return _call(identity.cancel_github)


@router.get("/account/oauth/callback", response_class=HTMLResponse)
def oauth_callback(flow: str | None = None, code: str | None = None, error: str | None = None,
                   error_description: str | None = None) -> HTMLResponse:
    """Where the browser lands after GitHub, via Supabase. Shows fixed
    sentences only — nothing from the URL is echoed into the page."""
    try:
        identity.finish_github(flow, code, error, error_description)
    except identity.IdentityError as exc:
        return _page("Sign-in didn't finish", exc.message, 400)
    return _page("You're signed in to Primnox", "You can close this tab and go back to Primnox.", 200)


def _page(title: str, text: str, status: int) -> HTMLResponse:
    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="referrer" content="no-referrer"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<style>body{{font:16px/1.5 system-ui,sans-serif;margin:0;min-height:100vh;display:grid;place-items:center;
background:#111316;color:#e8e8ea}}main{{max-width:28rem;padding:2rem}}h1{{font-size:1.4rem;margin:0 0 .5rem}}
p{{color:#b4b6bb;margin:0}}</style></head>
<body><main><h1>{html.escape(title)}</h1><p>{html.escape(text)}</p></main></body></html>"""
    # The URL carried a one-time code; nothing about this page should be kept.
    return HTMLResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


@router.post("/account/signout")
def signout() -> dict:
    return _call(identity.sign_out)


# ── the GitHub connection (backup only) ──────────────────────────────────────
@router.post("/account/github/connect")
def github_connect_start() -> dict:
    return _call(github_connect.start)


@router.post("/account/github/open")
def github_connect_open() -> dict:
    return _call(github_connect.open_browser)


@router.post("/account/github/cancel")
def github_connect_cancel() -> dict:
    return _call(github_connect.cancel)


@router.post("/account/github/disconnect")
def github_disconnect() -> dict:
    return _call(github_connect.disconnect)


# ── pages on GitHub, opened in the user's own browser ────────────────────────
def _page_url(target: str, data: dict) -> str | None:
    if target == "install":
        return backup.INSTALL_URL
    if target == "revoke":
        return github_connect.REVOKE_URL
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


# ── backup ───────────────────────────────────────────────────────────────────
@router.post("/account/backup/enable")
def backup_enable() -> dict:
    return _call(backup.enable)


@router.post("/account/backup/disable")
def backup_disable() -> dict:
    return _call(backup.disable)


@router.post("/account/backup/run")
def backup_run() -> dict:
    return _call(backup.run_now)


@router.get("/account/backup/list")
def backup_list() -> dict:
    """The backups in the person's GitHub, one a computer, and how many chats one would replace here."""
    try:
        return restore.listed()
    except _ERRORS as exc:
        _fail(exc.code, exc.message, exc.status)


@router.post("/account/backup/restore")
def backup_restore(payload: dict = Body(...)) -> dict:
    """Fetch a backup and lay it ready. It takes the place of what is here at the next start."""
    device, words = payload.get("id"), payload.get("words")
    if not isinstance(device, str) or not state._ref_safe(device):
        _fail("invalid_input", "Pick a backup from the list.", 422)
    if not isinstance(words, str) or not words.strip():
        _fail("wrong_words", "Type the 12 words that open this backup.", 422)
    return _call(restore.stage, device, words)


@router.post("/account/backup/restore/cancel")
def backup_restore_cancel() -> dict:
    return _call(restore.cancel)


@router.post("/account/backup/confirm_owner")
def backup_confirm_owner() -> dict:
    return _call(backup.confirm_owner)


# ── beta ─────────────────────────────────────────────────────────────────────
@router.post("/account/beta")
def set_beta(payload: dict = Body(...)) -> dict:
    """The two beta switches. Plain `def`: turning escrow on uploads, and
    turning it off deletes, before this answers — so the person sees the state
    they actually have, not the one they asked for.

    Signed out, neither switch means anything: there is no account to write a
    row for, and letting them be set would record a consent nobody gave.
    """
    if not (state.load().get("account") or {}):
        _fail("signed_out", "Sign in first.", 401)
    # Real booleans only. bool("false") is True, and "false" arriving as a
    # string would have uploaded someone's keys on the word "false".
    for key in ("checkin", "escrow"):
        if key in payload and not isinstance(payload[key], bool):
            _fail("invalid_input", f"{key} must be true or false.", 422)
    if "checkin" in payload:
        checkin.set_enabled(payload["checkin"])
    words = payload.get("words")
    if words is not None and not isinstance(words, str):
        _fail("invalid_input", "words must be text.", 422)
    if "escrow" in payload:
        try:
            escrow.set_enabled(payload["escrow"], words=words)
        except escrow.WordsNeeded:
            _fail("words_needed", "Type your 12 recovery words to upload them. "
                  "This computer keeps only the key they make, not the words.", 409)
        except ValueError as exc:
            _fail("wrong_words", str(exc), 422)
    return account_view()
