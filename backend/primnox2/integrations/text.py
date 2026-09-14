"""Turning what services return into text a model can read."""
from __future__ import annotations

import re
from datetime import datetime, timezone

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

    soup = BeautifulSoup(html, "lxml")
    title = (soup.title.get_text(strip=True) if soup.title else "") or ""
    for tag in soup(["script", "style", "noscript", "template", "svg", "iframe", "form",
                     "nav", "footer", "aside"]):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    if markdown:
        from markdownify import markdownify

        text = markdownify(str(root), heading_style="ATX", strip=["img"])
    else:
        text = root.get_text("\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return title, text.strip()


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
