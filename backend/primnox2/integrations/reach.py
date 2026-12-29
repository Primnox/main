"""Agent Reach, built in: the sites people paste, read the way they're meant to be read.

A Stack Overflow link read as a web page is a question buried in navigation,
with no way to tell which answer was accepted. A Reddit thread loses who said
what to whom; an X post and a YouTube video have no text in their HTML at
all. So the model said "I can't access that", or summarised a page of menus.

Agent Reach (github.com/Panniantong/Agent-Reach) solved this for coding agents
by installing a command-line tool per platform. This is the same idea as
Primnox tools: `fetch_url` recognises these addresses and reads each site
through the interface it publishes for exactly this — Stack Exchange's API,
Reddit's .json view, X's embed endpoint, YouTube's captions, GitHub's API.

Everything is read from this computer. Unlike Agent Reach's default, no page
goes through Jina Reader or any other cloud reader, so no third party learns
which pages were read. Every reader here calls a FIXED public host; the parts
taken from the URL are checked against tight patterns before they are placed
in a path, so a crafted link cannot aim a request anywhere else.
"""
from __future__ import annotations

import html as htmllib
import logging
import math
import re
from urllib.parse import parse_qs, urlsplit

from ..tools.registry import ToolContext
from . import catalog, net, store
from .text import cap, fragment_to_markdown, when

log = logging.getLogger("primnox2.integrations.reach")


def read_site(url: str, ctx: ToolContext) -> dict | None:
    """The result for a site with its own reader, or None for "read it as a page"."""
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    for reader in (_stack_exchange, _reddit, _x_post, _youtube, _github):
        result = reader(host, parts, ctx)
        if result is not None:
            return result
    return None


def _ok(summary: str, output: str, url: str, title: str = "") -> dict:
    return {"status": "success", "summary": summary[:200], "output": cap(output),
            "links": [{"title": title, "url": url}]}


def _err(summary: str, output: str) -> dict:
    return {"status": "error", "summary": summary[:200], "output": output}


def _date(ts) -> str:
    return when(ts) if ts else ""


def _part(text: str, limit: int, what: str) -> str:
    """At most `limit` characters of one part of a page, cut at a paragraph.

    Each part gets its own budget rather than the page being cut as a whole.
    Cut as a whole, Stack Overflow's famous "yield" question lost its accepted
    answer mid-sentence at 12,000 characters — and the local 9B spent 8,400
    characters of reasoning trying to reconstruct the rest, then never
    answered. A part that ends at a paragraph, with a plain note of what was
    left out, is one a small model can work from.
    """
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text.rfind("\n\n", 0, limit)
    if cut < limit // 2:
        cut = text.rfind("\n", 0, limit)
    if cut < limit // 2:
        cut = limit
    # Worded as a marker, not an instruction: an instruction here was taken by
    # the 9B as the task itself and discussed instead of the answer.
    return f"{text[:cut].rstrip()}\n\n[… {len(text) - cut:,} more characters of this {what} not shown]"


# ── Stack Exchange ───────────────────────────────────────────────────────────
SE_API = "https://api.stackexchange.com/2.3"
_SE_SITES = {
    "stackoverflow.com": "stackoverflow", "superuser.com": "superuser",
    "serverfault.com": "serverfault", "askubuntu.com": "askubuntu",
    "mathoverflow.net": "mathoverflow.net", "stackapps.com": "stackapps",
}
_SE_PATH = re.compile(r"^/(questions|q|a)/(\d+)")
# Budgets that fit a question, its best answer and two more inside one page
# (text.MAX_CHARS) without anything being cut mid-sentence.
SE_QUESTION_CHARS, SE_FIRST_ANSWER_CHARS, SE_OTHER_ANSWER_CHARS, SE_ANSWERS = 2_500, 5_000, 1_500, 3
_SE_SUB = re.compile(r"^([a-z0-9-]+)\.stackexchange\.com$")


def _se_site(host: str) -> str | None:
    host = host.removeprefix("www.")
    if host in _SE_SITES:
        return _SE_SITES[host]
    if host.startswith("meta.") and host[5:] in _SE_SITES:
        return "meta." + _SE_SITES[host[5:]]
    m = _SE_SUB.match(host)
    return m.group(1) if m and m.group(1) != "www" else None


def _se_get(path: str, site: str, **params) -> list[dict]:
    resp = net.request("reach", "Stack Exchange", "GET", f"{SE_API}{path}",
                       params={"site": site, **params}, record=False)
    return resp.json().get("items") or []


def _stack_exchange(host: str, parts, ctx) -> dict | None:
    site = _se_site(host)
    m = _SE_PATH.match(parts.path)
    if not site or not m:
        return None
    kind, number = m.group(1), m.group(2)
    try:
        if kind == "a":
            answers = _se_get(f"/answers/{number}", site)
            if not answers:
                return _err("answer not found", f"Stack Exchange has no answer {number} on {site}.")
            number = str(answers[0]["question_id"])
        questions = _se_get(f"/questions/{number}", site, filter="withbody")
        if not questions:
            return _err("question not found", f"Stack Exchange has no question {number} on {site} — it may have "
                                              "been deleted.")
        q = questions[0]
        answers = _se_get(f"/questions/{number}/answers", site, filter="withbody",
                          sort="votes", order="desc", pagesize=6)
    except net.IntegrationError as exc:
        # The API is rate-limited per address and occasionally down; the page
        # itself is still there to be read the ordinary way.
        log.info("stack exchange api failed, reading the page instead: %s", exc)
        return None

    title = htmllib.unescape(q.get("title", ""))
    owner = (q.get("owner") or {}).get("display_name", "someone")
    head = [f"# {title}", q.get("link", ""),
            f"Score {q.get('score', 0)} · {q.get('answer_count', 0)} answers · {q.get('view_count', 0):,} views · "
            f"asked by {htmllib.unescape(owner)} {_date(q.get('creation_date'))}",
            f"Tags: {', '.join(q.get('tags') or [])}", "",
            _part(fragment_to_markdown(q.get("body", "")), SE_QUESTION_CHARS, "question")]
    answers.sort(key=lambda a: (not a.get("is_accepted"), -a.get("score", 0)))
    answers = answers[:SE_ANSWERS]
    for i, a in enumerate(answers):
        who = htmllib.unescape((a.get("owner") or {}).get("display_name", "someone"))
        label = "Accepted answer" if a.get("is_accepted") else "Answer"
        budget = SE_FIRST_ANSWER_CHARS if i == 0 else SE_OTHER_ANSWER_CHARS
        head += ["", f"## {label} — score {a.get('score', 0)}, by {who} {_date(a.get('creation_date'))}",
                 _part(fragment_to_markdown(a.get("body", "")), budget, "answer")]
    if not answers:
        head += ["", "No answers yet."]
    return _ok(f"{title} ({len(answers)} answers)", "\n".join(head), q.get("link", ""), title)


# ── Reddit ───────────────────────────────────────────────────────────────────
REDDIT_ID, REDDIT = "reddit", "Reddit"
_REDDIT_HOSTS = {"reddit.com", "www.reddit.com", "old.reddit.com", "new.reddit.com", "np.reddit.com",
                 "m.reddit.com", "sh.reddit.com"}
_R_POST = re.compile(r"^/r/([A-Za-z0-9_]{2,21})/comments/([a-z0-9]{2,10})(?:/|$)")
_R_BARE = re.compile(r"^/comments/([a-z0-9]{2,10})(?:/|$)")
_R_SHORT = re.compile(r"^/([a-z0-9]{2,10})/?$")
_R_SUB = re.compile(r"^/r/([A-Za-z0-9_]{2,21})(?:/(hot|new|top|rising))?/?$")
REDDIT_UA = "windows:primnox:2.0 (reading a link the user shared)"
MAX_COMMENTS = 30
REDDIT_POST_CHARS, REDDIT_COMMENT_CHARS = 3_000, 600


def _reddit_cookie() -> str | None:
    cookie = store.get_secret(REDDIT_ID, "cookie") if store.is_connected(REDDIT_ID) else None
    if cookie and "=" not in cookie:
        cookie = f"reddit_session={cookie}"
    return cookie or None


def _reddit_json(path: str, params: dict, cookie: str | None = None) -> object:
    headers = {"User-Agent": REDDIT_UA, "Accept": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    return net.request(REDDIT_ID, REDDIT, "GET", f"https://www.reddit.com{path}.json",
                       headers=headers, params={"raw_json": 1, **params}, record=bool(cookie)).json()


def _reddit(host: str, parts, ctx) -> dict | None:
    if host == "redd.it":
        m = _R_SHORT.match(parts.path)
        path = f"/comments/{m.group(1)}" if m else None
    elif host in _REDDIT_HOSTS:
        post, bare, sub = _R_POST.match(parts.path), _R_BARE.match(parts.path), _R_SUB.match(parts.path)
        if post:
            path = f"/r/{post.group(1)}/comments/{post.group(2)}"
        elif bare:
            path = f"/comments/{bare.group(1)}"
        elif sub:
            path = f"/r/{sub.group(1)}/{sub.group(2) or 'hot'}"
        else:
            path = None
    else:
        return None
    if path is None:
        return None

    cookie = _reddit_cookie()
    listing = "/comments/" not in path
    if cookie:
        try:
            data = _reddit_json(path, {"limit": 15} if listing else {"limit": 60, "depth": 3}, cookie)
        except net.IntegrationError as exc:
            if exc.auth or "403" in str(exc):
                return _err("Reddit refused the saved cookie",
                            "Reddit refused this request even with the saved cookie — it has probably expired. "
                            "Tell the user to paste a fresh one in Settings › Integrations › Reddit.")
            return catalog.failure(exc)
        return _reddit_listing(data, path) if listing else _reddit_thread(data)

    # Anonymous. Reddit's .json view refuses anonymous readers (measured: 403)
    # while its RSS view still answers them, so that is what is read — with
    # no scores and a flat list of comments, and the reply says so.
    try:
        return _reddit_rss(path, listing)
    except net.IntegrationError as exc:
        if exc.auth or "403" in str(exc):
            return _err("Reddit refused an anonymous read",
                        "Reddit refused to show this to an anonymous reader. Tell the user they can paste their "
                        "Reddit cookie in Settings › Integrations › Reddit to let Primnox read it as them. "
                        "Meanwhile web_search with site:reddit.com may find the text.")
        if "404" in str(exc):
            # Measured 2026-11-23 over Cloudflare WARP: every subreddit's RSS,
            # r/python included, came back 404 with an empty feed, and its JSON
            # as a "blocked by network security" page. Reported as "doesn't
            # exist", the model told the user a real subreddit was missing.
            return _err("Reddit returned nothing",
                        "Reddit returned nothing for this (HTTP 404). It does that both for something that doesn't "
                        "exist and when it blocks the network this computer is on, which a VPN commonly causes, "
                        "so do not say it doesn't exist. Tell the user Reddit couldn't be read from here; they can "
                        "paste their Reddit cookie in Settings › Integrations › Reddit. web_search with "
                        "site:reddit.com may find the posts meanwhile.")
        return catalog.failure(exc)


def _reddit_rss(path: str, listing: bool) -> dict:
    import feedparser

    resp = net.request(REDDIT_ID, REDDIT, "GET", f"https://www.reddit.com{path}/.rss",
                       headers={"User-Agent": REDDIT_UA}, record=False)
    feed = feedparser.parse(resp.content)
    url = f"https://www.reddit.com{path}"
    note = "(Read without a Reddit sign-in, so there are no scores and replies aren't nested.)"
    if listing:
        lines = [f"# {feed.feed.get('title') or path.lstrip('/')}", url, note, ""]
        for i, e in enumerate(feed.entries[:15], 1):
            lines.append(f"{i}. {htmllib.unescape(e.get('title', ''))} — {e.get('author', '')}\n   {e.get('link', '')}")
        if not feed.entries:
            lines.append("No posts.")
        return _ok(f"{len(feed.entries)} posts in {path}", "\n".join(lines), url, path)

    if not feed.entries:
        return _err("thread not found", f"Reddit has no readable thread at {url} — it may have been removed.")
    post, comments = feed.entries[0], feed.entries[1:MAX_COMMENTS + 1]
    title = htmllib.unescape(post.get("title", ""))
    body = _part(fragment_to_markdown((post.get("content") or [{}])[0].get("value", "")), REDDIT_POST_CHARS, "post")
    lines = [f"# {title}", post.get("link", url), f"{post.get('author', '')} · {post.get('updated', '')}", note,
             "", body, "", "Comments:"]
    for c in comments:
        text = _part(fragment_to_markdown((c.get("content") or [{}])[0].get("value", "")),
                     REDDIT_COMMENT_CHARS, "comment")
        lines.append(f"— {c.get('author', '')}: {text}")
    if not comments:
        lines.append("No comments yet.")
    return _ok(f"{title} ({len(comments)} comments shown)", "\n".join(lines), post.get("link", url), title)


def _reddit_thread(data) -> dict:
    try:
        post = data[0]["data"]["children"][0]["data"]
        comments = data[1]["data"]["children"]
    except (KeyError, IndexError, TypeError):
        return _err("unexpected Reddit reply", "Reddit answered in a shape Primnox doesn't recognise.")
    url = f"https://www.reddit.com{post.get('permalink', '')}"
    lines = [f"# {post.get('title', '')}", url,
             f"{post.get('subreddit_name_prefixed', '')} · u/{post.get('author', '[deleted]')} · "
             f"{post.get('score', 0)} points · {post.get('num_comments', 0)} comments · {_date(post.get('created_utc'))}"]
    if post.get("over_18"):
        lines.append("(marked NSFW)")
    if not post.get("is_self") and post.get("url"):
        lines.append(f"Link: {post['url']}")
    if post.get("selftext"):
        lines += ["", _part(post["selftext"], REDDIT_POST_CHARS, "post")]

    shown = 0

    def walk(children, depth: int) -> None:
        nonlocal shown
        for child in children:
            if shown >= MAX_COMMENTS or child.get("kind") != "t1":
                continue
            c = child.get("data") or {}
            indent = "   " * depth
            body = _part(c.get("body") or "", REDDIT_COMMENT_CHARS, "comment").replace("\n", f"\n{indent}  ")
            lines.append(f"{indent}— u/{c.get('author', '[deleted]')} ({c.get('score', 0)}): {body}")
            shown += 1
            replies = c.get("replies")
            if isinstance(replies, dict) and depth < 2:
                walk(replies.get("data", {}).get("children", []), depth + 1)

    lines += ["", "Comments (best first):"]
    walk(comments, 0)
    if shown == 0:
        lines.append("No comments yet.")
    title = post.get("title", "")
    return _ok(f"{title} ({shown} comments shown)", "\n".join(lines), url, title)


def _reddit_listing(data, path: str) -> dict:
    try:
        posts = [c["data"] for c in data["data"]["children"] if c.get("kind") == "t3"]
    except (KeyError, TypeError):
        return _err("unexpected Reddit reply", "Reddit answered in a shape Primnox doesn't recognise.")
    url = f"https://www.reddit.com{path}"
    lines = [f"# {path.lstrip('/')}", url, ""]
    for i, p in enumerate(posts, 1):
        lines.append(f"{i}. {p.get('title', '')} — {p.get('score', 0)} points, {p.get('num_comments', 0)} comments, "
                     f"u/{p.get('author', '[deleted]')}\n   https://www.reddit.com{p.get('permalink', '')}")
    if not posts:
        lines.append("No posts.")
    return _ok(f"{len(posts)} posts in {path}", "\n".join(lines), url, path)


def _reddit_connect(fields: dict) -> tuple[str | None, dict]:
    cookie = fields.get("cookie", "").strip()
    if cookie.lower().startswith("cookie:"):
        cookie = cookie[7:].strip()
    header = cookie if "=" in cookie else f"reddit_session={cookie}"
    me = _reddit_me(header)
    store.set_secret(REDDIT_ID, "cookie", cookie)
    return me, {}


def _reddit_me(cookie: str) -> str:
    try:
        data = net.request(REDDIT_ID, REDDIT, "GET", "https://www.reddit.com/api/me.json",
                           headers={"User-Agent": REDDIT_UA, "Cookie": cookie}, record=False).json()
    except net.IntegrationError as exc:
        raise net.IntegrationError(f"Reddit didn't accept this cookie: {exc}", auth=True) from exc
    name = ((data or {}).get("data") or {}).get("name") if isinstance(data, dict) else None
    if not name:
        raise net.IntegrationError("Reddit didn't recognise this cookie as a signed-in account. Copy the "
                                   "reddit_session cookie again from a browser that is signed in.", auth=True)
    return f"u/{name}"


def _reddit_test() -> str | None:
    cookie = _reddit_cookie()
    if not cookie:
        raise net.IntegrationError("No Reddit cookie is saved.")
    return _reddit_me(cookie)


catalog.register(catalog.Connector(
    id=REDDIT_ID, name=REDDIT, auth="token",
    description="Read Reddit threads and subreddits as you, when Reddit won't show them anonymously.",
    reads="Read-only: posts and comments at the Reddit links you share — Primnox never posts, votes or "
          "comments. The cookie is kept in this computer's keyring and only ever sent to reddit.com.",
    note="Public threads are read without this. Add it if Reddit keeps refusing, which it often does for "
         "anonymous readers.",
    fields=[catalog.Field(
        key="cookie", label="reddit_session cookie", secret=True, placeholder="eyJhbGciOi…",
        help="The value of the reddit_session cookie, or the whole Cookie header.",
    )],
    setup=[
        catalog.Step("Sign in to Reddit in your browser.", "https://www.reddit.com/login"),
        catalog.Step("Open the developer tools (F12) › Application (Chrome, Edge) or Storage (Firefox) › "
                     "Cookies › https://www.reddit.com."),
        catalog.Step("Copy the value of reddit_session and paste it here. Signing out of Reddit ends it."),
    ],
    connect=_reddit_connect, test=_reddit_test,
    disconnect=lambda: store.delete_secret(REDDIT_ID, "cookie"),
))


# ── X / Twitter ──────────────────────────────────────────────────────────────
_X_HOSTS = {"x.com", "www.x.com", "mobile.x.com", "twitter.com", "www.twitter.com", "mobile.twitter.com"}
_X_STATUS = re.compile(r"^/(?:[A-Za-z0-9_]{1,15}|i/web|i)/status(?:es)?/(\d{1,25})")
X_SYNDICATION = "https://cdn.syndication.twimg.com/tweet-result"
X_OEMBED = "https://publish.twitter.com/oembed"
_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


def _js_radix36(value: float) -> str:
    """`Number.prototype.toString(36)` exactly as V8 writes it.

    The embed endpoint wants a token derived from the post id the way X's own
    embed script derives it — `(id / 1e15 * Math.PI).toString(36)`. Python has
    no base-36 float formatting, and an approximation produces a different
    string, so this follows V8's DoubleToRadixCString digit for digit.
    """
    integer = math.floor(value)
    fraction = value - integer
    delta = max(0.5 * (math.nextafter(value, math.inf) - value), math.nextafter(0.0, 1.0))
    frac_digits: list[str] = []
    if fraction >= delta:
        while True:
            fraction *= 36
            delta *= 36
            digit = int(fraction)
            frac_digits.append(_DIGITS[digit])
            fraction -= digit
            if fraction > 0.5 or (fraction == 0.5 and (digit & 1)):
                if fraction + delta > 1:
                    # Round up, carrying through any trailing 'z's.
                    while True:
                        if not frac_digits:
                            integer += 1
                            break
                        last = _DIGITS.index(frac_digits.pop())
                        if last + 1 < 36:
                            frac_digits.append(_DIGITS[last + 1])
                            break
                    break
            if fraction < delta:
                break
    whole = ""
    n = int(integer)
    while True:
        whole = _DIGITS[n % 36] + whole
        n //= 36
        if n == 0:
            break
    return whole + ("." + "".join(frac_digits) if frac_digits else "")


def x_token(post_id: str) -> str:
    return re.sub(r"(0+|\.)", "", _js_radix36(int(post_id) / 1e15 * math.pi))


def _x_text(t: dict) -> str:
    text = t.get("text") or ""
    for u in (t.get("entities") or {}).get("urls") or []:
        if u.get("url") and u.get("expanded_url"):
            text = text.replace(u["url"], u["expanded_url"])
    for m in (t.get("entities") or {}).get("media") or []:
        if m.get("url"):
            text = text.replace(m["url"], "").rstrip()
    return htmllib.unescape(text)


def _x_block(t: dict, label: str = "") -> list[str]:
    user = t.get("user") or {}
    head = f"{label}@{user.get('screen_name', '?')} ({user.get('name', '')}) · {_date(t.get('created_at'))}"
    lines = [head, _x_text(t)]
    photos = [p.get("url") for p in t.get("photos") or [] if p.get("url")]
    if photos:
        lines.append("Images: " + " ".join(photos))
    if t.get("video"):
        lines.append("Has a video.")
    return lines


def _x_post(host: str, parts, ctx) -> dict | None:
    if host not in _X_HOSTS:
        return None
    m = _X_STATUS.match(parts.path)
    if not m:
        return None
    post_id = m.group(1)
    url = f"https://x.com/i/status/{post_id}"
    try:
        t = net.request("reach", "X", "GET", X_SYNDICATION,
                        params={"id": post_id, "token": x_token(post_id), "lang": "en"}, record=False).json()
    except net.IntegrationError as exc:
        if "404" in str(exc):
            return _err("post not found", "X says this post doesn't exist — it was deleted, or the account "
                                          "is private or suspended.")
        return _x_oembed(post_id, url) or catalog.failure(exc)
    if t.get("__typename") == "TweetTombstone" or "tombstone" in t:
        reason = ((t.get("tombstone") or {}).get("text") or {}).get("text") or "This post is unavailable."
        return _err("post unavailable", f"X won't show this post: {reason}")
    if not t.get("text") and not t.get("user"):
        return _x_oembed(post_id, url) or _err("post unavailable", "X returned nothing for this post.")

    lines = _x_block(t)
    lines.append(f"♥ {t.get('favorite_count', 0):,} · {t.get('conversation_count', 0):,} replies")
    if t.get("quoted_tweet"):
        lines += ["", *_x_block(t["quoted_tweet"], "Quoting ")]
    if t.get("parent"):
        lines += ["", *_x_block(t["parent"], "Replying to ")]
    user = (t.get("user") or {}).get("screen_name", "")
    return _ok(f"post by @{user}", "\n".join(lines), url, f"@{user} on X")


def _x_oembed(post_id: str, url: str) -> dict | None:
    """The embed code's blockquote — the post's text when the richer endpoint fails."""
    try:
        data = net.request("reach", "X", "GET", X_OEMBED,
                           params={"url": f"https://twitter.com/i/status/{post_id}", "omit_script": "true",
                                   "dnt": "true"}, record=False).json()
    except net.IntegrationError:
        return None
    from bs4 import BeautifulSoup

    text = BeautifulSoup(data.get("html") or "", "lxml").get_text("\n", strip=True)
    if not text:
        return None
    return _ok(f"post by {data.get('author_name', '')}", f"{data.get('author_name', '')} on X\n{text}", url)


# ── YouTube ──────────────────────────────────────────────────────────────────
_YT_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtube-nocookie.com",
             "www.youtube-nocookie.com"}
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YT_PATH = re.compile(r"^/(?:shorts|live|embed|v)/([A-Za-z0-9_-]{11})")
YT_OEMBED = "https://www.youtube.com/oembed"
PARAGRAPH_S = 30


def _youtube_id(host: str, parts) -> str | None:
    if host in ("youtu.be", "www.youtu.be"):
        vid = parts.path.strip("/").split("/")[0]
        return vid if _YT_ID.match(vid) else None
    if host not in _YT_HOSTS:
        return None
    if parts.path == "/watch":
        vid = (parse_qs(parts.query).get("v") or [""])[0]
        return vid if _YT_ID.match(vid) else None
    m = _YT_PATH.match(parts.path)
    return m.group(1) if m else None


def _stamp(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def captions(video_id: str) -> tuple[str, list[tuple[float, float, str]]]:
    """(language note, [(from, to, words)]). Raises the library's own errors."""
    from youtube_transcript_api import NoTranscriptFound, YouTubeTranscriptApi

    listing = YouTubeTranscriptApi().list(video_id)
    try:
        chosen = listing.find_transcript(["en", "en-US", "en-GB"])
    except NoTranscriptFound:
        chosen = next(iter(listing))
    kind = "auto-generated" if getattr(chosen, "is_generated", False) else "captions"
    return f"{getattr(chosen, 'language', '') or getattr(chosen, 'language_code', '')} {kind}".strip(), \
        [(s.start, s.start + s.duration, s.text.replace("\n", " ").strip()) for s in chosen.fetch().snippets]


def paragraphs(said: "list[tuple[float, float, str]]", every: float = PARAGRAPH_S) -> list[str]:
    """Words with their times, a paragraph for each `every` seconds."""
    out: list[str] = []
    start, words = None, []
    for begins, ends, text in said:
        if start is None:
            start = begins
        words.append(text)
        if ends - start >= every:
            out.append(f"[{_stamp(start)}] {' '.join(w for w in words if w)}")
            start, words = None, []
    if words:
        out.append(f"[{_stamp(start or 0)}] {' '.join(w for w in words if w)}")
    return out


def transcript(video_id: str) -> tuple[str, str]:
    """(language note, timestamped text). Raises the library's own errors."""
    language, said = captions(video_id)
    return language, "\n\n".join(paragraphs(said))


def _youtube(host: str, parts, ctx) -> dict | None:
    video_id = _youtube_id(host, parts)
    if not video_id:
        return None
    url = f"https://www.youtube.com/watch?v={video_id}"
    try:
        meta = net.request("reach", "YouTube", "GET", YT_OEMBED, params={"url": url, "format": "json"},
                           record=False).json()
    except net.IntegrationError as exc:
        if exc.auth or "404" in str(exc) or "403" in str(exc):
            return _err("video unavailable", "YouTube says this video is private, removed or doesn't exist.")
        meta = {}
    title = meta.get("title") or video_id
    head = f"# {title}\n{url}\nChannel: {meta.get('author_name', 'unknown')}"

    try:
        from youtube_transcript_api import CouldNotRetrieveTranscript
    except ImportError:
        return _ok(title, head + "\n\nTranscripts can't be read on this install (youtube-transcript-api is "
                                 "missing).", url, title)
    try:
        language, text = transcript(video_id)
    except CouldNotRetrieveTranscript as exc:
        reason = type(exc).__name__
        why = {
            "TranscriptsDisabled": "its owner turned captions off",
            "NoTranscriptFound": "it has no captions in any language",
            "VideoUnavailable": "the video is unavailable",
            "AgeRestricted": "it is age-restricted",
            "RequestBlocked": "YouTube is blocking caption requests from this network right now",
            "IpBlocked": "YouTube is blocking caption requests from this network right now",
        }.get(reason, f"YouTube refused ({reason})")
        return _ok(f"{title} (no transcript)", f"{head}\n\nThere is no transcript to read: {why}. Say so rather "
                                                "than guessing what the video says from its title.", url, title)
    except Exception as exc:  # the library speaks to YouTube over its own HTTP stack
        log.info("youtube transcript failed for %s: %s", video_id, exc)
        return _ok(f"{title} (no transcript)", f"{head}\n\nThe transcript couldn't be fetched "
                                                f"({type(exc).__name__}). Say so; don't guess.", url, title)
    return _ok(f"{title} — transcript", f"{head}\nTranscript ({language}):\n\n{text}", url, title)


# ── GitHub ───────────────────────────────────────────────────────────────────
_GH_NAME = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
_GH_RESERVED = {"orgs", "settings", "topics", "marketplace", "explore", "notifications", "sponsors",
                "features", "about", "pricing", "login", "join", "search", "trending", "collections",
                "apps", "codespaces", "issues", "pulls", "new", "organizations"}


def _github(host: str, parts, ctx) -> dict | None:
    if host not in ("github.com", "www.github.com"):
        return None
    segs = [s for s in parts.path.split("/") if s]
    if len(segs) < 2 or segs[0] in _GH_RESERVED or not all(_GH_NAME.match(s) for s in segs[:2]):
        return None
    from . import github

    repo = f"{segs[0]}/{segs[1].removesuffix('.git')}"
    rest = segs[2:]
    try:
        if not rest:
            return github._read_repo({"repo": repo}, ctx)
        if rest[0] in ("issues", "pull") and len(rest) >= 2 and rest[1].isdigit():
            return github._read_issue({"repo": repo, "number": int(rest[1])}, ctx)
        if rest[0] in ("blob", "tree") and len(rest) >= 2:
            args = {"repo": repo, "ref": rest[1]}
            if len(rest) > 2:
                args["path"] = "/".join(rest[2:])
            return github._read_repo(args, ctx)
    except net.IntegrationError as exc:
        # Unauthenticated, the API allows 60 calls an hour per address, and a
        # busy afternoon spends them. Measured 2026-11-23: "how many stars does
        # psf/requests have" failed three ways (API 403, rate limit, search)
        # while github.com itself served the page fine. A repo that does not
        # exist is still reported as missing.
        page_has_it = not rest or rest[0] in ("blob", "tree")
        if "404" in str(exc) or "doesn't exist" in str(exc) or not page_has_it:
            return catalog.failure(exc)
        log.info("github api failed, reading the page instead: %s", exc)
        return _github_page(repo, parts.geturl())
    return None


_GH_COUNT = r"(\d[\d.,]*k?)\s*</strong>\s*{}"


def _github_page(repo: str, url: str) -> dict:
    """A repository read from its public page: description, stars, forks and
    the README, which is what the page shows without the API."""
    from .text import html_to_text

    try:
        resp, body = net.fetch_public(url, max_bytes=3_000_000)
    except net.IntegrationError as exc:
        return catalog.failure(exc)
    if resp.status_code == 404:
        return _err("repository not found", f"github.com/{repo} doesn't exist, or it is private.")
    page = body.decode("utf-8", "replace")
    title, readme = html_to_text(page)
    desc = re.search(r'<meta name="description" content="([^"]*)"', page)
    description = htmllib.unescape(desc.group(1)).split(" Contribute to ")[0] if desc else ""
    stars = re.search(r'"stargazerCount":\s*(\d+)', page)
    stars_text = f"{int(stars.group(1)):,}" if stars else (
        (re.search(_GH_COUNT.format("stars?"), page) or [None, "unknown"])[1])
    forks = re.search(_GH_COUNT.format("forks?"), page)
    head = [f"# {repo}", url, description,
            f"Stars: {stars_text} · Forks: {forks.group(1) if forks else 'unknown'}",
            "(read from the github.com page; the GitHub API was unavailable)", "", readme]
    return _ok(f"{repo}: {stars_text} stars", "\n".join(h for h in head if h is not None), url, title)


# ── feeds ────────────────────────────────────────────────────────────────────
FEED_TYPES = {"application/rss+xml", "application/atom+xml", "application/rdf+xml", "application/feed+json"}
MAX_ENTRIES = 20


def looks_like_feed(ctype: str, body: bytes) -> bool:
    if ctype in FEED_TYPES:
        return True
    # Feeds are often served under a generic type — blog.python.org's Atom
    # feed arrives as application/octet-stream — so those are sniffed too.
    if ctype in ("application/xml", "text/xml", "", "application/octet-stream", "text/plain") \
            or ctype.endswith("+xml"):
        head = body[:600].lstrip().lower()
        return b"<rss" in head or b"<feed" in head or b"<rdf:rdf" in head
    return False


_FEED_ROOT = re.compile(rb"<(?:[\w-]{1,20}:)?(?:rss|feed|rdf|channel)\b", re.I)
_XML_ENCODING = re.compile(rb"""encoding=["']([\w.-]{1,40})["']""")
_WIDE = ((b"\xff\xfe\0\0", "utf-32"), (b"\0\0\xfe\xff", "utf-32"), (b"\xff\xfe", "utf-16"), (b"\xfe\xff", "utf-16"),
         (b"<\0\0\0", "utf-32-le"), (b"\0\0\0<", "utf-32-be"), (b"<\0", "utf-16-le"), (b"\0<", "utf-16-be"))


def _from_its_root(body: bytes) -> bytes:
    """A feed from its first element on, saying only which encoding it is in; empty if it has none.

    What stands before that (declarations, a doctype, entities) feedparser reads with patterns that
    go over it again from every position. A 2 MB feed made of them held Python for hours, and with it
    every other request, since a pattern at work lets no other thread run.
    """
    body = body.lstrip()
    for mark, encoding in _WIDE:
        if body.startswith(mark):
            body = body.decode(encoding, "replace").lstrip("\ufeff").encode()
            named = b"utf-8"
            break
    else:
        body = body.removeprefix(b"\xef\xbb\xbf")
        found = _XML_ENCODING.search(body[:300]) if body.startswith(b"<?") else None
        named = found[1] if found else b""
    root = _FEED_ROOT.search(body)
    if root is None:
        return b""
    says = b' encoding="' + named + b'"' if named else b""
    return b'<?xml version="1.0"' + says + b"?>\n" + body[root.start():]


def read_feed(body: bytes, url: str) -> dict:
    import feedparser

    feed = feedparser.parse(_from_its_root(body))
    if not feed.entries and (feed.bozo or not feed.feed):
        return _err("not a readable feed", f"{url} looked like a feed but couldn't be parsed.")
    title = htmllib.unescape(feed.feed.get("title", "") or url)
    lines = [f"# {title}", feed.feed.get("link", url), feed.feed.get("subtitle", ""), ""]
    for i, e in enumerate(feed.entries[:MAX_ENTRIES], 1):
        stamp = e.get("published") or e.get("updated") or ""
        summary = fragment_to_markdown(e.get("summary", "") or "")[:400]
        lines.append(f"{i}. {htmllib.unescape(e.get('title', '(untitled)'))}{f' — {stamp}' if stamp else ''}\n"
                     f"   {e.get('link', '')}" + (f"\n   {summary}" if summary else ""))
    if len(feed.entries) > MAX_ENTRIES:
        lines.append(f"\n… {len(feed.entries) - MAX_ENTRIES} older entries not shown.")
    return _ok(f"{title} ({len(feed.entries)} entries)", "\n".join(lines), url, title)
