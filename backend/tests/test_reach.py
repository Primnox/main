"""Agent Reach, built in: each site's reader, offline.

Every site is an httpx MockTransport answering with the shapes the real
endpoints return (captured 2026-09-25), the keyring is a dict, and the
YouTube caption library is replaced — so these touch nobody's accounts and no
network, and still run the real request plumbing.
"""
from __future__ import annotations

import httpx
import pytest

from primnox2.integrations import net, reach, store
from primnox2.storage import db
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext

CTX = ToolContext(conversation_id=None, turn_id=None)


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
            c.execute("DELETE FROM settings WHERE key LIKE 'integrations.%'")
    wipe()
    yield
    wipe()


class Routes:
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
                result = result if isinstance(result, httpx.Response) else httpx.Response(200, json=result)
                # Handed over unread, as a network's answer is: one built here has been read already.
                return httpx.Response(result.status_code, headers=result.headers,
                                      stream=httpx.ByteStream(result.content))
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
    return routes


def fetch(url: str) -> dict:
    return runtime.execute("fetch_url", {"url": url}, CTX)


# ── routing ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("url", [
    "https://example.com/questions/12345", "https://stackoverflow.com/users/22656/jon-skeet",
    "https://www.reddit.com/user/someone/", "https://x.com/jack", "https://www.youtube.com/@channel",
    "https://github.com/settings/tokens", "https://github.com/python",
])
def test_links_without_a_reader_are_read_as_pages(url):
    assert reach.read_site(url, CTX) is None


def test_a_crafted_link_cannot_aim_a_reader_at_another_host(http):
    # Everything after the matched id is ignored; the request goes to the
    # fixed API host with only the digits taken from the URL.
    http.add("GET", "https://api.stackexchange.com/", {"items": []})
    fetch("https://stackoverflow.com/questions/123@evil.example/../../x")
    assert all(c.url.host == "api.stackexchange.com" for c in http.calls)


# ── Stack Exchange ───────────────────────────────────────────────────────────
QUESTION = {"items": [{
    "question_id": 231767, "title": "What does the &quot;yield&quot; keyword do?", "score": 13135,
    "answer_count": 51, "view_count": 3499673, "tags": ["python", "generator"], "creation_date": 1224800471,
    "owner": {"display_name": "Alex. S."}, "link": "https://stackoverflow.com/questions/231767/yield",
    "body": "<p>What does <code>yield</code> do?</p>",
}]}
ANSWERS = {"items": [
    {"answer_id": 2, "score": 900, "is_accepted": False, "owner": {"display_name": "Second"},
     "body": "<p>Also generators.</p>", "creation_date": 1224800600},
    {"answer_id": 1, "score": 17000, "is_accepted": True, "owner": {"display_name": "e-satis"},
     "body": "<p>To understand <strong>yield</strong>, understand generators.</p>", "creation_date": 1224800500},
]}


def test_stack_overflow_question_comes_with_its_answers_accepted_first(http):
    http.add("GET", "https://api.stackexchange.com/2.3/questions/231767/answers", ANSWERS)
    http.add("GET", "https://api.stackexchange.com/2.3/questions/231767", QUESTION)
    result = fetch("https://stackoverflow.com/questions/231767/what-does-the-yield-keyword-do")
    out = result["output"]
    assert result["status"] == "success"
    assert out.startswith('# What does the "yield" keyword do?')
    assert out.index("## Accepted answer — score 17000, by e-satis") < out.index("## Answer — score 900")
    assert "**yield**" in out and "`yield`" in out
    assert all(c.url.params["site"] == "stackoverflow" for c in http.calls)


def test_a_long_answer_is_cut_at_a_paragraph_and_says_so(http):
    paragraphs = "".join(f"<p>{'word ' * 150}number {i}.</p>" for i in range(40))
    long_answers = {"items": [{"answer_id": 1, "score": 17000, "is_accepted": True,
                               "owner": {"display_name": "e-satis"}, "body": paragraphs}]}
    http.add("GET", "https://api.stackexchange.com/2.3/questions/231767/answers", long_answers)
    http.add("GET", "https://api.stackexchange.com/2.3/questions/231767", QUESTION)
    out = fetch("https://stackoverflow.com/questions/231767/x")["output"]
    assert "more characters of this answer not shown]" in out
    # Cut between paragraphs, well inside the page cap, so nothing ends mid-sentence.
    kept = out.split("[…")[0].rstrip()
    assert kept.endswith(".") and "more characters not shown" not in out


def test_an_answer_link_opens_its_question(http):
    http.add("GET", "https://api.stackexchange.com/2.3/answers/231855", {"items": [{"question_id": 231767}]})
    http.add("GET", "https://api.stackexchange.com/2.3/questions/231767/answers", ANSWERS)
    http.add("GET", "https://api.stackexchange.com/2.3/questions/231767", QUESTION)
    assert "yield" in fetch("https://stackoverflow.com/a/231855")["summary"]


def test_other_stack_exchange_sites_use_their_own_site_name(http):
    http.add("GET", "https://api.stackexchange.com/2.3/questions/9/answers", {"items": []})
    http.add("GET", "https://api.stackexchange.com/2.3/questions/9", QUESTION)
    fetch("https://unix.stackexchange.com/questions/9/x")
    fetch("https://superuser.com/q/9")
    assert [c.url.params["site"] for c in http.calls][::2] == ["unix", "superuser"]


def test_when_the_stack_exchange_api_fails_the_page_is_read_instead(http, monkeypatch):
    http.add("GET", "https://api.stackexchange.com/", httpx.Response(429))
    assert reach.read_site("https://stackoverflow.com/questions/1/x", CTX) is None


# ── Reddit ───────────────────────────────────────────────────────────────────
THREAD_RSS = b"""<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">
<title>Best way to learn asyncio? : r/Python</title>
<entry><author><name>/u/asker</name></author><title>Best way to learn asyncio?</title>
<link href="https://www.reddit.com/r/Python/comments/abc123/best_way/"/><updated>2026-09-24T10:00:00+00:00</updated>
<content type="html">&lt;p&gt;Docs feel dense.&lt;/p&gt;</content></entry>
<entry><author><name>/u/helper</name></author><title>/u/helper on Best way to learn asyncio?</title>
<link href="https://www.reddit.com/r/Python/comments/abc123/best_way/c1/"/>
<content type="html">&lt;p&gt;Start with the tutorial.&lt;/p&gt;</content></entry>
</feed>"""


def test_reddit_is_read_anonymously_through_its_feed(http):
    http.add("GET", "https://www.reddit.com/r/Python/comments/abc123/.rss",
             httpx.Response(200, content=THREAD_RSS, headers={"content-type": "application/atom+xml"}))
    result = fetch("https://www.reddit.com/r/Python/comments/abc123/best_way/?utm_source=share")
    out = result["output"]
    assert result["status"] == "success"
    assert "# Best way to learn asyncio?" in out and "Docs feel dense." in out
    assert "— /u/helper: Start with the tutorial." in out
    assert "without a Reddit sign-in" in out
    assert all("cookie" not in {k.lower() for k in c.headers} for c in http.calls)


def test_reddit_short_links_and_subreddits_are_recognised(http):
    http.add("GET", "https://www.reddit.com/comments/abc123/.rss",
             httpx.Response(200, content=THREAD_RSS, headers={"content-type": "application/atom+xml"}))
    http.add("GET", "https://www.reddit.com/r/Python/new/.rss",
             httpx.Response(200, content=THREAD_RSS, headers={"content-type": "application/atom+xml"}))
    assert fetch("https://redd.it/abc123")["status"] == "success"
    assert fetch("https://old.reddit.com/r/Python/new/")["summary"].endswith("/r/Python/new")


def test_reddit_refusing_an_anonymous_reader_points_to_settings(http):
    http.add("GET", "https://www.reddit.com/", httpx.Response(403, text="blocked"))
    result = fetch("https://www.reddit.com/r/Python/comments/abc123/x/")
    assert result["status"] == "error" and "Settings › Integrations › Reddit" in result["output"]


THREAD_JSON = [
    {"data": {"children": [{"kind": "t3", "data": {
        "title": "Best way to learn asyncio?", "subreddit_name_prefixed": "r/Python", "author": "asker",
        "score": 42, "num_comments": 2, "created_utc": 1790000000, "is_self": True,
        "selftext": "Docs feel dense.", "permalink": "/r/Python/comments/abc123/best_way/"}}]}},
    {"data": {"children": [
        {"kind": "t1", "data": {"author": "helper", "score": 30, "body": "Start with the tutorial.", "replies": {
            "data": {"children": [{"kind": "t1", "data": {"author": "asker", "score": 5, "body": "Thanks!",
                                                          "replies": ""}}]}}}},
        {"kind": "more", "data": {}},
    ]}},
]


def test_with_a_cookie_reddit_is_read_with_scores_and_nesting(http, keyring):
    http.add("GET", "https://www.reddit.com/api/me.json", {"data": {"name": "reader"}})
    http.add("GET", "https://www.reddit.com/r/Python/comments/abc123.json", THREAD_JSON)
    from primnox2.integrations import catalog

    described = catalog.connect("reddit", {"cookie": "eyJhbGciOi.session"})
    assert described["connected"] and described["account"] == "u/reader"

    out = fetch("https://www.reddit.com/r/Python/comments/abc123/best_way/")["output"]
    assert "42 points" in out and "— u/helper (30): Start with the tutorial." in out
    assert "   — u/asker (5): Thanks!" in out
    sent = [c for c in http.calls if "cookie" in {k.lower() for k in c.headers}]
    assert sent and all(c.url.host == "www.reddit.com" for c in sent)
    assert sent[-1].headers["cookie"] == "reddit_session=eyJhbGciOi.session"


def test_a_cookie_reddit_does_not_recognise_is_not_saved(http, keyring):
    http.add("GET", "https://www.reddit.com/api/me.json", {"data": {}})
    from primnox2.integrations import catalog

    with pytest.raises(net.IntegrationError):
        catalog.connect("reddit", {"cookie": "not-a-session"})
    assert keyring.values == {}


# ── X ────────────────────────────────────────────────────────────────────────
def test_the_embed_token_matches_what_x_computes():
    # Values from Node: ((Number(id) / 1e15) * Math.PI).toString(36).replace(/(0+|\.)/g, '')
    assert reach.x_token("20") == "6dq1a2xwd93"
    assert reach.x_token("1629307668568633344") == "3y6mctgwzxo"
    assert reach.x_token("1683920951807971329") == "42y6zv7ufp"


POST = {
    "__typename": "Tweet", "text": "just setting up my twttr https://t.co/abc",
    "created_at": "2006-03-21T20:50:14.000Z", "favorite_count": 308000, "conversation_count": 18000,
    "user": {"name": "jack", "screen_name": "jack"},
    "entities": {"urls": [{"url": "https://t.co/abc", "expanded_url": "https://twitter.com"}]},
    "quoted_tweet": {"text": "hello", "user": {"name": "Q", "screen_name": "quoted"}},
}


def test_an_x_post_is_read_without_signing_in(http):
    http.add("GET", "https://cdn.syndication.twimg.com/tweet-result", POST)
    result = fetch("https://x.com/jack/status/20?s=46")
    out = result["output"]
    assert result["status"] == "success"
    assert "@jack (jack)" in out and "just setting up my twttr https://twitter.com" in out
    assert "Quoting @quoted (Q)" in out
    call = http.calls[0]
    assert call.url.params["id"] == "20" and call.url.params["token"] == "6dq1a2xwd93"


def test_a_deleted_x_post_is_said_to_be_gone(http):
    http.add("GET", "https://cdn.syndication.twimg.com/tweet-result",
             {"__typename": "TweetTombstone", "tombstone": {"text": {"text": "This Post was deleted."}}})
    result = fetch("https://twitter.com/someone/status/1790000000000000001")
    assert result["status"] == "error" and "deleted" in result["output"]


# ── YouTube ──────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=30s", "https://youtu.be/dQw4w9WgXcQ?si=x",
    "https://m.youtube.com/watch?v=dQw4w9WgXcQ", "https://www.youtube.com/shorts/dQw4w9WgXcQ",
])
def test_a_youtube_link_is_read_as_its_transcript(http, monkeypatch, url):
    http.add("GET", "https://www.youtube.com/oembed", {"title": "Never Gonna", "author_name": "Rick Astley"})
    seen = []
    monkeypatch.setattr(reach, "transcript", lambda vid: (seen.append(vid), ("English captions",
                                                                               "[0:01] We're no strangers"))[1])
    result = fetch(url)
    assert seen == ["dQw4w9WgXcQ"]
    assert "# Never Gonna" in result["output"] and "Channel: Rick Astley" in result["output"]
    assert "[0:01] We're no strangers" in result["output"]


def test_a_video_without_captions_says_so(http, monkeypatch):
    from youtube_transcript_api import TranscriptsDisabled

    http.add("GET", "https://www.youtube.com/oembed", {"title": "Silent", "author_name": "Someone"})

    def no_captions(video_id):
        raise TranscriptsDisabled(video_id)

    monkeypatch.setattr(reach, "transcript", no_captions)
    out = fetch("https://youtu.be/dQw4w9WgXcQ")["output"]
    assert "no transcript" in out and "turned captions off" in out and "guessing" in out


def test_transcript_paragraphs_carry_timestamps(monkeypatch):
    class Snip:
        def __init__(self, text, start, duration):
            self.text, self.start, self.duration = text, start, duration

    class Chosen:
        language, is_generated = "English", True

        def fetch(self):
            return type("F", (), {"snippets": [Snip("one", 0, 10), Snip("two", 10, 25), Snip("three", 3700, 5)]})()

    class Listing:
        def find_transcript(self, codes):
            return Chosen()

    import youtube_transcript_api

    monkeypatch.setattr(youtube_transcript_api.YouTubeTranscriptApi, "list", lambda self, vid: Listing())
    language, text = reach.transcript("dQw4w9WgXcQ")
    assert language == "English auto-generated"
    assert text == "[0:00] one two\n\n[1:01:40] three"


# ── GitHub ───────────────────────────────────────────────────────────────────
def test_a_github_issue_link_reads_the_issue_without_a_token(http):
    http.add("GET", "https://api.github.com/repos/Panniantong/Agent-Reach/issues/7/comments", [])
    http.add("GET", "https://api.github.com/repos/Panniantong/Agent-Reach/issues/7", {
        "title": "Windows support", "state": "open", "user": {"login": "someone"}, "comments": 0,
        "created_at": "2026-09-01T10:00:00Z", "body": "Does it run on Windows?", "labels": []})
    out = fetch("https://github.com/Panniantong/Agent-Reach/issues/7")["output"]
    assert "Panniantong/Agent-Reach#7 — Windows support" in out and "Does it run on Windows?" in out


# ── feeds and ordinary pages ─────────────────────────────────────────────────
ATOM = b"""<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom">
<title>Python Insider</title><link href="https://blog.python.org/"/>
<entry><title>Python 3.14.1 is out</title><link href="https://blog.python.org/314"/>
<published>2026-09-20T10:00:00Z</published><summary type="html">&lt;p&gt;Bug fixes.&lt;/p&gt;</summary></entry>
</feed>"""


def test_a_feed_served_as_octet_stream_is_still_read_as_a_feed(http):
    http.add("GET", "http://8.8.8.8/", httpx.Response(200, content=ATOM,
                                                     headers={"content-type": "application/octet-stream"}))
    result = fetch("http://8.8.8.8/feeds/posts/default")
    assert result["status"] == "success"
    assert "# Python Insider" in result["output"]
    assert "1. Python 3.14.1 is out — 2026-09-20T10:00:00Z" in result["output"] and "Bug fixes." in result["output"]


def test_a_forum_thread_keeps_every_post(http):
    page = ("<html><head><title>OIS question | XDA Forums</title></head><body><nav>Menu</nav>"
            "<article class='message'><p>Does OIS work only in super stable mode?</p></article>"
            "<article class='message'><p>No, it is always on for the main camera.</p></article>"
            "</body></html>")
    http.add("GET", "http://8.8.8.8/", httpx.Response(200, content=page.encode(),
                                                     headers={"content-type": "text/html"}))
    out = fetch("http://8.8.8.8/t/ois.4239735/")["output"]
    assert "super stable mode" in out and "always on for the main camera" in out and "Menu" not in out


def test_a_page_without_article_markup_reads_its_densest_block(http):
    words = " ".join(["content"] * 120)
    page = (f"<html><body><div class='side'><p>Links</p></div><div class='post'><p>{words}</p><p>{words}</p>"
            "</div></body></html>")
    http.add("GET", "http://8.8.8.8/", httpx.Response(200, content=page.encode(),
                                                     headers={"content-type": "text/html"}))
    out = fetch("http://8.8.8.8/post")["output"]
    assert "content content" in out and "Links" not in out


def test_a_browser_check_page_is_named_not_summarised(http):
    page = "<html><head><title>Just a moment...</title></head><body>Checking your browser</body></html>"
    http.add("GET", "http://8.8.8.8/", httpx.Response(403, content=page.encode(),
                                                     headers={"content-type": "text/html",
                                                              "cf-mitigated": "challenge"}))
    result = fetch("http://8.8.8.8/protected")
    assert result["status"] == "error" and "checking your browser" in result["output"]


def test_what_the_model_asked_to_read_is_never_compacted_away():
    """A turn predicted long compacts from its first result (threshold 0). A
    page, transcript or thread swapped for a stub before the model had seen
    it left the 9B with nothing to answer from."""
    from primnox2.tools import observations
    from primnox2.tools.registry import READING_TOOLS

    page = "Transcript line. " * 800
    ledger = observations.Ledger(threshold=0)
    sent = ledger.record(f"Summary: video\n{page}", {"tool": "fetch_url", "status": "success",
                                                      "summary": "video", "output": page},
                         whole="fetch_url" in READING_TOOLS)
    assert page in sent
    assert {"fetch_url", "read_result", "read_asset"} <= READING_TOOLS
    # Everything else still compacts once a turn is long.
    other = ledger.record(f"Summary: ran\n{page}", {"tool": "run_python", "status": "success",
                                                    "summary": "ran", "output": page, "result_ref": "asset_x"})
    assert page not in other


def test_a_page_read_is_framed_as_content_to_answer_from():
    """Framed like an action's result, a transcript read as "the output is
    stored elsewhere, send the next tool" and the 9B never answered."""
    result = {"tool": "fetch_url", "status": "success", "summary": "Never Gonna — transcript",
              "output": "[0:01] We're no strangers to love", "result_ref": "asset_x"}
    text = runtime.format_result(result, reading=True, request="Summarise this video")
    assert "content you asked to read" in text and "Answer the request from it now" in text
    assert "The request is: Summarise this video" in text and "We're no strangers to love" in text
    assert "stored as asset" not in text and "send the next" not in text
    # An action's result keeps its own framing.
    assert "send the next <tool" in runtime.format_result({**result, "tool": "run_python"})


def test_generic_pages_still_cannot_reach_inside_the_network():
    assert "not allowed" in fetch("http://127.0.0.1:4109/memories")["output"]
