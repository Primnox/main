"""The web: search it, and read a page.

On by default, because a model that can't look anything up answers from
training data with the confidence of someone who just checked — and off with
one switch, because every search sends the query to a search engine and every
fetch tells a website this device asked. Settings says both.

Search needs no account: DuckDuckGo's results via `ddgs`. A Brave Search API
key, if given, is used instead — it is an official API with a free tier, so it
doesn't break when a scraped page changes shape.
"""
from __future__ import annotations

import codecs
import json
import logging
import re
import time
from urllib.parse import urlsplit

from ..chat import ephemeral
from ..settings import models as settings_store
from ..tools.registry import LOW, ToolContext, ToolSpec, register
from . import blood, catalog, net, reach, store
from .text import cap, html_to_text, is_bot_check

log = logging.getLogger("primnox2.integrations.web")

ID, NAME = "web", "Web"
_SETTING = "integrations.web.enabled"
MAX_FETCH_BYTES = 5 * 1024 * 1024
# Tried in order until one returns results (see _search_results).
SEARCH_BACKENDS = ("auto", "yahoo", "duckduckgo", "brave", "mojeek", "bing", "google")
SEARCH_BUDGET_S = 40.0


def enabled() -> bool:
    return bool(settings_store._read(_SETTING, True))


def _set_enabled(value: bool) -> None:
    settings_store._write(_SETTING, bool(value))


def _connect(fields: dict) -> tuple[str | None, dict]:
    key = fields.get("brave_key", "")
    if key:
        _brave(key, "primnox", 1)            # proves the key before keeping it
        store.set_secret(ID, "brave_key", key)
    _set_enabled(True)
    return None, {}


def _test() -> None:
    _search_results("primnox", 1)


def _state() -> dict:
    on = enabled()
    brave = bool(store.get_secret(ID, "brave_key")) if on else False
    return {"connected": on, "status": "connected" if on else "disconnected",
            "account": "Brave Search" if brave else ("DuckDuckGo" if on else None),
            "config": {"brave": brave}}


catalog.register(catalog.Connector(
    id=ID, name=NAME, auth="none", state=_state,
    description="Search the web and read pages.",
    reads="Search results for queries Primnox writes, and the text of public web pages it opens. Queries go to the "
          "search engine and page requests go to each website; nothing from your conversations is sent otherwise.",
    fields=[catalog.Field(
        key="brave_key", label="Brave Search API key", secret=True, optional=True, placeholder="BSA…",
        help="Optional. Without one, searches use DuckDuckGo.",
    )],
    setup=[
        catalog.Step("Optional: for a dependable search API, open the Brave Search API dashboard and subscribe to the "
                     "free plan.", "https://api-dashboard.search.brave.com/app/keys"),
        catalog.Step("Create an API key under API Keys and paste it here."),
    ],
    connect=_connect, test=_test,
    disconnect=lambda: (_set_enabled(False), store.delete_secret(ID, "brave_key")),
))


def _available() -> bool:
    return enabled()


# ── search ───────────────────────────────────────────────────────────────────
def _brave(key: str, query: str, limit: int) -> list[dict]:
    resp = net.request(ID, "Brave Search", "GET", "https://api.search.brave.com/res/v1/web/search",
                       headers={"X-Subscription-Token": key, "Accept": "application/json"},
                       params={"q": query, "count": limit}, record=False)
    results = (resp.json().get("web") or {}).get("results") or []
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("description", "")}
            for r in results]


def _search_results(query: str, limit: int) -> list[dict]:
    key = store.get_secret(ID, "brave_key")
    if key:
        return _brave(key, query, limit)
    try:
        from ddgs import DDGS
    except ImportError as exc:
        raise net.IntegrationError("Web search isn't installed on this device (the ddgs package is missing).") from exc
    # One engine at a time until one answers. Measured 2026-11-23: during a
    # run of searches, "auto" raised DDGSException three times and the turns
    # were left with nothing, while asked one by one duckduckgo, brave, mojeek
    # and google said "No results" (they were blocking) and yahoo answered.
    # ddgs gives a block and an empty result the same message, so "No results"
    # moves on to the next engine rather than being believed at once.
    last: Exception | None = None
    started = time.monotonic()
    for backend in SEARCH_BACKENDS:
        if time.monotonic() - started > SEARCH_BUDGET_S:
            break
        try:
            rows = DDGS(timeout=10).text(query, max_results=limit, backend=backend) or []
        except Exception as exc:
            last = exc
            log.info("web search via %s failed: %s", backend, exc)
            continue
        # Some answers carry the engine's own relative redirect (`/go/v1/…`)
        # instead of the page's address, which nothing can open.
        usable = [{"title": r.get("title", ""), "url": r["href"], "snippet": r.get("body", "")}
                  for r in rows if str(r.get("href", "")).startswith(("http://", "https://"))]
        if usable:
            return usable
    if last is None or "No results" in str(last):
        return []
    raise net.IntegrationError(f"The search engine didn't return results ({type(last).__name__}). "
                               "Try again, or rephrase the query.") from last


def _web_search(args: dict, ctx: ToolContext) -> dict:
    if not enabled():
        return _off()
    query = str(args["query"]).strip()
    limit = max(1, min(int(args.get("limit") or 6), 10))
    try:
        results = _search_results(query, limit)
    except net.IntegrationError as exc:
        return catalog.failure(exc)
    if not results:
        return {"status": "success", "summary": "no results", "output": f"No results for {query!r}."}
    lines = [f"{i}. {r['title']}\n   {r['url']}\n   {r.get('snippet') or ''}" for i, r in enumerate(results, 1)]
    return {"status": "success", "summary": f"{len(results)} results",
            "output": "\n".join(lines) + "\n\nOpen a result with fetch_url before relying on what it says.",
            # The snippet too, bounded: the chat shows it when a reply's link
            # to this page is hovered (tracker 1.15).
            "links": [{"title": r["title"], "url": r["url"], "snippet": (r.get("snippet") or "")[:300]}
                      for r in results]}


register(ToolSpec(
    name="web_search", group=ID, available=_available, danger=LOW, handler=_web_search,
    description="Search the web. Use it for anything current, or anything you would otherwise be guessing at.",
    parameters={
        "query": {"type": "string", "required": True, "description": "What to search for, as you'd type it."},
        "limit": {"type": "integer", "required": False},
    },
))


# ── fetch ────────────────────────────────────────────────────────────────────
def _off() -> dict:
    return {"status": "error", "summary": "web access is off",
            "output": "Web access is switched off in Settings › Integrations. Tell the user; don't guess what the "
                      "page would say."}


# Codecs Python has that no page is written in. Reading 5 MB as punycode takes over an hour.
_NEVER_A_PAGE = {"punycode", "idna", "unicode-escape", "raw-unicode-escape", "undefined"}


def _charset(resp) -> str:
    # Read from the header, not `resp.encoding`: on a streamed response httpx
    # would sniff the body to guess, and the body was already consumed.
    for part in resp.headers.get("content-type", "").split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value:
            try:
                "".encode(value.strip('"'))
                if codecs.lookup(value.strip('"')).name not in _NEVER_A_PAGE:
                    return value.strip('"')
            except (LookupError, UnicodeError, ValueError):
                pass
            break
    return "utf-8"


def _fetch_url(args: dict, ctx: ToolContext) -> dict:
    if not enabled():
        return _off()
    url = str(args["url"]).strip()
    if url.lower().startswith("file:"):
        # Measured: "file:///C:/Users/…/Documents/cua_scn/note.txt" was refused
        # as "only http and https". The user meant their own file, so read it
        # the way read_file would, under the same folder rules.
        from urllib.parse import urlsplit
        from urllib.request import url2pathname
        from ..tools import files
        return files._read_file({"path": url2pathname(urlsplit(url).path)}, ctx)
    if "://" not in url:
        url = "https://" + url

    # Stack Exchange, Reddit, X, YouTube and GitHub each have a reader of their
    # own (integrations/reach.py) that returns the thread, the post or the
    # transcript instead of the page's chrome. Anything else is read as a page.
    site = reach.read_site(url, ctx)
    if site is not None:
        return site

    try:
        resp, body = net.fetch_public(url, max_bytes=MAX_FETCH_BYTES)
    except net.IntegrationError as exc:
        return catalog.failure(exc)
    final = str(resp.url)
    ctype = resp.headers.get("content-type", "").split(";")[0].strip().lower()
    if resp.status_code >= 400:
        page = body.decode(_charset(resp), "replace") if body else ""
        title = ""
        if "html" in ctype:
            title = (re.search(r"<title[^>]*>(.*?)</title>", page[:20_000], re.I | re.S) or [None, ""])[1].strip()
        if is_bot_check(title, page, resp.headers):
            return _bot_check(final)
        return {"status": "error", "summary": f"HTTP {resp.status_code}",
                "output": f"{final} answered HTTP {resp.status_code}; there is no page to read."}
    link = [{"title": "", "url": final}]

    feed_url = final.lower().rstrip("/").endswith((".rss", "/feed", "/rss", ".atom", ".xml"))
    if reach.looks_like_feed(ctype, body) or (feed_url and "html" not in ctype and body.lstrip()[:1] == b"<"):
        return reach.read_feed(body, final)

    if ctype in ("text/html", "application/xhtml+xml") or (not ctype and body.lstrip()[:1] == b"<"):
        page = body.decode(_charset(resp), "replace")
        title, text = html_to_text(page)
        if is_bot_check(title, page, resp.headers):
            return _bot_check(final)
        link[0]["title"] = title
        if not text:
            return {"status": "success", "summary": "no readable text", "links": link,
                    "output": f"{final} loaded, but has no readable text — it is probably built by JavaScript."
                              + (" look_at_page opens it in a browser." if blood.can() else "")}
        text = _focus(text, page, url, args.get("find"))
        return {"status": "success", "summary": title or final, "links": link,
                "output": _capped(f"# {title}\n{final}\n\n{text}" if title else f"{final}\n\n{text}")}

    if ctype.startswith("text/") or ctype in ("application/json", "application/xml", "application/rss+xml"):
        text = body.decode(_charset(resp), "replace")
        if ctype == "application/json":
            try:
                text = json.dumps(json.loads(text), indent=2)
            except (ValueError, RecursionError):
                pass
        text = _focus(text, "", url, args.get("find"))
        return {"status": "success", "summary": f"{ctype}, {len(body):,} bytes", "links": link,
                "output": _capped(text)}

    if ctype == "application/pdf" or final.lower().endswith(".pdf"):
        from ..assets import service as assets

        name = final.rstrip("/").rsplit("/", 1)[-1] or "download.pdf"
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        if ephemeral.is_incognito(ctx.conversation_id):
            text = _focus(assets.text_without_keeping(body, name), "", url, args.get("find"))
            if not text:
                return {"status": "error", "summary": f"no text in {name}", "links": link,
                        "output": f"{name} has no text that can be read: it may be a scan. An incognito chat keeps no files, "
                                  "so it wasn't saved either."}
            return {"status": "success", "summary": f"read {name}", "links": link,
                    "output": _capped(f"An incognito chat keeps no files, so {name} was read and not saved. "
                                      f"Its text:\n\n{text}")}
        asset = assets.ingest_bytes(body, name, source="tool_output",
                                    conversation_id=ctx.conversation_id, turn_id=ctx.turn_id)
        # Extraction runs in the background. Most PDFs a user asks to read
        # finish in a second or two, so wait briefly and hand the text over
        # with the download. Measured 2026-11-24 (RV-010): "download … and tell
        # me what's written in it" ended "its text is still being extracted, I
        # can't tell you yet", on a 1-page PDF that was ready a moment later.
        text = _wait_for_text(assets, asset["id"])
        if text:
            return {"status": "success", "summary": f"PDF saved as {name}", "links": link,
                    "output": _capped(f"The PDF was downloaded into Primnox's Library as {name} (asset "
                                      f"{asset['id']}), not into the user's own folders; the user opens it "
                                      f"from Library in the sidebar. Find it again later with search_assets. "
                                      f"Its text:\n\n{text}")}
        return {"status": "success", "summary": f"PDF saved as {name}", "links": link,
                "output": f"The PDF was downloaded into Primnox's Library as {name} (asset {asset['id']}), not into "
                          "the user's own folders; the user opens it from Library in the sidebar. Its text is "
                          "extracted in the background: read it with read_asset and that id, and find it again "
                          "later with search_assets."}

    return {"status": "error", "summary": f"not a readable page ({ctype or 'unknown type'})", "links": link,
            "output": f"{final} is {ctype or 'an unknown type'}, which can't be read as text."}


FIND_WINDOW = 900   # characters shown either side of a `find` match
FIND_MAX = 5        # matches shown


def _focus(text: str, page: str, url: str, find) -> str:
    """The part of a long page the caller asked for.

    Measured 2026-11-23: the pathlib docs convert to 82,708 characters and
    with_suffix's entry starts at 24,555, past the 12,000 shown. The model
    asked for ".../pathlib.html#pathlib.PurePath.with_suffix" and got the same
    first 12,000 again. A #fragment now starts the text at that element, and
    `find` returns the passages around a phrase.
    """
    needle = str(find or "").strip()
    if needle:
        low, key = text.lower(), needle.lower()
        spans: list[list[int]] = []
        start = 0
        while len(spans) < FIND_MAX:
            i = low.find(key, start)
            if i < 0:
                break
            a, b = max(0, i - FIND_WINDOW), min(len(text), i + len(key) + FIND_WINDOW)
            if spans and a <= spans[-1][1]:
                spans[-1][1] = b          # overlapping windows become one passage
            else:
                spans.append([a, b])
            start = i + len(key)
        if not spans:
            return f"{needle!r} does not appear on this page.\n\n{text}"
        return (f"{needle!r} appears {low.count(key)} time(s); the passages around the first ones:\n\n"
                + "\n\n…\n\n".join(text[a:b] for a, b in spans))
    fragment = urlsplit(url).fragment
    if fragment and page:
        from bs4 import BeautifulSoup

        soup = BeautifulSoup(page, "lxml")
        el = soup.find(id=fragment) or soup.find(attrs={"name": fragment})
        words = re.findall(r"\w+", el.get_text(" ", strip=True))[:6] if el is not None else []
        if words:
            m = re.search(r"\W+".join(map(re.escape, words)), text)
            if m:
                return f"(from #{fragment})\n\n" + text[max(0, m.start() - 200):]
    return text


PDF_TEXT_WAIT_S = 8.0


def _wait_for_text(assets, asset_id: str) -> str:
    """The extracted text of a just-saved asset, waiting up to PDF_TEXT_WAIT_S
    for background extraction; "" if it is not ready by then (or failed)."""
    from ..storage import db
    deadline = time.monotonic() + PDF_TEXT_WAIT_S
    while time.monotonic() < deadline:
        a = assets.get(asset_id) or {}
        if a.get("status") == "ready":
            rows = db.connect().execute(
                "SELECT text FROM asset_chunks WHERE asset_id=? ORDER BY ordinal", (asset_id,)).fetchall()
            return "\n".join(r[0] for r in rows).strip()
        if a.get("status") in ("failed", "error"):
            return ""
        time.sleep(0.25)
    return ""


def _capped(text: str) -> str:
    out = cap(text)
    if out != text:
        out += (" To read a later part, call fetch_url again with find='<a phrase from it>', "
                "or with the link's #section.")
    return out


def _bot_check(url: str) -> dict:
    return {"status": "error", "summary": "the site asked for a browser check",
            "output": f"{url} answered with a \"checking your browser\" page instead of its content. Pages are "
                      "read directly from this computer, and this site only serves people in a full browser. "
                      "Do not retry fetch_url on it. web_search may find the same text elsewhere; if the user "
                      "has the page open in their browser, read_window on that window reads what they see."}


register(ToolSpec(
    name="fetch_url", group=ID, available=_available, danger=LOW, handler=_fetch_url,
    description=("Open a link and read it: any web page, PDF, text file or RSS/Atom feed. It reads these "
                 "sites properly — Stack Overflow and other Stack Exchange sites (question with ranked "
                 "answers), Reddit threads and subreddits, X/Twitter posts, YouTube videos (the transcript), "
                 "and GitHub repos, files, issues and pull requests. Use it on any link the user shares."),
    parameters={"url": {"type": "string", "required": True, "description": "The full address, e.g. from web_search."},
                "find": {"type": "string", "required": False,
                         "description": "A word or phrase: return the parts of a long page around it, "
                                        "instead of the start of the page."}},
))


# ── look ─────────────────────────────────────────────────────────────────────
def _look_at_page(args: dict, ctx: ToolContext) -> dict:
    """The page in a browser (blood.py): its picture for the model and the chat, and its words once its scripts have run."""
    if not enabled():
        return _off()
    url = str(args["url"]).strip()
    if "://" not in url:
        url = "https://" + url
    try:
        net._check_public(url)
        part = int(args.get("part") or 1)
    except net.IntegrationError as exc:
        return catalog.failure(exc)
    except (TypeError, ValueError):
        part = 1
    try:
        seen = blood.look(url, part, ctx.should_cancel)
    except blood.CantLook as exc:
        return {"status": "error", "summary": "the page couldn't be shown", "output": f"{exc} fetch_url may still read its words."}
    if is_bot_check(seen.title, seen.words[:20_000], {}):
        return _bot_check(seen.url)

    from ..chat import turns
    from ..context import images, service as context
    name = (re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", seen.title).strip()[:80] or urlsplit(seen.url).hostname or "page") + ".jpg"
    ref = None
    if not ephemeral.is_incognito(ctx.conversation_id):
        from ..assets import service as assets
        try:
            ref = assets.ingest_bytes(seen.picture, name, source="screenshot", conversation_id=ctx.conversation_id, turn_id=ctx.turn_id)["id"]
        except assets.NotKept as exc:
            log.info("the picture of a page wasn't kept: %s", exc)
    profile = turns.model_profile_of_turn(ctx.turn_id) if ctx.turn_id else None
    looks = images.may_look(*context.provider_for(profile or turns.model_profile_of(ctx.conversation_id)), ctx.conversation_id)
    picture = images.of_bytes(seen.picture, name) if looks else None
    where = f"part {seen.part} of {seen.parts}" if seen.parts > 1 else "all of it"
    says = f"{seen.title or seen.url}, {where}"
    about = (f"A picture of the page ({where}) follows, for you to look at." if picture else
             "You can't be shown the picture of it: this model reads words only, or the Privacy Mirror keeps pictures on this computer. Never say how the page looks.")
    about += (" The user sees the picture in the chat." if ref else "")
    about += (f" For what is further down, call look_at_page again with part {seen.part + 1}." if seen.part < seen.parts else "")
    return {"status": "success", "summary": seen.title or seen.url, "links": [{"title": seen.title, "url": seen.url}], "result_ref": ref,
            "output": f"# {seen.title}\n{seen.url}\n\n{about}\n\nIts words:\n\n" + cap(_focus(seen.words, "", url, args.get("find")) or "(none)"),
            **({"pictures": [[says, picture]]} if picture else {})}


register(ToolSpec(
    name="look_at_page", group=ID, available=lambda: _available() and blood.can(), danger=LOW, handler=_look_at_page,
    description=("Open a web page in a browser and look at it: a picture of the page as a person sees it, which the user gets too, and its words once its "
                 "scripts have run. For how a page looks, a screenshot of it, or one where fetch_url found no text. To only read, use fetch_url."),
    parameters={"url": {"type": "string", "required": True, "description": "The full address."},
                "part": {"type": "integer", "required": False, "description": "Which part of a long page to see, 1 at the top."},
                "find": {"type": "string", "required": False, "description": "A word or phrase: return the words around it instead of the start of the page."}},
))
