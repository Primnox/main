"""Turning what services return into text a model can read."""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone
from functools import lru_cache

# Pages come from anywhere, and one can be built to be slow to read. Two things keep it from holding
# the app: no pattern here (or in markdownify, hence _shorten_gaps) looks at a run of spaces again
# from each of its positions, since a pattern at work stops every other thread too (2 MB of spaces in
# a <pre> froze the whole service), and markdown stops after this long, leaving the plain words.
MARKDOWN_S = 10.0
_LONG_GAP = re.compile(r"(?<![ \t\r\n])[ \t\r\n]{300,}")
_LINE_END_SPACES = re.compile(r"(?<![ \t])[ \t]+\n")
_BLANK_LINES = re.compile(r"\n{3,}")

# Enough for an email thread, a README or an article; a result beyond this is
# almost always a page of navigation chrome or a log, and the model is better
# served by being told to narrow the request than by the tail of it.
MAX_CHARS = 12_000


def cap(text: str, limit: int = MAX_CHARS) -> str:
    text = text or ""
    if len(text) <= limit:
        return text
    return text[:limit].rstrip() + f"\n\n… {len(text) - limit:,} more characters not shown."


def html_to_text(html: str, *, markdown: bool = True) -> tuple[str, str]:
    """(title, readable text) from an HTML document.

    Scripts, styles and the page's navigation furniture go first; then the
    `<article>` or `<main>` if the page marks one, since that is where the
    author put the content. Markdown keeps headings, lists and links, which a
    model uses to find its way around a long page.
    """
    from bs4 import BeautifulSoup

    until = time.monotonic() + MARKDOWN_S
    soup = BeautifulSoup(html, "lxml")
    title = (soup.title.get_text(strip=True) if soup.title else "") or ""
    for tag in soup(["script", "style", "noscript", "template", "svg", "iframe", "form",
                     "nav", "footer", "aside"]):
        tag.decompose()
    for tag in soup.select('[role="navigation"], [role="banner"], [role="search"], [role="contentinfo"]'):
        tag.decompose()
    _shorten_gaps(soup)
    _drop_language_menus(soup, until)
    roots = _content_roots(soup, until)
    if markdown:
        # Underscores unescaped: "with\_suffix" is how markdownify writes the
        # identifier, so searching a docs page for with_suffix missed its own
        # heading and a #fragment could not be found (2026-11-23).
        text = "\n\n---\n\n".join(_markdown(r, until, escape_underscores=False) for r in roots)
    else:
        text = "\n\n".join(r.get_text("\n") for r in roots)
    return title, _tidy(text)


def _tidy(text: str) -> str:
    return _BLANK_LINES.sub("\n\n", _LINE_END_SPACES.sub("\n", text)).strip()


def _shorten_gaps(soup) -> None:
    for words in soup.find_all(string=_LONG_GAP):
        words.replace_with(type(words)(_LONG_GAP.sub(lambda gap: gap[0][:300], words)))


class _TookTooLong(Exception):
    pass


@lru_cache(maxsize=1)
def _converter():
    from markdownify import MarkdownConverter

    class Converter(MarkdownConverter):
        until = 0.0

        def process_tag(self, node, parent_tags=None):
            if time.monotonic() > self.until:
                raise _TookTooLong
            return super().process_tag(node, parent_tags=parent_tags)

    return Converter


def _markdown(node, until: float, **options) -> str:
    """`node` as markdown, or as its bare words when it is nested too deeply or takes too long."""
    converter = _converter()(heading_style="ATX", strip=["img"], **options)
    converter.until = until
    try:
        return converter.convert_soup(node)
    except (_TookTooLong, RecursionError):
        return node.get_text("\n")


def _drop_language_menus(soup, until: float) -> None:
    """Remove "read this page in another language" menus.

    Measured 2026-11-22: fetch_url on en.wikipedia.org/wiki/Alan_Turing showed
    12,000 characters that were all the 164-entry language menu, which sits
    inside `<main>`; the article itself was cut off, unseen. Such menus mark
    every link with `hreflang` or `lang` (164 of 164 there), which content lists
    do not. Dropping link-dense lists in general was tried and rejected: on
    "List of programming languages" it removed the E, O and S sections.
    """
    # Counted from the links up: asking every list for its links read lists nested 3,000 deep 3,000 times.
    counts: dict[int, list[int]] = {}
    for a in soup.find_all("a"):
        if time.monotonic() > until:
            return
        tagged = bool(a.get("hreflang") or a.get("lang"))
        for block in a.parents:
            if block.name in ("ul", "ol"):
                count = counts.setdefault(id(block), [0, 0])
                count[0] += 1
                count[1] += tagged
    for block in soup.find_all(["ul", "ol"]):
        links, tagged = counts.get(id(block), (0, 0))
        if links >= 10 and tagged / links >= 0.8 and not getattr(block, "decomposed", False):
            block.decompose()


def _content_roots(soup, until: float) -> list:
    """Where the page's own words are.

    A forum thread (XDA, XenForo, Discourse) marks every post as its own
    `<article>`; taking only the first kept the opening post and dropped the
    whole discussion. So every top-level article is kept. A page with no
    article or main element falls back to the block holding the most paragraph
    text, rather than the whole body with its menus.
    """
    articles = [a for a in soup.find_all("article") if a.find_parent("article") is None]
    if articles:
        return articles
    # role="main" too: Sphinx docs (docs.python.org and most library docs) mark
    # the page body that way, and without it the fallback below picked one
    # section, 7,626 characters of the pathlib page.
    main = soup.find("main") or soup.find(attrs={"role": "main"})
    if main is not None:
        return [main]
    best, best_len = None, 0
    for block in soup.find_all(["div", "section", "td"]):
        if time.monotonic() > until:
            break
        length = sum(len(p.get_text(" ", strip=True)) for p in block.find_all("p", recursive=False))
        if length > best_len:
            best, best_len = block, length
    if best is not None and best_len >= 400:
        return [best]
    return [soup.body or soup]


def fragment_to_markdown(html: str) -> str:
    """A fragment of HTML — an answer's body, a feed entry — as markdown."""
    if not html:
        return ""
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    _shorten_gaps(soup)
    return _tidy(_markdown(soup, time.monotonic() + MARKDOWN_S))


def is_bot_check(title: str, body: str, headers) -> bool:
    """A "checking your browser" page, which has text but none of the page's."""
    if (headers.get("cf-mitigated") or "").lower() == "challenge":
        return True
    t = (title or "").lower()
    return t in ("just a moment...", "just a moment…", "attention required! | cloudflare", "access denied") \
        or "cf-browser-verification" in body[:5000] or "challenge-platform" in body[:20000]


def when(value: str | int | float | None) -> str:
    """A timestamp as the user's local time, the way a person would say it."""
    if value in (None, ""):
        return ""
    try:
        if isinstance(value, (int, float)):
            dt = datetime.fromtimestamp(value / 1000 if value > 1e11 else value, tz=timezone.utc)
        else:
            dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return dt.strftime("%a %d %b %Y %H:%M")
        return dt.astimezone().strftime("%a %d %b %Y %H:%M")
    except (ValueError, OSError):
        return str(value)
