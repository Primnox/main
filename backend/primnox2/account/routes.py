"""HTTP for the Primnox account.

A router rather than more of app.py, the way integrations/routes.py is: this is
a new surface with no state shared with the conversation runtime.

Handlers that reach Supabase are plain `def`, so FastAPI runs them on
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
import logging
import re

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import HTMLResponse

from .. import paths
from ..sync import choice as sync_choice
from . import checkin, escrow, former_backup, identity, reply_stats, state

router = APIRouter()


class _RedactCallbackQuery(logging.Filter):
    """uvicorn logs the whole request line, and the browser hands the OAuth
    code back in the query string. The code is single-use and useless without
    the PKCE verifier, but a one-time credential still does not belong in a
    log file."""

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple):
            record.args = tuple(
                _REDACT.sub(r"\1=<redacted>", a) if isinstance(a, str) and "/account/oauth/callback" in a else a
                for a in args
            )
        return True


_REDACT = re.compile(r"\b(code|flow)=[^&\s\"]+")
logging.getLogger("uvicorn.access").addFilter(_RedactCallbackQuery())



def _fail(code: str, message: str, status: int):
    raise HTTPException(status_code=status, detail={"code": code, "message": message})


def account_view() -> dict:
    try:
        data = state.load()
    except state.StateError as exc:
        _fail("account_file_newer", str(exc), 500)
    acct = data.get("account")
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
        # Once, for whoever had a backup to GitHub: that it has ended, and where the last copy is.
        "former_backup": former_backup.view(data),
        # Whether they were asked already if their chats and memory are to be on the web too (sync/).
        "sync_asked": acct is None or sync_choice.of(paths.root(), acct.get("user_id")) is not None,
        # Beta only, and both are the person's own choice. The warning travels
        # with the state so the words the UI shows and the ones the escrow
        # module acts on cannot drift apart.
        "beta": {
            # Per person: the list holds who switched it off.
            "checkin": (acct or {}).get("user_id") not in (data.get("beta") or {}).get("checkin_off", []),
            "stats": (acct or {}).get("user_id") not in (data.get("beta") or {}).get("stats_off", []),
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
    except identity.IdentityError as exc:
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


@router.post("/account/signin/forgot")
def signin_forgot(payload: dict = Body(...)) -> dict:
    """Mail a link to choose a new password. Says the same whether or not there is an account for that address."""
    email = payload.get("email")
    if not isinstance(email, str):
        _fail("invalid_input", "Enter your email address.", 422)
    try:
        notice = identity.forgot_password(email)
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


# ── what is left of the backup to GitHub (former_backup.py) ──────────────────
@router.post("/account/former-backup/open")
def former_backup_open(payload: dict = Body(...)) -> dict:
    """Open one of two GitHub pages in the user's own browser, where they are signed in to GitHub. The client names a page; it
    never supplies a URL, so this cannot be turned into "open anything"."""
    if not former_backup.open_page(str(payload.get("target") or "")):
        _fail("no_repo", "There is no backup on GitHub to open.", 409)
    return account_view()


@router.post("/account/former-backup/dismiss")
def former_backup_dismiss() -> dict:
    return _call(former_backup.dismiss)


# ── beta ─────────────────────────────────────────────────────────────────────
@router.post("/account/beta")
def set_beta(payload: dict = Body(...)) -> dict:
    """The beta switches. Plain `def`: turning escrow on uploads, and
    turning it off deletes, before this answers — so the person sees the state
    they actually have, not the one they asked for.

    Signed out, no switch means anything: there is no account to write a
    row for, and letting them be set would record a consent nobody gave.
    """
    if not (state.load().get("account") or {}):
        _fail("signed_out", "Sign in first.", 401)
    # Real booleans only. bool("false") is True, and "false" arriving as a
    # string would have uploaded someone's keys on the word "false".
    for key in ("checkin", "stats", "escrow"):
        if key in payload and not isinstance(payload[key], bool):
            _fail("invalid_input", f"{key} must be true or false.", 422)
    if "checkin" in payload:
        checkin.set_enabled(payload["checkin"])
    if "stats" in payload:
        reply_stats.set_enabled(payload["stats"])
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
