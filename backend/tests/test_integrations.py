"""Connected services, the web tools, and the calendar.

Every remote service is replaced by an httpx MockTransport answering with the
shapes the real APIs return, and the OS keyring by a dict — so these run
offline, touch nobody's accounts, and still exercise the real request
plumbing: headers, status translation, pagination and the SSRF guard.
"""
from __future__ import annotations

import base64
import json
import time
from datetime import datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from primnox2.agenda import service as agenda
from primnox2.app import app
from primnox2.integrations import catalog, github, google, net, notion, slack, store, web
from primnox2.storage import db
from primnox2.tools import registry, runtime
from primnox2.tools.registry import ToolContext


# ── fixtures ─────────────────────────────────────────────────────────────────
class FakeKeyring:
    def __init__(self):
        self.values: dict[tuple[str, str], str] = {}

    def set_password(self, service, user, value):
        self.values[(service, user)] = value

    def get_password(self, service, user):
        return self.values.get((service, user))

    def delete_password(self, service, user):
        self.values.pop((service, user), None)


@pytest.fixture
def keyring(monkeypatch):
    fake = FakeKeyring()
    monkeypatch.setattr(store, "_keyring", lambda: fake)
    return fake


@pytest.fixture(autouse=True)
def clean():
    def wipe():
        with db.tx() as c:
            c.execute("DELETE FROM integrations")
            c.execute("DELETE FROM calendar_events")
            c.execute("DELETE FROM settings WHERE key LIKE 'integrations.%'")
        google._access.clear()
        google._pending.clear()
        slack._users.clear()
    wipe()
    yield
    wipe()


class Routes:
    """A tiny router for MockTransport: (method, url-prefix) → handler."""

    def __init__(self):
        self.handlers: list[tuple[str, str, object]] = []
        self.calls: list[httpx.Request] = []

    def add(self, method: str, prefix: str, handler):
        self.handlers.append((method, prefix, handler))

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        url = str(request.url)
        for method, prefix, handler in sorted(self.handlers, key=lambda h: -len(h[1])):
            if request.method == method and url.startswith(prefix):
                result = handler(request) if callable(handler) else handler
                if isinstance(result, httpx.Response):
                    return result
                return httpx.Response(200, json=result)
        return httpx.Response(599, json={"message": f"unrouted {request.method} {url}"})


@pytest.fixture
def http(monkeypatch):
    routes = Routes()
    transport = httpx.MockTransport(routes)
    real_client = httpx.Client

    def client(*args, **kwargs):
        kwargs["transport"] = transport
        return real_client(*args, **kwargs)

    monkeypatch.setattr(httpx, "Client", client)
    monkeypatch.setattr(httpx, "post", lambda url, **kw: client().post(url, **kw))
    return routes


CTX = ToolContext(conversation_id=None, turn_id=None)


def advertised() -> str:
    return registry.describe_for_prompt()


# ── catalogue and availability ───────────────────────────────────────────────
def test_catalogue_lists_every_service_read_only():
    ids = {i["id"] for i in catalog.list_all()}
    assert ids == {"github", "google", "notion", "reddit", "slack", "web"}
    for item in catalog.list_all():
        assert item["setup"], f"{item['id']} has no setup steps"
        # Every account-backed service says, before connecting, that it cannot write.
        if item["id"] != "web":
            assert "read-only" in item["reads"].lower()


def test_disconnected_service_tools_are_not_advertised_but_explain_themselves(keyring):
    prompt = advertised()
    for name in ("github_search", "gmail_search", "notion_search", "slack_read"):
        assert f'name="{name}"' not in prompt
    result = runtime.execute("gmail_search", {"query": "invoice"}, CTX)
    assert result["status"] == "error"
    assert "Settings" in result["output"] and "not connected" in result["output"]


def test_web_tools_on_by_default_and_off_with_one_switch():
    assert 'name="web_search"' in advertised()
    catalog.disconnect("web")
    assert 'name="web_search"' not in advertised()
    assert runtime.execute("fetch_url", {"url": "https://example.com"}, CTX)["summary"] == "web access is off"
    catalog.connect("web", {})
    assert 'name="fetch_url"' in advertised()


# ── GitHub ───────────────────────────────────────────────────────────────────
def test_github_token_is_verified_before_anything_is_stored(keyring, http):
    http.add("GET", f"{github.API}/user", httpx.Response(401, json={"message": "Bad credentials"}))
    with pytest.raises(net.IntegrationError, match="rejected"):
        catalog.connect("github", {"token": "github_pat_bad"})
    assert store.get("github") is None
    assert not keyring.values


def test_github_connect_search_and_read_issue(keyring, http):
    http.add("GET", f"{github.API}/user", {"login": "octocat"})
    item = catalog.connect("github", {"token": "github_pat_good"})
    assert item["connected"] and item["account"] == "octocat"
    assert keyring.values[("primnox2", "integration:github:token")] == "github_pat_good"
    assert 'name="github_issue"' in advertised()

    http.add("GET", f"{github.API}/search/issues", {"total_count": 1, "items": [{
        "number": 7, "title": "Crash on start", "state": "open", "pull_request": {},
        "repository_url": f"{github.API}/repos/acme/app", "updated_at": "2026-09-01T10:00:00Z"}]})
    found = runtime.execute("github_search", {"query": "crash", "kind": "issues"}, CTX)
    assert found["status"] == "success" and "acme/app#7 (PR, open) Crash on start" in found["output"]
    assert http.calls[-1].headers["authorization"] == "Bearer github_pat_good"

    http.add("GET", f"{github.API}/repos/acme/app/issues/7/comments", [{"user": {"login": "sam"},
             "created_at": "2026-09-02T09:00:00Z", "body": "Repro attached"}])
    http.add("GET", f"{github.API}/repos/acme/app/issues/7", {"title": "Crash on start", "state": "open",
             "user": {"login": "lee"}, "created_at": "2026-09-01T10:00:00Z", "comments": 1, "labels": [{"name": "bug"}],
             "body": "It crashes.", "pull_request": {"url": "x"}})
    http.add("GET", f"{github.API}/repos/acme/app/pulls/7/files", [{"status": "modified", "filename": "main.rs",
             "additions": 3, "deletions": 1}])
    http.add("GET", f"{github.API}/repos/acme/app/pulls/7", {"head": {"ref": "fix"}, "base": {"ref": "main"},
             "merged": False, "mergeable_state": "clean", "additions": 3, "deletions": 1, "changed_files": 1})
    read = runtime.execute("github_issue", {"repo": "acme/app", "number": 7}, CTX)
    out = read["output"]
    assert "Pull request · open" in out and "Labels: bug" in out
    assert "modified: main.rs (+3 −1)" in out and "Repro attached" in out


def test_github_without_token_reads_public_but_refuses_code_search(keyring, http):
    http.add("GET", f"{github.API}/rate_limit", {"resources": {}})
    item = catalog.connect("github", {})
    assert item["connected"] and item["config"] == {"token": False}
    result = runtime.execute("github_search", {"query": "fn main", "kind": "code"}, CTX)
    assert result["status"] == "error" and "token" in result["output"]


def test_a_token_rejected_mid_turn_shows_up_in_settings(keyring, http):
    http.add("GET", f"{github.API}/user", {"login": "octocat"})
    catalog.connect("github", {"token": "t"})
    http.handlers.clear()
    http.add("GET", f"{github.API}/repos/acme/app", httpx.Response(401, json={"message": "Bad credentials"}))
    result = runtime.execute("github_repo", {"repo": "acme/app"}, CTX)
    assert result["status"] == "error"
    row = store.get("github")
    assert row["status"] == "error" and "rejected" in row["error"]


def test_github_repo_path_reads_file_contents(keyring, http):
    http.add("GET", f"{github.API}/rate_limit", {})
    catalog.connect("github", {})
    http.add("GET", f"{github.API}/repos/acme/app/contents/src/lib.rs",
             {"encoding": "base64", "size": 12, "content": base64.b64encode(b"pub fn a() {}").decode()})
    result = runtime.execute("github_repo", {"repo": "https://github.com/acme/app", "path": "src/lib.rs"}, CTX)
    assert result["output"] == "pub fn a() {}"


# ── the web ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("url", [
    "http://127.0.0.1:4109/memories", "http://localhost:4109/settings", "http://10.0.0.5/", "http://[::1]/",
    "http://169.254.169.254/latest/meta-data", "file:///C:/Windows/win.ini",
])
def test_fetch_url_refuses_anything_not_on_the_public_internet(url):
    result = runtime.execute("fetch_url", {"url": url}, CTX)
    assert result["status"] == "error"
    # A file: address is read as the user's own file, under the folder rules.
    assert any(why in result["output"] for why in ("not allowed", "Only http", "outside the folders"))


def test_fetch_url_refuses_a_redirect_back_inside(http):
    http.add("GET", "http://8.8.8.8/", httpx.Response(302, headers={"location": "http://127.0.0.1:4109/memories"}))
    result = runtime.execute("fetch_url", {"url": "http://8.8.8.8/start"}, CTX)
    assert result["status"] == "error" and "not allowed" in result["output"]
    assert all("127.0.0.1" not in str(c.url) for c in http.calls)


def test_fetch_url_reads_the_article_not_the_chrome(http):
    page = ("<html><head><title>Release notes</title><script>track()</script></head><body>"
            "<nav>Home · About</nav><article><h1>Version 2</h1><p>Adds <b>calendars</b>.</p>"
            "<ul><li>One</li><li>Two</li></ul></article><footer>© 2026</footer></body></html>")
    http.add("GET", "http://8.8.8.8/", httpx.Response(200, stream=httpx.ByteStream(page.encode()),
                                                     headers={"content-type": "text/html; charset=utf-8"}))
    result = runtime.execute("fetch_url", {"url": "http://8.8.8.8/notes"}, CTX)
    out = result["output"]
    assert result["status"] == "success" and result["links"][0]["title"] == "Release notes"
    assert "# Version 2" in out and "**calendars**" in out and "* One" in out
    assert "track()" not in out and "Home · About" not in out and "© 2026" not in out


def test_web_search_formats_results(monkeypatch):
    monkeypatch.setattr(web, "_search_results", lambda q, n: [
        {"title": "FastAPI", "url": "https://fastapi.tiangolo.com", "snippet": "Modern framework"}])
    result = runtime.execute("web_search", {"query": "fastapi"}, CTX)
    assert "1. FastAPI\n   https://fastapi.tiangolo.com" in result["output"]
    assert result["links"] == [{"title": "FastAPI", "url": "https://fastapi.tiangolo.com", "snippet": "Modern framework"}]


# ── Slack ────────────────────────────────────────────────────────────────────
def test_slack_bot_token_reads_channels_but_cannot_search(keyring, http):
    http.add("GET", f"{slack.API}/auth.test", {"ok": True, "user": "primnox", "team": "Acme"})
    item = catalog.connect("slack", {"token": "xoxb-1"})
    assert item["account"] == "primnox in Acme"
    assert 'name="slack_read"' in advertised() and 'name="slack_search"' not in advertised()

    http.add("GET", f"{slack.API}/conversations.list", {"ok": True, "channels": [{"id": "C0123456789", "name": "eng"}]})
    http.add("GET", f"{slack.API}/conversations.history", {"ok": True, "messages": [
        {"ts": "1757840000.000200", "user": "U1", "text": "shipped", "reply_count": 2},
        {"ts": "1757830000.000100", "user": "U1", "text": "shipping today"}]})
    http.add("GET", f"{slack.API}/users.info", {"ok": True, "user": {"profile": {"display_name": "sam"}}})
    out = runtime.execute("slack_read", {"channel": "#eng"}, CTX)["output"].splitlines()
    assert out[0].endswith("sam: shipping today") and "sam: shipped (2 replies" in out[1]


def test_slack_user_token_enables_search_and_revocation_is_recorded(keyring, http):
    http.add("GET", f"{slack.API}/auth.test", {"ok": True, "user": "me", "team": "Acme"})
    catalog.connect("slack", {"token": "xoxp-1"})
    assert 'name="slack_search"' in advertised()
    http.handlers.clear()
    http.add("GET", f"{slack.API}/search.messages", {"ok": False, "error": "token_revoked"})
    result = runtime.execute("slack_search", {"query": "launch"}, CTX)
    assert result["status"] == "error"
    assert store.get("slack")["status"] == "error"


def test_slack_rejects_something_that_is_not_a_token(keyring):
    with pytest.raises(net.IntegrationError, match="xoxb-"):
        catalog.connect("slack", {"token": "hunter2"})


# ── Notion ───────────────────────────────────────────────────────────────────
def test_notion_empty_search_explains_sharing(keyring, http):
    http.add("GET", f"{notion.API}/users/me", {"bot": {"workspace_name": "Acme HQ"}})
    assert catalog.connect("notion", {"token": "ntn_1"})["account"] == "Acme HQ"
    http.add("POST", f"{notion.API}/search", {"results": []})
    out = runtime.execute("notion_search", {"query": "roadmap"}, CTX)["output"]
    assert "shared with the Primnox integration" in out


def test_notion_reads_page_blocks_from_a_url(keyring, http):
    http.add("GET", f"{notion.API}/users/me", {"name": "bot"})
    catalog.connect("notion", {"token": "ntn_1"})
    pid = "0123456789abcdef0123456789abcdef"
    http.add("GET", f"{notion.API}/pages/{pid}", {"object": "page", "url": "https://notion.so/x", "properties": {
        "Name": {"type": "title", "title": [{"plain_text": "Roadmap"}]},
        "Status": {"type": "status", "status": {"name": "Active"}}}})
    http.add("GET", f"{notion.API}/blocks/{pid}/children", {"has_more": False, "results": [
        {"id": "b1", "type": "heading_2", "heading_2": {"rich_text": [{"plain_text": "Q4"}]}},
        {"id": "b2", "type": "to_do", "to_do": {"checked": True, "rich_text": [{"plain_text": "Calendar"}]}}]})
    out = runtime.execute("notion_read", {"page_id": f"https://www.notion.so/Roadmap-{pid}?pvs=4"}, CTX)["output"]
    assert out.startswith("Roadmap") and "Status: Active" in out and "## Q4" in out and "- [x] Calendar" in out


# ── Google ───────────────────────────────────────────────────────────────────
CLIENT_ID = "123-abc.apps.googleusercontent.com"


def _sign_in(http, scope: str = " ".join(google.SCOPES)) -> str:
    url = google.begin(CLIENT_ID, "GOCSPX-secret", "http://127.0.0.1:4109/integrations/google/callback")
    state = dict(p.split("=", 1) for p in url.split("?", 1)[1].split("&"))["state"]
    http.add("POST", google.TOKEN_URL, {"access_token": "at-1", "refresh_token": "rt-1", "expires_in": 3600, "scope": scope})
    http.add("GET", google.USERINFO_URL, {"email": "me@example.com"})
    return state


def test_google_sign_in_uses_pkce_and_stores_the_refresh_token_in_the_keyring(keyring, http):
    url = google.begin(CLIENT_ID, "GOCSPX-secret", "http://127.0.0.1:4109/integrations/google/callback")
    assert "code_challenge_method=S256" in url and "access_type=offline" in url and "gmail.readonly" in url
    google._pending.clear()

    state = _sign_in(http)
    assert google.complete(state, "code-1") == "me@example.com"
    token_request = next(c for c in http.calls if str(c.url) == google.TOKEN_URL)
    assert b"code_verifier=" in token_request.content
    assert keyring.values[("primnox2", "integration:google:refresh_token")] == "rt-1"
    row = store.get("google")
    assert row["account"] == "me@example.com" and "rt-1" not in json.dumps(row)
    with pytest.raises(net.IntegrationError, match="expired or was already used"):
        google.complete(state, "code-1")


def test_google_refreshes_an_expired_access_token_and_records_revocation(keyring, http):
    google.complete(_sign_in(http), "code")
    google._access["expires"] = time.time() - 10
    http.handlers.clear()
    http.add("POST", google.TOKEN_URL, httpx.Response(400, json={"error": "invalid_grant"}))
    result = runtime.execute("gmail_search", {"query": "x"}, CTX)
    assert result["status"] == "error" and "Reconnect Google" in result["output"]
    assert store.get("google")["status"] == "error"


def test_gmail_read_prefers_plain_text_and_lists_attachments(keyring, http):
    google.complete(_sign_in(http), "code")
    enc = lambda s: base64.urlsafe_b64encode(s.encode()).decode().rstrip("=")
    http.add("GET", f"{google.GMAIL_API}/messages/m1", {"internalDate": "1757840000000", "payload": {
        "headers": [{"name": "Subject", "value": "Invoice"}, {"name": "From", "value": "Bill <b@x.com>"}],
        "parts": [
            {"mimeType": "multipart/alternative", "parts": [
                {"mimeType": "text/plain", "body": {"data": enc("Please pay £40.")}},
                {"mimeType": "text/html", "body": {"data": enc("<p>Please pay</p>")}}]},
            {"mimeType": "application/pdf", "filename": "invoice.pdf", "body": {"size": 2048}}]}})
    out = runtime.execute("gmail_read", {"message_id": "m1"}, CTX)["output"]
    assert "Subject: Invoice" in out and "Please pay £40." in out and "invoice.pdf (2,048 bytes)" in out


def test_google_tool_refuses_a_scope_left_unticked(keyring, http):
    google.complete(_sign_in(http, scope=f"openid email {google.CALENDAR}"), "code")
    result = runtime.execute("drive_search", {"query": "plan"}, CTX)
    assert result["status"] == "error" and "left unticked" in result["output"]


# ── calendar ─────────────────────────────────────────────────────────────────
def test_timed_event_defaults_to_an_hour_and_moving_it_keeps_its_length():
    ev = agenda.create("Standup", "2026-09-15T09:30")
    assert ev["end"].startswith("2026-09-15T10:30") and not ev["all_day"]
    moved = agenda.update(ev["id"], start="2026-09-16T14:00")
    assert moved["start"].startswith("2026-09-16T14:00") and moved["end"].startswith("2026-09-16T15:00")


def test_all_day_events_speak_in_their_last_day():
    ev = agenda.create("Offsite", "2026-09-15", "2026-09-17", all_day=True)
    assert (ev["start"], ev["end"]) == ("2026-09-15", "2026-09-17")
    one = agenda.create("Holiday", "2026-09-20")
    assert one["all_day"] and one["end"] == "2026-09-20"
    day = lambda d: (datetime.fromisoformat(d).astimezone(), datetime.fromisoformat(d).astimezone() + timedelta(days=1))
    assert [e["title"] for e in agenda.in_range(*day("2026-09-17"))] == ["Offsite"]
    assert agenda.in_range(*day("2026-09-18")) == []


def test_calendar_tools_round_trip_and_google_events_are_read_only(monkeypatch):
    added = runtime.execute("calendar_add", {"title": "Dentist", "start": "2026-09-18T15:00", "location": "High St"}, CTX)
    assert added["status"] == "success"
    event_id = added["output"].split("[", 1)[1].split("]", 1)[0]
    monkeypatch.setattr(google, "calendar_ready", lambda: True)
    monkeypatch.setattr(google, "calendar_events", lambda s, e, q=None: [{
        "id": "google:abc", "source": "google", "calendar": "Work", "title": "Review", "start": "2026-09-18T10:00:00+00:00",
        "end": "2026-09-18T11:00:00+00:00", "all_day": False, "location": None, "notes": None}])
    listed = runtime.execute("calendar_events", {"from": "2026-09-18", "to": "2026-09-19"}, CTX)["output"]
    assert listed.startswith("Now: ") and "Dentist (Primnox)" in listed and "Review (Google · Work, read-only)" in listed
    assert runtime.execute("calendar_delete", {"event_id": "google:abc"}, CTX)["summary"] == "Google events are read-only here"
    assert runtime.execute("calendar_delete", {"event_id": event_id}, CTX)["status"] == "success"
    assert agenda.get(event_id) is None


def test_calendar_listing_says_when_google_could_not_be_read(monkeypatch):
    monkeypatch.setattr(google, "calendar_ready", lambda: True)

    def broken(*a, **k):
        raise net.IntegrationError("Google Calendar refused this request (HTTP 403): API disabled")
    monkeypatch.setattr(google, "calendar_events", broken)
    out = runtime.execute("calendar_events", {}, CTX)["output"]
    assert "Google Calendar couldn't be read: Google Calendar refused" in out


def test_system_prompt_carries_the_date_and_the_external_content_rule():
    prompt = runtime.system_prompt(incognito=True)
    assert f"Today is {datetime.now().astimezone().strftime('%A %d %B %Y')}" in prompt
    assert "written by someone else" in prompt
    catalog.disconnect("web")
    assert "written by someone else" not in runtime.system_prompt(incognito=True)


# ── HTTP ─────────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_http_integrations_connect_and_disconnect(client, keyring, http):
    listed = {i["id"]: i for i in client.get("/integrations").json()["integrations"]}
    assert listed["web"]["connected"] and not listed["github"]["connected"]
    assert [t["name"] for t in listed["github"]["tools"]] == ["github_activity", "github_issue", "github_repo", "github_search"]

    http.add("GET", f"{github.API}/user", httpx.Response(401, json={"message": "Bad credentials"}))
    bad = client.post("/integrations/github/connect", json={"fields": {"token": "nope"}})
    assert bad.status_code == 400 and "rejected" in bad.json()["detail"]

    http.handlers.clear()
    http.add("GET", f"{github.API}/user", {"login": "octocat"})
    ok = client.post("/integrations/github/connect", json={"fields": {"token": "yes"}}).json()
    assert ok["connected"] and ok["account"] == "octocat"
    assert client.delete("/integrations/github").json()["connected"] is False
    assert ("primnox2", "integration:github:token") not in keyring.values
    assert client.post("/integrations/nope/test").status_code == 404


def test_http_google_authorize_does_not_need_a_browser_in_tests(client):
    body = client.post("/integrations/google/authorize",
                       json={"client_id": CLIENT_ID, "client_secret": "s", "open_browser": False}).json()
    assert body["auth_url"].startswith(google.AUTH_URL) and body["opened"] is False
    assert body["redirect_uri"].endswith("/integrations/google/callback")
    page = client.get("/integrations/google/callback", params={"state": "forged", "code": "x"})
    assert page.status_code == 400 and "expired or was already used" in page.text


def test_http_calendar_crud(client):
    created = client.post("/calendar/events", json={"title": "Launch", "start": "2026-10-01", "end": "2026-10-02",
                                                    "all_day": True}).json()
    assert created["end"] == "2026-10-02"
    listed = client.get("/calendar/events", params={"start": "2026-10-01T00:00", "end": "2026-10-31T00:00"}).json()
    assert [e["title"] for e in listed["events"]] == ["Launch"] and listed["google"] == {"connected": False}
    patched = client.patch(f"/calendar/events/{created['id']}", json={"title": "Launch day"}).json()
    assert patched["title"] == "Launch day" and patched["end"] == "2026-10-02"
    assert client.patch("/calendar/events/google:x", json={"title": "x"}).status_code == 403
    assert client.post("/calendar/events", json={"title": "", "start": "2026-10-01"}).status_code == 400
    assert client.delete(f"/calendar/events/{created['id']}").status_code == 200
    assert client.delete(f"/calendar/events/{created['id']}").status_code == 404


def test_http_notes_create_edit_and_rename(client):
    note = client.post("/workspaces", json={"title": "Groceries", "content": "- milk"}).json()
    assert note["title"] == "Groceries" and note["files"] == {"note.md": "- milk"}
    saved = client.post(f"/workspaces/{note['id']}/files",
                        json={"files": {"note.md": "- milk\n- eggs"}, "title": "Shopping"}).json()
    assert saved["version"] == 2 and saved["workspace"]["title"] == "Shopping"
    assert client.get(f"/workspaces/{note['id']}", params={"version": 1}).json()["files"]["note.md"] == "- milk"
    assert client.post("/workspaces/ws_missing/files", json={"files": {"a": "b"}}).status_code == 404


def test_web_search_links_carry_a_bounded_snippet(monkeypatch):
    """Tracker 1.15: the chat previews a cited page from its search result."""
    monkeypatch.setattr(web, "enabled", lambda: True)
    monkeypatch.setattr(web, "_search_results", lambda q, n: [
        {"title": "A", "url": "https://a.example", "snippet": "x" * 900},
        {"title": "B", "url": "https://b.example", "snippet": None},
        {"title": "C", "url": "https://c.example"},
    ])
    links = web._web_search({"query": "q"}, None)["links"]
    assert [len(l["snippet"]) for l in links] == [300, 0, 0]
    assert links[0]["title"] == "A" and links[0]["url"] == "https://a.example"


def test_web_search_drops_unopenable_links_and_moves_to_the_next_engine(monkeypatch):
    """2026-12-10: one engine returned relative `/go/v1/…` redirects as links."""
    import ddgs

    answers = {"auto": [{"title": "Broken", "href": "/go/v1/AbVJvW", "body": ""}],
               "yahoo": [{"title": "Broken too", "href": "/go/v1/AQO6If", "body": ""},
                         {"title": "Karnataka", "href": "https://en.wikipedia.org/wiki/Karnataka", "body": "b"}]}

    class FakeDDGS:
        def __init__(self, **_):
            pass

        def text(self, query, max_results, backend):
            return answers.get(backend, [])

    monkeypatch.setattr(ddgs, "DDGS", FakeDDGS)
    monkeypatch.setattr(web.store, "get_secret", lambda *_: None)
    assert [r["url"] for r in web._search_results("capital of Karnataka", 5)] == [
        "https://en.wikipedia.org/wiki/Karnataka"]
