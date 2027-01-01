"""/web/admin/*, /web/devices, /web/beta/notice and /web/beta-credit: what Primnox's server knows of an account, in the desktop app too.

The dashboard (frontend/src/web/AdminView.tsx) asks for /web/admin/... In Primnox Web its engine in the
page answers, from Primnox's server. Since the desktop signs in to the same account base (supabase.py,
2026-12-19), this PC can ask the same server as the same person, so admins and managers see Admin here
too, and in a browser using this PC through remote control.

Nothing is decided here: the server checks the role on every call (web/server/src/admin.ts), with the
token of whoever is signed in on this PC. Two things the web engine does in the page are done here:
sending an invite's sign-in email (Supabase's own one-time link), and handing back a tester's sealed
chats, which the dashboard opens itself (adminChats.ts), as on the web.
"""
from __future__ import annotations

import re
import threading
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Body, HTTPException, Request

from . import identity, shares, state, supabase

router = APIRouter()

_TIMEOUT = httpx.Timeout(20.0, connect=10.0)
INVITE_RETURN = "https://tester.primnox.tech/?invite=1"
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _server() -> str:
    from ..remote import connector  # the same server remote control uses
    return connector.server_url()


def _my_email() -> str | None:
    acct = state.load().get("account") or {}
    email = acct.get("email")
    return email.lower() if isinstance(email, str) else None


_SENTENCE = re.compile(r"^[A-Z].*\s.*[.!?]$", re.S)       # the web's rule for the same (frontend/src/web/said.ts)


def _no_token() -> HTTPException:
    """Why there is no token to ask with. Somebody signed in, on a train, was told to sign in."""
    if not _user_id():
        return HTTPException(401, "Sign in to your Primnox account on this PC first.")
    if identity.last_session_problem == "session_ended":
        return HTTPException(401, "Your Primnox session has ended. Sign in again.")
    return HTTPException(503, "Primnox couldn’t renew your sign-in just now. Check your connection, then try again.")


def _ask(method: str, path: str, body: dict | None, token: str) -> httpx.Response:
    try:
        with httpx.Client(timeout=_TIMEOUT) as c:
            return c.request(method, f"{_server()}{path}", json=body, headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError:
        raise HTTPException(503, "Primnox’s server didn’t answer. Check your connection, then try again.")


def _call(method: str, path: str, body: dict | None = None) -> dict:
    token = identity.access_token()
    if not token:
        raise _no_token()
    r = _ask(method, path, body, token)
    if r.status_code == 401:
        # The token had run out or was taken back, whatever this PC's clock says. The server turns it down before it does
        # anything, so asking again does nothing twice.
        token = identity.renewed_token(token)
        if not token:
            raise _no_token()
        r = _ask(method, path, body, token)
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        said = data.get("error") if isinstance(data, dict) else None
        # The server's refusals are sentences already ("Only admins and managers can see this."), but for a few codes.
        if isinstance(said, str) and _SENTENCE.match(said.strip()):
            raise HTTPException(r.status_code, said.strip())
        if r.status_code in (502, 503, 504):            # what stands before it answers while it starts again: a page, not words
            raise HTTPException(503, "Primnox’s server is starting again. Try again in a minute.")
        exc = HTTPException(r.status_code, "Primnox’s server didn’t take that. Try again.")
        exc.code = said                                     # one of its few codes, for who asked
        raise exc
    return data if isinstance(data, dict) else {}


def _person(email: str) -> str:
    return f"/admin/people/{quote(email.strip().lower(), safe='')}"


@router.get("/web/admin/me")
def admin_me() -> dict:
    # Everyone asks this when the app opens. No account is no role. No answer is neither: it was said as "not staff", so an
    # admin whose PC came up before its Wi-Fi had no Admin until the app was started again (2026-12-29).
    try:
        role = _call("GET", "/admin/me").get("role")
    except HTTPException as exc:
        if exc.status_code >= 500:
            raise
        role = None
    return {"role": role, "email": _my_email()}


# ── AI credits: Primnox pays for the replies (web/server/src/credits.ts) ────────────────────────────
CREDIT_PROFILE = "Primnox AI credits"
_CREDIT_URL = "https://openrouter.ai/api/v1"
_CREDIT_MODEL = "deepseek/deepseek-v4.1-flash-1214"         # the web's too (web/client/src/model/testerCredit.ts)
_HERE = "credits.here"                                       # {"user_id": whose key this PC keeps, "moved": to another PC}
_NO_CREDIT = {"has": False, "paused_until": None, "request": None, "can_ask": False, "in_use": False}


def _break() -> "tuple[bool | None, float | None]":
    """(this person has a key somewhere, when its break ends). The first is None without an answer from the server."""
    try:
        until = _call("GET", "/model-key/usage").get("paused_until")
    except HTTPException as exc:            # 404: somebody who has them and hasn't used them yet has no key
        return (False if exc.status_code == 404 else None), None
    return True, until if isinstance(until, (int, float)) and not isinstance(until, bool) else None


def _user_id() -> "str | None":
    return (state.load().get("account") or {}).get("user_id")


def _here() -> dict:
    from ..settings import models
    kept = models._read(_HERE, None)
    return kept if isinstance(kept, dict) else {}


def _new_key(replace: bool) -> "str | None":
    """One for this PC (web/server/src/tester-keys.ts). Each has its own, and all of them spend from the same limits. It was
    one for all: setting the credits up on a laptop switched them off on the PC at home (2027-01-02)."""
    from . import checkin
    device = checkin.row_id(str(state.load().get("device_id") or ""), _user_id() or "")
    return _call("POST", "/model-key", {"place": "desktop", "device": device, "replace": replace}).get("key")


def _keep_here(moved: bool) -> None:
    from ..settings import models
    models._write(_HERE, {"user_id": _user_id(), "moved": moved})


def _key_is_off(key: str) -> bool:
    """Whether OpenRouter turns this key down. Asked of the key's own host, and costs nothing. No answer is not a no."""
    try:
        with httpx.Client(timeout=_TIMEOUT) as c:
            return c.request("GET", f"{_CREDIT_URL}/key", headers={"Authorization": f"Bearer {key}"}).status_code == 401
    except httpx.HTTPError:
        return False


def _own_key() -> str:
    """The key this PC was given for whoever is signed in now, or "". Somebody else's, from before they signed out, isn't theirs."""
    from ..settings import models
    me = _user_id()
    if not me or _here().get("user_id") != me or not any(p["name"] == CREDIT_PROFILE for p in models.profiles()):
        return ""
    return models.get_key(CREDIT_PROFILE)


_one_key_at_a_time = threading.Lock()
_replaced: dict[str, str] = {}                  # {"key": the last one a fresh one stood in for}


def key_after_refusal(base_url: str, refused: str) -> str:
    """The key to go on with when OpenRouter turns the credits' one down, or "" when there is none to be had. An admin's
    fresh key (Admin › People) switches the old one off, and nothing told this PC: it went on with it, said "taking a
    break", and Settings had no button, because the app was "using them" (2026-12-29). Primnox's server gives a new one
    only where it took the old one back: on a break, or with another PC using them, there is one still, and it says no.
    Only for the credits' own key at its own host, and one at a time: each reply under way is refused alike."""
    from ..settings import models
    if base_url.rstrip("/") != _CREDIT_URL or not refused:
        return ""
    with _one_key_at_a_time:
        own = _own_key()
        if own != refused:                  # another reply was here first, or it is no key of the credits'
            return own if refused == _replaced.get("key") else ""
        try:
            key = _new_key(replace=False)
        except HTTPException:
            return ""
        if not isinstance(key, str) or not key:
            return ""
        _replaced["key"] = refused
        models.save({"name": CREDIT_PROFILE, "api_key": key})
        _keep_here(moved=False)
        if models.active_name() == CREDIT_PROFILE:
            models.activate(CREDIT_PROFILE)     # the running app reads its key from here
        return key


@router.get("/web/beta-credit")
def beta_credit() -> dict:
    """Whether this account has AI credits, when a break ends, and what became of a request for them. Only the web said
    so, so on a PC it looked as if there were none (2026-12-28). No amounts: nobody is shown what they have used. No
    account and no answer are both "nothing to show", so Settings never waits on this with an error."""
    from ..settings import models
    try:
        mine = _call("GET", "/credits")
    except HTTPException:
        return dict(_NO_CREDIT)
    has = bool(mine.get("has"))
    return {"has": has, "paused_until": _break()[1] if has else None, "request": mine.get("request"),
            "can_ask": bool(mine.get("can_ask")), "in_use": models.active_name() == CREDIT_PROFILE and not _here().get("moved")}


@router.post("/web/beta-credit/request")
def ask_for_credit(payload: dict = Body(default={})) -> dict:
    _call("POST", "/credits/request", {"note": str(payload.get("note") or "")[:500]})
    return beta_credit()


_CREDIT_REFUSED = {
    403: "This account has no AI credits. Ask for them first.",
    409: "Your AI credits are set up on another PC, or were on this one before. Use them here instead, and any other PC stops.",
    "too_many_pcs": "Your AI credits are on as many PCs as they can be. Use them here instead, and the PC that has had them longest stops.",
    429: "Your AI credits can't be set up here just now. If they are paused, wait until they are back. Otherwise try again tomorrow.",
}


@router.post("/web/beta-credit/use")
def use_credit(payload: dict = Body(default={})) -> dict:
    """A key of this PC's own, kept in its keychain like any other, and never handed to a screen."""
    from ..settings import models
    if not models.keyring_available():
        raise HTTPException(409, "This computer has no keychain to keep the key in, so AI credits can't be used here.")
    # Back to them after another model: the key is here already. A new one was asked for each time, refused, and said to be
    # on another PC when this was the only one (2026-12-28). On a break the key is off too, and is still this PC's.
    own = "" if payload.get("replace") is True else _own_key()
    if own and (not _key_is_off(own) or _break()[1] is not None):
        _keep_here(moved=False)
        models.activate(CREDIT_PROFILE)
        return beta_credit()
    try:
        try:
            key = _new_key(replace=payload.get("replace") is True)
        except HTTPException as exc:
            # The server has one for this very PC, and it isn't here or is off (see above): a new one, and no other PC stops.
            if getattr(exc, "code", None) != "already_here":
                raise
            key = _new_key(replace=True)
    except HTTPException as exc:
        raise HTTPException(exc.status_code, _CREDIT_REFUSED.get(getattr(exc, "code", None)) or _CREDIT_REFUSED.get(exc.status_code, exc.detail))
    if not isinstance(key, str) or not key:
        raise HTTPException(502, "Primnox’s server sent no key. Try again in a minute.")
    models.save({"name": CREDIT_PROFILE, "base_url": _CREDIT_URL, "api_type": "openai", "kind": "cloud",
                 "model": _CREDIT_MODEL, "api_key": key})
    _keep_here(moved=False)
    models.activate(CREDIT_PROFILE)
    return beta_credit()


def credit_break() -> str:
    """What to say when the credits' key is turned down: they are on a break, and until when, or another PC has them now.
    That second one was said as a break that never ended, and Settings had no button to take them back."""
    has_one, until = _break()
    if not has_one:                         # all of it was called a break, which never ended
        try:
            has = _call("GET", "/credits").get("has") if has_one is False else None
        except HTTPException:
            has = None
        if has is None:
            return "Your AI credits didn’t work just now. Try again in a minute, or pick another model."
        if not has:
            return "This account has no AI credits any more. Pick another model, or ask for them again in Settings › Account."
        _keep_here(moved=True)              # so that Settings has its button
        return ("Your AI credits need setting up again on this PC: choose them again under your message, or in "
                "Settings › Account. You can also pick another model.")
    own = _own_key() if has_one and until is None else ""
    if own and _key_is_off(own):
        _keep_here(moved=True)
        return ("Your AI credits are being used on another PC now. To use them here instead, choose them again under your "
                "message, or in Settings › Account. You can also pick another model.")
    when = f" You can use them again {_when(until)}." if until else ""
    return f"Your AI credits are paused.{when} Until then, pick another model, or ask for more in Settings › Account."


def _when(ms: float) -> str:
    from datetime import datetime
    at, now = datetime.fromtimestamp(ms / 1000), datetime.now()
    if at.year >= 2900:                     # an admin paused them, until they say otherwise
        return "when the Primnox team turns them back on"
    clock = f"{at:%H:%M}"
    return f"at {clock}" if at.date() == now.date() else f"on {at.day} {at:%B}, {clock}"


@router.get("/web/beta/notice")
def beta_notice() -> dict:
    """Whether to say what is noted about replies on AI credits (reply_stats.py, BetaNotice.tsx). Kept on this PC: the server's
    own mark means that somebody agreed to have their chats on the web read, which nobody is asked here."""
    from . import reply_stats
    return {"show": reply_stats.to_tell()}


@router.post("/web/beta/notice")
def beta_notice_seen() -> dict:
    from . import reply_stats
    reply_stats.told()
    return {"ok": True}


@router.get("/web/admin/overview")
def admin_overview() -> dict:
    return _call("GET", "/admin/overview")


@router.get("/web/admin/people")
def admin_people() -> dict:
    return {"people": _call("GET", "/admin/people").get("people", [])}


@router.get("/web/admin/people/{email}")
def admin_person(email: str) -> dict:
    return _call("GET", _person(email))


@router.put("/web/admin/people/{email}")
def admin_set_role(email: str, payload: dict = Body(...)) -> dict:
    role = payload.get("role")
    _call("PUT", _person(email), {"role": role})
    return {"email": email.strip().lower(), "role": role}


@router.put("/web/admin/people/{email}/credit")
def admin_set_credit(email: str, payload: dict = Body(...)) -> dict:
    change: dict = {}
    if isinstance(payload.get("paused"), bool):
        change["paused"] = payload["paused"]
    if isinstance(payload.get("limits"), dict):
        change["limits"] = payload["limits"]
    _call("PUT", _person(email) + "/credit", change)
    return {"ok": True}


@router.post("/web/admin/people/{email}/fresh-key")
def admin_fresh_key(email: str) -> dict:
    _call("POST", _person(email) + "/fresh-key", {})
    return {"ok": True}


@router.get("/web/admin/people/{email}/chats")
def admin_chats(email: str) -> dict:
    # Sealed, as the server gives them: the dashboard opens them, here as on the web.
    return {"sealed": _call("GET", _person(email) + "/chats")}


@router.get("/web/admin/requests")
def admin_requests() -> dict:
    return {"requests": _call("GET", "/admin/requests").get("requests", [])}


@router.post("/web/admin/requests/{request_id}")
def admin_answer(request_id: str, payload: dict = Body(...)) -> dict:
    if not _SESSION.match(request_id):
        raise HTTPException(404, "That request isn’t there any more.")
    _call("POST", f"/admin/requests/{request_id}", {"approve": payload.get("approve") is True})
    return {"ok": True}


@router.get("/web/controls")
def controls_now() -> dict:
    """What the people who run Primnox say to everybody: a sentence to show, and which parts rest for now."""
    from . import controls
    return controls.now()


@router.get("/web/admin/trends")
def admin_trends(days: int = 30) -> dict:
    return _call("GET", f"/admin/trends?days={days if days in (7, 30, 90) else 30}")


@router.get("/web/admin/server")
def admin_server() -> dict:
    """How Primnox's server is: each time it started, its memory, and what went wrong in it. For admins and managers."""
    return _call("GET", "/admin/server")


@router.put("/web/admin/controls")
def admin_controls(body: dict = Body(...)) -> dict:
    """Show everybody a sentence, and let sync or AI credits rest. For admins."""
    said = _call("PUT", "/admin/controls", {"notice": body.get("notice"), "off": body.get("off")})
    from . import controls
    controls.ask()                              # seen here at once by whoever did it
    return said


@router.get("/web/admin/log")
def admin_log(request: Request) -> dict:
    before = request.query_params.get("before")
    path = "/admin/log" + (f"?before={int(before)}" if before and before.isdigit() else "")
    return {"log": _call("GET", path).get("log", [])}


@router.post("/web/admin/docs")
def admin_docs() -> dict:
    ticket = _call("POST", "/docs/ticket", {})
    path = ticket.get("path")
    if not isinstance(path, str) or not path.startswith("/docs/"):
        raise HTTPException(502, "Primnox’s server sent no way into the docs. Try again.")
    return {"url": f"{_server()}{path}"}


@router.post("/web/admin/invite")
def admin_invite(payload: dict = Body(...)) -> dict:
    email = str(payload.get("email") or "").strip().lower()
    role = payload.get("role")
    if not _EMAIL.match(email):
        raise HTTPException(400, "That doesn’t look like an email address.")
    _call("POST", "/admin/invite", {"email": email, "role": role})
    if payload.get("send_link") is False:
        return {"email": email, "role": role, "sent": False}
    try:
        send_sign_in_link(email)
    except supabase.AuthError as exc:
        # The role is given either way; only the email didn't go.
        # In the web's words (frontend/src/web/backend.ts).
        why = ("the sign-in email wasn’t sent: Primnox’s mail sender only allows a few emails an hour" if exc.code == "rate_limited"
               else "the sign-in email didn’t go")
        raise HTTPException(503, f"{email} has the role, but {why}. They can still make an account at "
                                 "tester.primnox.tech with this email.")
    return {"email": email, "role": role, "sent": True}


def send_sign_in_link(email: str) -> None:
    """Supabase's one-time sign-in link, as Primnox Web's invite sends it (signInWithOtp)."""
    supabase._post(f"/auth/v1/otp?redirect_to={quote(INVITE_RETURN, safe='')}",
                   {"email": email, "create_user": True, "data": {}})


# ── Settings › Account › Signed-in devices (web/server/src/devices.ts) ──────────────────────────────
# Every device signed in to this account, and signing one out. From a browser using this PC, "this
# device" is the PC: its own sign-in is the one these calls carry.
_SESSION = re.compile(r"^[0-9a-fA-F-]{36}$")


@router.get("/web/devices")
def devices() -> dict:
    return {"devices": _call("GET", "/account/devices").get("devices", [])}


@router.delete("/web/devices/{session_id}")
def device_sign_out(session_id: str) -> dict:
    if not _SESSION.match(session_id):
        raise HTTPException(400, "That isn’t a device of this account.")
    _call("DELETE", f"/account/devices/{session_id}")
    return {"ok": True}


# ── chats shared by a link (frontend/src/lib/shareChat.ts, shares.py) ────────
# The window seals the copy. Its key stays on this PC: what goes on is named, one by one.
@router.get("/web/shares")
def shares_now() -> dict:
    """The links that work now, each with its key if this PC made it."""
    return {"shares": shares.with_keys(_call("GET", "/shares").get("shares") or [])}


@router.post("/web/shares")
def share(body: dict = Body(...)) -> dict:
    """Keep a sealed copy of a chat for whoever has the link."""
    made = _call("POST", "/shares", {k: body.get(k) for k in ("id", "conversation_id", "body", "days")})
    shares.keep(str(body.get("id")), str(body.get("conversation_id")), body.get("key"), body.get("what"))
    return made


@router.put("/web/shares/{share_id}")
def share_renew(share_id: str, body: dict = Body(...)) -> dict:
    """Put a newer copy of the chat behind the same link."""
    said = _call("PUT", f"/shares/{_share(share_id)}", {"body": body.get("body")})
    shares.renewed(share_id, body.get("what"))
    return said


@router.delete("/web/shares/of/{conversation_id}")
def share_stop_of(conversation_id: str) -> dict:
    """Stop every link of one chat."""
    if not shares.CHAT.fullmatch(conversation_id):
        raise HTTPException(400, "That isn’t a chat.")
    said = _call("DELETE", f"/shares/of/{conversation_id}")
    shares.forget(conversation_id=conversation_id)
    return said


@router.delete("/web/shares/{share_id}")
def share_stop(share_id: str) -> dict:
    """Stop a link."""
    said = _call("DELETE", f"/shares/{_share(share_id)}")
    shares.forget(share_id)
    return said


def _share(share_id: str) -> str:
    if not shares.ID.fullmatch(share_id):
        raise HTTPException(400, "That isn’t a shared chat.")
    return share_id


@router.put("/web/admin/shares/{share_id}")
def admin_share(share_id: str, body: dict = Body(...)) -> dict:
    """A shared chat somebody reported: taken down, or left."""
    return _call("PUT", f"/admin/shares/{_share(share_id)}", {"down": body.get("down") is True})


@router.post("/web/devices/sign-out-others")
def devices_sign_out_others() -> dict:
    return {"signed_out": _call("POST", "/account/devices/sign-out-others", {}).get("signed_out", 0)}

