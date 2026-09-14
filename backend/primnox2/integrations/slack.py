"""Slack: channels and their messages, read-only.

A bot token reads the channels the bot has been added to. A user token reads
what the user can, and is also the only kind Slack lets search messages — so
`slack_search` is advertised only when the stored token is a user token.

Slack answers most failures with HTTP 200 and `"ok": false`, so every call
checks the body, not the status.
"""
from __future__ import annotations

from ..tools.registry import LOW, ToolContext, ToolSpec, register
from . import catalog, net, store
from .text import cap, when

API = "https://slack.com/api"
ID, NAME = "slack", "Slack"

_AUTH_ERRORS = {"invalid_auth", "not_authed", "account_inactive", "token_revoked", "token_expired"}
_users: dict[str, str] = {}


def _call(method: str, params: dict | None = None, *, token: str | None = None, record: bool = True) -> dict:
    token = store.get_secret(ID, "token") if token is None else token
    data = net.request(ID, NAME, "GET", f"{API}/{method}", headers={"Authorization": f"Bearer {token}"},
                       params=params, record=record).json()
    if not data.get("ok"):
        err = data.get("error", "unknown_error")
        if err in _AUTH_ERRORS:
            message = f"Slack rejected the saved token ({err}). Reconnect Slack in Settings › Integrations."
            if record:
                store.mark(ID, error=message)
            raise net.IntegrationError(message, auth=True)
        if err == "missing_scope":
            raise net.IntegrationError(f"The Slack token is missing a permission this needs "
                                       f"({data.get('needed', 'unknown scope')}). Add it to the Slack app and reinstall it.")
        if err == "not_in_channel":
            raise net.IntegrationError("The Primnox bot isn't in that channel. In Slack, open the channel and "
                                       "type /invite @Primnox (or whatever the app is called).")
        if err == "channel_not_found":
            raise net.IntegrationError("Slack doesn't know that channel, or the token can't see it.")
        raise net.IntegrationError(f"Slack said: {err}")
    return data


def _connect(fields: dict) -> tuple[str | None, dict]:
    token = fields["token"]
    if not token.startswith(("xoxb-", "xoxp-")):
        raise net.IntegrationError("That isn't a Slack token — a bot token starts with xoxb-, a user token with xoxp-.")
    who = _call("auth.test", token=token, record=False)
    store.set_secret(ID, "token", token)
    _users.clear()
    return f"{who.get('user')} in {who.get('team')}", {"user_token": token.startswith("xoxp-")}


def _test() -> str | None:
    who = _call("auth.test")
    return f"{who.get('user')} in {who.get('team')}"


catalog.register(catalog.Connector(
    id=ID, name=NAME, icon="slack.png", auth="token",
    description="Channels and messages.",
    reads="Messages in the Slack channels the token can see (with a user token, also message search). "
          "Read-only: Primnox can't post, react or change anything.",
    fields=[catalog.Field(key="token", label="Slack token", secret=True, placeholder="xoxb-… or xoxp-…",
                          help="A bot token reads channels the bot is in; a user token can also search.")],
    setup=[
        catalog.Step("Create a Slack app › From scratch, in your workspace.", "https://api.slack.com/apps?new_app=1"),
        catalog.Step("OAuth & Permissions › Scopes. Bot Token Scopes: channels:read, channels:history, groups:read, "
                     "groups:history, users:read. To search, also add User Token Scopes: search:read, channels:history, "
                     "channels:read, users:read."),
        catalog.Step("Install to Workspace, then copy the Bot User OAuth Token (xoxb-…) — or the User OAuth Token "
                     "(xoxp-…) for search — and paste it here."),
        catalog.Step("For a bot token, invite the bot to each channel it should read: /invite @your-app-name."),
    ],
    connect=_connect, test=_test,
    disconnect=lambda: (store.delete_secret(ID, "token"), _users.clear()),
))

_available = catalog.available(ID)


def _search_available() -> bool:
    row = store.get(ID)
    return bool(row and row["config"].get("user_token"))


def _guard(handler):
    def run(args: dict, ctx: ToolContext) -> dict:
        if not store.is_connected(ID):
            return catalog.not_connected(NAME, ID)
        try:
            return handler(args, ctx)
        except net.IntegrationError as exc:
            return catalog.failure(exc)
    return run


def _user(uid: str | None) -> str:
    if not uid:
        return "someone"
    if uid not in _users:
        try:
            profile = _call("users.info", {"user": uid}).get("user") or {}
            _users[uid] = (profile.get("profile") or {}).get("display_name") or profile.get("real_name") or profile.get("name") or uid
        except net.IntegrationError:
            _users[uid] = uid
    return _users[uid]


def _channel_id(name_or_id: str) -> str:
    value = name_or_id.strip().lstrip("#")
    if value[:1] in ("C", "G", "D") and value.upper() == value and len(value) >= 9:
        return value
    cursor = None
    while True:
        data = _call("conversations.list", {"types": "public_channel,private_channel", "limit": 1000,
                                            "exclude_archived": "true", **({"cursor": cursor} if cursor else {})})
        for ch in data.get("channels") or []:
            if ch.get("name") == value:
                return ch["id"]
        cursor = (data.get("response_metadata") or {}).get("next_cursor")
        if not cursor:
            raise net.IntegrationError(f"No channel called #{value} that this token can see.")


def _channels(args: dict, ctx: ToolContext) -> dict:
    limit = max(1, min(int(args.get("limit") or 100), 500))
    data = _call("conversations.list", {"types": "public_channel,private_channel", "limit": limit, "exclude_archived": "true"})
    rows = data.get("channels") or []
    lines = [f"- #{c['name']} [{c['id']}]{' · private' if c.get('is_private') else ''}"
             f"{' · member' if c.get('is_member') else ''} · {c.get('num_members', '?')} members"
             f"{' — ' + (c.get('purpose') or {}).get('value', '') if (c.get('purpose') or {}).get('value') else ''}"
             for c in rows]
    return {"status": "success", "summary": f"{len(rows)} channels", "output": "\n".join(lines) or "No channels visible."}


def _read(args: dict, ctx: ToolContext) -> dict:
    channel = _channel_id(str(args["channel"]))
    limit = max(1, min(int(args.get("limit") or 30), 200))
    data = _call("conversations.history", {"channel": channel, "limit": limit})
    messages = list(reversed(data.get("messages") or []))
    lines = []
    for m in messages:
        replies = f" ({m['reply_count']} replies, thread {m['ts']})" if m.get("reply_count") else ""
        lines.append(f"[{when(float(m['ts']))}] {_user(m.get('user')) if m.get('user') else m.get('username', 'app')}: "
                     f"{m.get('text', '')}{replies}")
    if args.get("thread"):
        thread = _call("conversations.replies", {"channel": channel, "ts": str(args["thread"]), "limit": 200})
        lines = [f"[{when(float(m['ts']))}] {_user(m.get('user'))}: {m.get('text', '')}"
                 for m in thread.get("messages") or []]
    return {"status": "success", "summary": f"{len(lines)} messages",
            "output": cap("\n".join(lines)) or "No messages in that channel."}


def _search(args: dict, ctx: ToolContext) -> dict:
    if not _search_available():
        return {"status": "error", "summary": "search needs a user token",
                "output": "Slack only allows message search with a user token (xoxp-…). This connection uses a bot "
                          "token; read a channel with slack_read instead, or ask the user to reconnect with a user token."}
    limit = max(1, min(int(args.get("limit") or 20), 50))
    data = _call("search.messages", {"query": str(args["query"]), "count": limit, "sort": "timestamp"})
    matches = (data.get("messages") or {}).get("matches") or []
    lines = [f"- #{(m.get('channel') or {}).get('name', '?')} [{when(float(m['ts']))}] {m.get('username', '')}: {m.get('text', '')}"
             for m in matches]
    return {"status": "success", "summary": f"{len(matches)} messages",
            "output": cap("\n".join(lines)) or f"No messages match {args['query']!r}."}


register(ToolSpec(
    name="slack_channels", group=ID, available=_available, danger=LOW, handler=_guard(_channels),
    description="List the Slack channels the connection can see.",
    parameters={"limit": {"type": "integer", "required": False}},
))
register(ToolSpec(
    name="slack_read", group=ID, available=_available, danger=LOW, handler=_guard(_read),
    description="Read recent messages in a Slack channel, oldest first, or one thread in it.",
    parameters={
        "channel": {"type": "string", "required": True, "description": "A channel name like #general, or its id."},
        "limit": {"type": "integer", "required": False},
        "thread": {"type": "string", "required": False, "description": "A thread id from a previous slack_read."},
    },
))
register(ToolSpec(
    name="slack_search", group=ID, available=_search_available, danger=LOW, handler=_guard(_search),
    description="Search Slack messages across channels.",
    parameters={
        "query": {"type": "string", "required": True, "description": "Slack search syntax, e.g. 'launch in:#eng from:@sam'."},
        "limit": {"type": "integer", "required": False},
    },
))
