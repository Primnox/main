"""Google: Gmail, Drive and Calendar, read-only, through the user's own OAuth client.

Why the user's own client. A Google sign-in needs an OAuth client, and a
client that ships inside an app is shared by everyone who installs it — its
quota, its verification status and its revocation are everyone's problem.
Gmail read access is a "restricted" scope, which Google will only grant a
shared client after a paid security assessment. A client the user creates in
their own Cloud project is theirs: nobody else's traffic, nobody else's
suspension, and nothing to assess, because it only ever signs in its owner.

The flow is the installed-app one Google documents for desktop software: the
browser signs in, Google redirects to this backend on 127.0.0.1 with a code,
and the code is exchanged using a PKCE verifier that never left this process.
The refresh token goes to the OS keyring; access tokens live in memory and
are refreshed a minute before they expire.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
import threading
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

import httpx

from ..chat import ephemeral
from ..tools.registry import LOW, ToolContext, ToolSpec, register
from . import catalog, net, store
from .text import cap, html_to_text, when

ID, NAME = "google", "Google"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"

GMAIL = "https://www.googleapis.com/auth/gmail.readonly"
DRIVE = "https://www.googleapis.com/auth/drive.readonly"
CALENDAR = "https://www.googleapis.com/auth/calendar.readonly"
SCOPES = ["openid", "email", GMAIL, DRIVE, CALENDAR]

PENDING_TTL_S = 15 * 60
_pending: dict[str, dict] = {}
_access: dict = {}
_lock = threading.Lock()


# ── sign-in ──────────────────────────────────────────────────────────────────
def begin(client_id: str, client_secret: str, redirect_uri: str) -> str:
    """Start a sign-in and return the Google URL to open."""
    client_id, client_secret = client_id.strip(), client_secret.strip()
    if not client_id.endswith(".apps.googleusercontent.com"):
        raise net.IntegrationError("That doesn't look like a Google OAuth client ID — it ends in "
                                   ".apps.googleusercontent.com.")
    if not client_secret:
        raise net.IntegrationError("The client secret is required.")
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    state = secrets.token_urlsafe(24)
    now = time.time()
    with _lock:
        for key in [k for k, v in _pending.items() if now - v["created"] > PENDING_TTL_S]:
            _pending.pop(key, None)
        _pending[state] = {"verifier": verifier, "client_id": client_id, "client_secret": client_secret,
                           "redirect_uri": redirect_uri, "created": now}
    return AUTH_URL + "?" + urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code",
        "scope": " ".join(SCOPES), "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent",
        "include_granted_scopes": "true",
    })


def _token_call(data: dict) -> dict:
    try:
        resp = httpx.post(TOKEN_URL, data=data, timeout=net.TIMEOUT_S, headers={"User-Agent": net.USER_AGENT})
    except httpx.HTTPError as exc:
        raise net.IntegrationError(f"Couldn't reach Google ({type(exc).__name__}).") from exc
    body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
    if resp.status_code >= 400:
        code = body.get("error", "")
        if code == "invalid_grant":
            raise net.IntegrationError("Google says the sign-in has expired or was revoked. Reconnect Google in "
                                       "Settings › Integrations.", auth=True)
        if code in ("invalid_client", "unauthorized_client"):
            raise net.IntegrationError("Google rejected the OAuth client ID or secret. Check both were copied "
                                       "from a Desktop app client.", auth=True)
        raise net.IntegrationError(f"Google refused the sign-in: {body.get('error_description') or code or resp.status_code}")
    return body


def complete(state: str, code: str) -> str:
    """Finish a sign-in from Google's redirect. Returns the account's email."""
    with _lock:
        pending = _pending.pop(state, None)
    if pending is None or time.time() - pending["created"] > PENDING_TTL_S:
        raise net.IntegrationError("This sign-in link has expired or was already used. Start again from Settings.")
    tokens = _token_call({
        "code": code, "client_id": pending["client_id"], "client_secret": pending["client_secret"],
        "redirect_uri": pending["redirect_uri"], "grant_type": "authorization_code",
        "code_verifier": pending["verifier"],
    })
    refresh = tokens.get("refresh_token")
    if not refresh:
        raise net.IntegrationError("Google didn't return a long-lived sign-in. Remove Primnox from "
                                   "myaccount.google.com › Security › Third-party access and try again.")
    granted = (tokens.get("scope") or "").split()
    info = net.request(ID, NAME, "GET", USERINFO_URL,
                       headers={"Authorization": f"Bearer {tokens['access_token']}"}, record=False).json()
    store.set_secret(ID, "refresh_token", refresh)
    store.set_secret(ID, "client_secret", pending["client_secret"])
    with _lock:
        _access.update(token=tokens["access_token"], expires=time.time() + int(tokens.get("expires_in", 3600)))
    store.save(ID, account=info.get("email"), config={"client_id": pending["client_id"], "scopes": granted})
    return info.get("email") or "your Google account"


def access_token() -> str:
    with _lock:
        if _access.get("token") and _access.get("expires", 0) - 60 > time.time():
            return _access["token"]
    row = store.get(ID)
    refresh = store.get_secret(ID, "refresh_token")
    secret = store.get_secret(ID, "client_secret")
    if row is None or not refresh:
        raise net.IntegrationError("Google isn't connected, or its sign-in is missing from the keyring. Reconnect "
                                   "Google in Settings › Integrations.", auth=True)
    try:
        tokens = _token_call({"client_id": row["config"].get("client_id"), "client_secret": secret,
                              "refresh_token": refresh, "grant_type": "refresh_token"})
    except net.IntegrationError as exc:
        if exc.auth:
            store.mark(ID, error=str(exc))
        raise
    with _lock:
        _access.update(token=tokens["access_token"], expires=time.time() + int(tokens.get("expires_in", 3600)))
        return _access["token"]


def _disconnect() -> None:
    refresh = store.get_secret(ID, "refresh_token")
    if refresh:
        try:          # best effort: a revoke that fails still leaves nothing stored here
            httpx.post(REVOKE_URL, data={"token": refresh}, timeout=10)
        except httpx.HTTPError:
            pass
    store.delete_secret(ID, "refresh_token")
    store.delete_secret(ID, "client_secret")
    with _lock:
        _access.clear()


def _test() -> str | None:
    token = access_token()
    return net.request(ID, NAME, "GET", USERINFO_URL, headers={"Authorization": f"Bearer {token}"}).json().get("email")


def _connect(fields: dict) -> tuple[str | None, dict]:
    raise net.IntegrationError("Google connects by signing in — use Sign in with Google.")


catalog.register(catalog.Connector(
    id=ID, name=NAME, icon="google.png", auth="oauth",
    description="Gmail, Google Drive and Google Calendar.",
    reads="Email in Gmail (search and read), files in Google Drive (search and read, including Docs, Sheets and "
          "Slides), and events on your Google calendars. Read-only: Primnox can't send, delete, edit or share.",
    fields=[
        catalog.Field(key="client_id", label="Client ID", placeholder="…apps.googleusercontent.com"),
        catalog.Field(key="client_secret", label="Client secret", secret=True, placeholder="GOCSPX-…"),
    ],
    setup=[
        catalog.Step("In Google Cloud Console, create a project (any name).", "https://console.cloud.google.com/projectcreate"),
        catalog.Step("Enable the Gmail API for that project.", "https://console.cloud.google.com/apis/library/gmail.googleapis.com"),
        catalog.Step("Enable the Google Drive API.", "https://console.cloud.google.com/apis/library/drive.googleapis.com"),
        catalog.Step("Enable the Google Calendar API.", "https://console.cloud.google.com/apis/library/calendar-json.googleapis.com"),
        catalog.Step("Open Google Auth Platform › Get started: app name Primnox, your email, Audience External. Then "
                     "Audience › Test users › add your own Google account.", "https://console.cloud.google.com/auth/overview"),
        catalog.Step("Clients › Create client › Application type Desktop app › Create. Copy the Client ID and "
                     "Client secret into the fields here.", "https://console.cloud.google.com/auth/clients/create"),
    ],
    note="While the app's audience is set to Testing, Google ends the sign-in after 7 days. To stay connected, "
         "use Audience › Publish app; Google then shows an \"unverified app\" warning on sign-in, which is expected "
         "for a client only you use.",
    connect=_connect, test=_test, disconnect=_disconnect,
))

_available = catalog.available(ID)


# ── API plumbing ─────────────────────────────────────────────────────────────
def _has_scope(scope: str) -> bool:
    row = store.get(ID)
    granted = (row or {}).get("config", {}).get("scopes")
    return granted is None or scope in granted


def _api(label: str, method: str, url: str, **kwargs):
    headers = {"Authorization": f"Bearer {access_token()}", **kwargs.pop("headers", {})}
    return net.request(ID, label, method, url, headers=headers, **kwargs)


def _guard(scope: str, product: str, handler):
    def run(args: dict, ctx: ToolContext) -> dict:
        if not store.is_connected(ID):
            return catalog.not_connected(f"Google ({product})", ID)
        if not _has_scope(scope):
            return {"status": "error", "summary": f"{product} access wasn't granted",
                    "output": f"Google is connected, but {product} access was left unticked at sign-in. The user "
                              f"can reconnect Google and allow it."}
        try:
            return handler(args, ctx)
        except net.IntegrationError as exc:
            return catalog.failure(exc)
    return run


# ── Gmail ────────────────────────────────────────────────────────────────────
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"


def _headers_of(msg: dict) -> dict:
    return {h["name"].lower(): h["value"] for h in (msg.get("payload") or {}).get("headers") or []}


def _gmail_search(args: dict, ctx: ToolContext) -> dict:
    query = str(args.get("query") or "")
    limit = max(1, min(int(args.get("limit") or 10), 25))
    listing = _api("Gmail", "GET", f"{GMAIL_API}/messages", params={"q": query, "maxResults": limit}).json()
    ids = [m["id"] for m in listing.get("messages") or []]
    lines = []
    for mid in ids:
        msg = _api("Gmail", "GET", f"{GMAIL_API}/messages/{mid}",
                   params={"format": "metadata", "metadataHeaders": ["From", "Subject", "Date"]}).json()
        h = _headers_of(msg)
        unread = " · unread" if "UNREAD" in (msg.get("labelIds") or []) else ""
        lines.append(f"- [{mid}] {when(int(msg.get('internalDate', 0)))} · {h.get('from', '')}{unread}\n"
                     f"  {h.get('subject') or '(no subject)'}\n  {msg.get('snippet', '')}")
    return {"status": "success", "summary": f"{len(ids)} emails",
            "output": "\n".join(lines) if lines else f"No emails match {query!r}."}


def _walk_parts(part: dict, found: dict) -> None:
    mime = part.get("mimeType", "")
    data = (part.get("body") or {}).get("data")
    if part.get("filename"):
        found["attachments"].append(f"{part['filename']} ({(part.get('body') or {}).get('size', 0):,} bytes)")
    elif data and mime in ("text/plain", "text/html") and mime not in found:
        found[mime] = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
    for child in part.get("parts") or []:
        _walk_parts(child, found)


def _gmail_read(args: dict, ctx: ToolContext) -> dict:
    mid = str(args["message_id"]).strip("[] ")
    msg = _api("Gmail", "GET", f"{GMAIL_API}/messages/{mid}", params={"format": "full"}).json()
    h = _headers_of(msg)
    found: dict = {"attachments": []}
    _walk_parts(msg.get("payload") or {}, found)
    body = found.get("text/plain")
    if not body and found.get("text/html"):
        body = html_to_text(found["text/html"], markdown=False)[1]
    parts = [f"Subject: {h.get('subject') or '(no subject)'}", f"From: {h.get('from', '')}",
             f"To: {h.get('to', '')}"]
    if h.get("cc"):
        parts.append(f"Cc: {h['cc']}")
    parts.append(f"Date: {when(int(msg.get('internalDate', 0)))}")
    if found["attachments"]:
        parts.append("Attachments: " + ", ".join(found["attachments"]))
    parts += ["", body or msg.get("snippet") or "(empty message)"]
    return {"status": "success", "summary": h.get("subject") or "email", "output": cap("\n".join(parts))}


register(ToolSpec(
    name="gmail_search", group=ID, available=_available, danger=LOW,
    handler=_guard(GMAIL, "Gmail", _gmail_search),
    description="Search the user's Gmail. Returns sender, date, subject, a snippet and an id per email.",
    parameters={
        "query": {"type": "string", "required": True,
                  "description": "Gmail search syntax, e.g. 'from:alice newer_than:7d', 'is:unread', 'invoice'."},
        "limit": {"type": "integer", "required": False},
    },
))
register(ToolSpec(
    name="gmail_read", group=ID, available=_available, danger=LOW,
    handler=_guard(GMAIL, "Gmail", _gmail_read),
    description="Read one email in full, by the id gmail_search returned.",
    parameters={"message_id": {"type": "string", "required": True, "description": "An id from gmail_search."}},
))


# ── Drive ────────────────────────────────────────────────────────────────────
DRIVE_API = "https://www.googleapis.com/drive/v3/files"
_EXPORT = {
    "application/vnd.google-apps.document": "text/plain",
    "application/vnd.google-apps.spreadsheet": "text/csv",
    "application/vnd.google-apps.presentation": "text/plain",
}
MAX_DOWNLOAD_BYTES = 25 * 1024 * 1024


def _drive_search(args: dict, ctx: ToolContext) -> dict:
    query = str(args.get("query") or "").replace("\\", "\\\\").replace("'", "\\'")
    limit = max(1, min(int(args.get("limit") or 10), 30))
    q = "trashed = false"
    if query:
        q = f"(name contains '{query}' or fullText contains '{query}') and {q}"
    data = _api("Google Drive", "GET", DRIVE_API, params={
        "q": q, "pageSize": limit, "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
        "fields": "files(id,name,mimeType,modifiedTime,size,owners(displayName))",
    }).json()
    files = data.get("files") or []
    lines = [f"- [{f['id']}] {f['name']} · {f['mimeType'].replace('application/vnd.google-apps.', 'Google ')} · "
             f"modified {when(f.get('modifiedTime'))}" for f in files]
    return {"status": "success", "summary": f"{len(files)} files",
            "output": "\n".join(lines) if lines else f"No Drive files match {query!r}."}


def _drive_read(args: dict, ctx: ToolContext) -> dict:
    fid = str(args["file_id"]).strip("[] ")
    meta = _api("Google Drive", "GET", f"{DRIVE_API}/{fid}",
                params={"fields": "id,name,mimeType,size,modifiedTime", "supportsAllDrives": "true"}).json()
    mime, name = meta.get("mimeType", ""), meta.get("name", fid)
    if mime in _EXPORT:
        text = _api("Google Drive", "GET", f"{DRIVE_API}/{fid}/export", params={"mimeType": _EXPORT[mime]}).text
        return {"status": "success", "summary": name, "output": cap(f"{name} (modified {when(meta.get('modifiedTime'))})\n\n{text}")}
    if mime.startswith("application/vnd.google-apps."):
        return {"status": "error", "summary": "can't be read as text",
                "output": f"{name} is a {mime.rsplit('.', 1)[-1]}, which has no text form to read."}
    if int(meta.get("size") or 0) > MAX_DOWNLOAD_BYTES:
        return {"status": "error", "summary": "too large",
                "output": f"{name} is {int(meta['size']) / 1e6:.0f} MB, over the {MAX_DOWNLOAD_BYTES // 1_000_000} MB limit for reading."}
    data = _api("Google Drive", "GET", f"{DRIVE_API}/{fid}", params={"alt": "media", "supportsAllDrives": "true"}).content
    if mime.startswith("text/") or mime in ("application/json", "application/xml"):
        return {"status": "success", "summary": name, "output": cap(data.decode("utf-8", "replace"))}
    from ..assets import service as assets

    if ephemeral.is_incognito(ctx.conversation_id):
        text = assets.text_without_keeping(data, name)
        if not text:
            return {"status": "error", "summary": "not in an incognito chat",
                    "output": f"{name} can only be read once it is saved, and an incognito chat keeps no files. "
                              "Ask for it in an ordinary chat."}
        return {"status": "success", "summary": name,
                "output": cap(f"{name}, read and not saved: an incognito chat keeps no files.\n\n{text}")}
    asset = assets.ingest_bytes(data, name, source="tool_output", conversation_id=ctx.conversation_id, turn_id=ctx.turn_id)
    return {"status": "success", "summary": f"{name} saved as a file",
            "output": f"{name} was downloaded from Drive and saved as asset {asset['id']}. Its text is extracted in the "
                      f"background — read it with read_asset and that id."}


register(ToolSpec(
    name="drive_search", group=ID, available=_available, danger=LOW,
    handler=_guard(DRIVE, "Google Drive", _drive_search),
    description="Search the user's Google Drive by file name and content. Returns name, type, date and an id.",
    parameters={
        "query": {"type": "string", "required": True, "description": "Words in the file's name or text."},
        "limit": {"type": "integer", "required": False},
    },
))
register(ToolSpec(
    name="drive_read", group=ID, available=_available, danger=LOW,
    handler=_guard(DRIVE, "Google Drive", _drive_read),
    description="Read a Google Drive file by the id drive_search returned: Docs, Sheets and Slides as text, other "
                "files saved into Primnox to read.",
    parameters={"file_id": {"type": "string", "required": True, "description": "An id from drive_search."}},
))


# ── Calendar (read by agenda/, not a tool of its own) ────────────────────────
CALENDAR_API = "https://www.googleapis.com/calendar/v3"


def calendar_ready() -> bool:
    return store.is_connected(ID) and _has_scope(CALENDAR)


def calendar_events(start: datetime, end: datetime, query: str | None = None, limit: int = 250) -> list[dict]:
    """Events from every calendar the user has selected in Google Calendar."""
    calendars = _api("Google Calendar", "GET", f"{CALENDAR_API}/users/me/calendarList",
                     params={"minAccessRole": "reader"}).json().get("items") or []
    events: list[dict] = []
    for cal in calendars:
        if not cal.get("selected") and not cal.get("primary"):
            continue
        params = {"timeMin": start.isoformat(), "timeMax": end.isoformat(), "singleEvents": "true",
                  "orderBy": "startTime", "maxResults": min(limit, 250)}
        if query:
            params["q"] = query
        items = _api("Google Calendar", "GET", f"{CALENDAR_API}/calendars/{cal['id']}/events", params=params).json().get("items") or []
        for ev in items:
            if ev.get("status") == "cancelled":
                continue
            s, e = ev.get("start") or {}, ev.get("end") or {}
            all_day = "date" in s and "dateTime" not in s
            end_value = e.get("dateTime") or e.get("date")
            if all_day and e.get("date"):
                end_value = (date.fromisoformat(e["date"]) - timedelta(days=1)).isoformat()
            events.append({
                "id": f"google:{ev['id']}", "source": "google", "calendar": cal.get("summaryOverride") or cal.get("summary"),
                "color": cal.get("backgroundColor"), "title": ev.get("summary") or "(no title)",
                "start": s.get("dateTime") or s.get("date"), "end": end_value,
                "all_day": all_day, "location": ev.get("location"),
                "notes": ev.get("description"), "url": ev.get("htmlLink"),
            })
    return events
