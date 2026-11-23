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

import json
import logging
import re

from ..settings import models as settings_store
from ..tools.registry import LOW, ToolContext, ToolSpec, register
from . import catalog, net, reach, store
from .text import cap, html_to_text, is_bot_check

log = logging.getLogger("primnox2.integrations.web")

ID, NAME = "web", "Web"
_SETTING = "integrations.web.enabled"
MAX_FETCH_BYTES = 5 * 1024 * 1024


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
    try:
        rows = DDGS(timeout=15).text(query, max_results=limit) or []
    except Exception as exc:
        # ddgs raises its own exception types for "no results" and for blocks;
        # neither is worth a traceback, and "no results" is not a failure.
        if "No results" in str(exc):
            return []
        log.info("web search failed: %s", exc)
        raise net.IntegrationError(f"The search engine didn't return results ({type(exc).__name__}). "
                                   "Try again, or rephrase the query.") from exc
    return [{"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")} for r in rows]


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
    lines = [f"{i}. {r['title']}\n   {r['url']}\n   {r['snippet']}" for i, r in enumerate(results, 1)]
    return {"status": "success", "summary": f"{len(results)} results",
            "output": "\n".join(lines) + "\n\nOpen a result with fetch_url before relying on what it says.",
            "links": [{"title": r["title"], "url": r["url"]} for r in results]}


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


def _charset(resp) -> str:
    # Read from the header, not `resp.encoding`: on a streamed response httpx
    # would sniff the body to guess, and the body was already consumed.
    for part in resp.headers.get("content-type", "").split(";")[1:]:
        key, _, value = part.strip().partition("=")
        if key.lower() == "charset" and value:
            try:
                "".encode(value.strip('"'))
                return value.strip('"')
            except LookupError:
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
            title = (re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S) or [None, ""])[1].strip()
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
                    "output": f"{final} loaded, but has no readable text — it is probably built by JavaScript."}
        return {"status": "success", "summary": title or final, "links": link,
                "output": cap(f"# {title}\n{final}\n\n{text}" if title else f"{final}\n\n{text}")}

    if ctype.startswith("text/") or ctype in ("application/json", "application/xml", "application/rss+xml"):
        text = body.decode(_charset(resp), "replace")
        if ctype == "application/json":
            try:
                text = json.dumps(json.loads(text), indent=2)
            except ValueError:
                pass
        return {"status": "success", "summary": f"{ctype}, {len(body):,} bytes", "links": link,
                "output": cap(text)}

    if ctype == "application/pdf" or final.lower().endswith(".pdf"):
        from ..assets import service as assets

        name = final.rstrip("/").rsplit("/", 1)[-1] or "download.pdf"
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        asset = assets.ingest_bytes(body, name, source="tool_output",
                                    conversation_id=ctx.conversation_id, turn_id=ctx.turn_id)
        return {"status": "success", "summary": f"PDF saved as {name}", "links": link,
                "output": f"The PDF was downloaded and saved as asset {asset['id']} ({name}). Its text is extracted "
                          f"in the background — read it with read_asset and that id."}

    return {"status": "error", "summary": f"not a readable page ({ctype or 'unknown type'})", "links": link,
            "output": f"{final} is {ctype or 'an unknown type'}, which can't be read as text."}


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
    parameters={"url": {"type": "string", "required": True, "description": "The full address, e.g. from web_search."}},
))
