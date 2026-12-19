"""/web/admin/* and /web/devices: Primnox Web's admin dashboard and signed-in devices, in the desktop app too.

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
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Body, HTTPException, Request

from . import identity, state, supabase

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


def _call(method: str, path: str, body: dict | None = None) -> dict:
    token = identity.access_token()
    if not token:
        raise HTTPException(401, "Sign in to your Primnox account on this PC first.")
    try:
        with httpx.Client(timeout=_TIMEOUT) as c:
            r = c.request(method, f"{_server()}{path}", json=body,
                          headers={"Authorization": f"Bearer {token}"})
    except httpx.HTTPError:
        raise HTTPException(503, "Primnox’s server didn’t answer. Check your connection, then try again.")
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        said = data.get("error") if isinstance(data, dict) else None
        # The server's refusals are sentences already ("Only admins and managers can see this.").
        raise HTTPException(r.status_code, said if isinstance(said, str) and " " in said
                            else "Primnox’s server didn’t take that. Try again.")
    return data if isinstance(data, dict) else {}


def _person(email: str) -> str:
    return f"/admin/people/{quote(email.strip().lower(), safe='')}"


@router.get("/web/admin/me")
def admin_me() -> dict:
    # Everyone asks this when the app opens: no account, no server, or no role all mean "not staff".
    try:
        role = _call("GET", "/admin/me").get("role")
    except HTTPException:
        role = None
    return {"role": role, "email": _my_email()}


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
        why = ("Primnox’s mail sender only allows a few emails an hour" if exc.code == "rate_limited"
               else "the email didn’t go")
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


@router.post("/web/devices/sign-out-others")
def devices_sign_out_others() -> dict:
    return {"signed_out": _call("POST", "/account/devices/sign-out-others", {}).get("signed_out", 0)}

