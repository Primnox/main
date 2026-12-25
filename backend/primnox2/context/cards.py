"""What the model is told about designing cards in a reply. The app draws them
(frontend/src/app/cards.ts); Primnox Web says the same words
(frontend/src/web/cardsPrompt.ts, kept equal by frontend/tests/reply-cards.test.tsx).

And a card in words, for where a tile can't go: the terminal, a search result, a Word document.
Those showed {"title": "Dentist", "big": ...}."""
from __future__ import annotations

import ast
import json
import re

# About 450 tokens on every turn, so a model with a small window goes without.
MIN_BUDGET = 12_000

# How a card is dressed is the person's to say (Settings > Appearance > Cards), and the model designs inside it. What
# they ask for in a chat still wins.
ABOUT = """Cards: when the heart of a reply is something to glance at or act on, design a card for it: a time, an amount, a score, a plan, a checklist, a pick or recommendation (the pick itself is big), a few options or ideas (a card each), things compared. Open a code block with ```cards and put one JSON object in it, or a list of 2 to 6 of them. You decide whether it helps and what goes on it. Every field is optional: title; big (a few characters to read from across the room, like "Fri 10:00"); text (one sentence); rows [["Where", "MG Road"]]; list ["..."] or [{"text": "...", "done": false}]; bars [["Food", 8000, "₹8,000"]]; buttons (up to 4, each a short message the user could send you next, like "Move it to 11"); theme, when one suits: ticket (a booking, a trip, an event), receipt (a bill, a split; big is the total), note (a list to keep), page (a date; big is the day), poster (one big idea, a quote, a cheer), score (2 to 4 short figures side by side, as rows) or postcard (a place); """

CALM = """palette, to suit the mood, a different one for each card: one of teal, lavender, bone, amber, clay, rose, sky, sage, sand, paper, or deep ones, pine, dusk, cocoa, wine, moss, night (or your own when the subject has its colours, ["#card", "#ink", "#accent"], flat and muted to sit with these, ink easy to read on card); font: clean for most, editorial for a place, a quote or something fine, mono for a receipt or figures, handwritten for a note; """

LOUD = """palette, bright, a different one for each card: one of night train, mango, deep sea, forest, beetroot, monsoon, newsprint, mint, sunset, lilac, chilli, olive, espresso, bubblegum, marigold, pink city, ice, terminal, neon, brick (or your own as bold, ["#card", "#ink", "#accent"], ink easy to read on card); font, for the feel: clean, editorial, storybook, elegant, sporty, festive, playful, techy, typewriter, handwritten, arcade; pattern behind it, on about every other card: dots, stripes, checks, grid, waves, rays, confetti, stars; """

SURPRISE = """and dress each card as its own small poster, so that no two look alike: palette, three colours of your own from the subject itself, ["#card", "#ink", "#accent"], any at all, ink easy to read on card; font, for the feel: clean, editorial, storybook, elegant, sporty, festive, playful, techy, typewriter, handwritten, arcade; pattern behind it, when it adds something: dots, stripes, checks, grid, waves, rays, confetti, stars. Choose the shape, colours, font, pattern and drawing as one idea, and one nobody would expect; """

REST = """drawing, of the subject: travel, food, money, music, health, fitness, shopping, weather, home, work, people, study, writing, code, games, sleep, idea, calendar, files, graph, lines or none. Most card replies need no other words; add a sentence only for what isn't on the card, and never repeat in words what it shows. Keep a row to a few words when you can. No card for an explanation, a piece of writing, code, small talk or a plain one-line answer. No button for something you can't do."""

# What a card is made of is theirs to pick as well (app/appStyle.ts), and what suits a slab of liquid isn't what suits a tile.
POURED = """ A drop of liquid pours each card out in front of the person, so lead with the answer itself, in big, and keep the rest short."""

LIQUID = """ Each card is a slab of glossy liquid with light moving in it and the drop still falling in: put the answer itself on it, large, in big ("Lemon rice."), with one short line of text under it and at most four rows. Leave theme out, but for a score or a page, and pattern too."""

WAYS = {"poured": POURED, "liquid": LIQUID}
WAY_SETTING = "look.style"
LOOKS = {"calm": CALM, "loud": LOUD, "surprise": SURPRISE}
SETTING = "chat.cards"


def prompt(look: str = "calm", way: str = "flat") -> str:
    """What to say about cards for the look and the way the person picked; nothing when they want none."""
    return "" if look == "off" else ABOUT + LOOKS.get(look, CALM) + REST + WAYS.get(way, "")


_NAMED = re.compile(r"(?:primnox-)?cards?$", re.I)
_FENCE = re.compile(r"^[ \t]*(```+|~~~+)[ \t]*([\w-]*)[^\n]*\n(.*?)(?:^[ \t]*\1[`~]*[ \t]*$|\Z)", re.S | re.M)
# The JSON on the fence's own line, and a fence closed on the JSON's: as cards.ts tidyCards().
_OPENED = re.compile(r"^([ \t]*```+)[ \t]*((?:primnox-)?cards?)[ \t]*(?=[\[{])", re.I | re.M)
_CLOSED = re.compile(r"^([ \t]*```+(?:primnox-)?cards?[ \t]*\n(?:(?!\n[ \t]*```)[^`])*[}\]])[ \t]*(```+)", re.I | re.M)
_MAYBE = re.compile(r"cards?\b|\"(?:cards|big|drawing|buttons)\"", re.I)
_FIELDS = {"theme", "title", "big", "text", "rows", "list", "bars", "buttons", "colour", "color", "ink", "accent",
           "background", "colours", "palette", "font", "drawing", "pattern", "heading", "description", "subtitle", "items"}
_LABELS = ("label", "name", "item", "key", "title", "what", "heading", "day", "time")
_VALUES = ("shown", "value", "price", "amount", "text", "detail", "details", "description", "total", "cost", "count")


def _load(source: str):
    for text in (source, re.sub(r",(\s*[}\]])", r"\1", source)):
        try:
            return json.loads(text, strict=False)
        except ValueError:
            pass
        found, at = [], 0
        try:                                                # one after another, with no list round them
            while at < len(text):
                value, end = json.JSONDecoder(strict=False).raw_decode(text, at)
                found.append(value)
                at = re.compile(r"[\s,]*").match(text, end).end()
        except ValueError:
            continue
        if found:
            return found
    try:
        return ast.literal_eval(source.strip()) if len(source) < 20_000 else None
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return None


def _say(value) -> str:
    return " ".join(str(value).split()) if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""


def _first(card: dict, names) -> str:
    return next((w for w in (_say(card.get(n)) for n in names) if w), "")


def _many(value) -> list:
    if isinstance(value, dict):
        return [list(pair) for pair in value.items()]
    if isinstance(value, str):
        return [line for line in value.splitlines() if line.strip()]
    return value if isinstance(value, list) else []


def _pair(row) -> str:
    if isinstance(row, dict):
        parts = [_first(row, _LABELS), _first(row, _VALUES)]
        parts = parts if all(parts) else [_say(v) for v in row.values()]
    elif isinstance(row, list):
        parts = [_say(v) for v in row]
    else:
        parts = [_say(row)]
    parts = [w for w in parts if w]
    return ": ".join([parts[0], " · ".join(parts[1:])]) if len(parts) > 1 else "".join(parts)


def _bar(bar) -> str:                                       # ["Food", 8000, "₹8,000"] is said once
    return _pair([bar[0], bar[2]] if isinstance(bar, list) and len(bar) > 2 and _say(bar[2]) else bar)


def _item(item) -> str:
    if not isinstance(item, dict):
        return re.sub(r"^[-*•]\s+", "", _say(item))
    done = next((item[k] for k in ("done", "checked", "completed", "complete") if isinstance(item.get(k), bool)), None)
    return {True: "[x] ", False: "[ ] ", None: ""}[done] + _first(item, ("text", "item", "title", "label", "name", "task", "value"))


def _words(card: dict) -> str:
    head = ": ".join(w for w in (_first(card, ("title", "heading")), _say(card.get("big"))) if w)
    lines = [*map(_pair, _many(card.get("rows"))), *map(_item, _many(card.get("list") or card.get("items"))),
             *map(_bar, _many(card.get("bars")))]
    parts = [f"**{head}**" if head else "", _first(card, ("text", "description", "subtitle")),
             "\n".join(f"- {line}" for line in lines if line)]
    return "\n\n".join(p for p in parts if p)


def _is_card(card) -> bool:
    return (isinstance(card, dict) and "title" in card and set(card) <= _FIELDS
            and bool({"drawing", "buttons", "big", "colour"} & set(card)))


def _block(language: str, code: str) -> str | None:
    """A fenced block as words, or None when it isn't cards or can't be read."""
    named = bool(_NAMED.match(language))
    if not named and language.lower() not in ("", "json"):
        return None
    data = _load(code)
    if isinstance(data, dict) and isinstance(data.get("cards"), list):
        data = data["cards"]
    cards = data if isinstance(data, list) else [data]
    if not cards or not (named or all(map(_is_card, cards))):
        return None
    return "\n\n".join(w for w in (_words(c) for c in cards[:8] if isinstance(c, dict)) if w) or None


def in_words(reply: str) -> str:
    """A reply with its cards as Markdown. Kept the same as frontend/src/app/cards.ts cardsInWords()."""
    if not reply or not _MAYBE.search(reply):
        return reply
    if "```" not in reply and "~~~" not in reply:
        return (_block("", reply) or reply) if reply.lstrip()[:1] in ("{", "[") else reply
    tidy = _CLOSED.sub(r"\1\n\2\n", _OPENED.sub(r"\1\2\n", reply))
    return _FENCE.sub(lambda m: _block(m[2], m[3]) or m[0], tidy)


class Live:
    """in_words() for a reply as it arrives: the terminal prints what comes, but a card only once it is whole."""

    def __init__(self) -> None:
        self._held = ""
        self._start = True                                  # what comes next begins a line

    def feed(self, text: str) -> str:
        self._held += text
        out = ""
        while self._held:
            if not self._start:                             # mid-line: nothing here can open a fence
                cut = self._held.find("\n") + 1
                out, self._held, self._start = out + (self._held[:cut] or self._held), self._held[cut:] if cut else "", bool(cut)
                continue
            if fence := re.match(r"[ \t]*(```+)[ \t]*(?:primnox-)?cards?\b", self._held, re.I):
                end = re.compile(r"(?:\n[ \t]*|[}\]][ \t]*)" + fence[1] + r"[ \t]*(?:\n|$)").search(self._held, fence.end())
                if not end:
                    break
                out += in_words(self._held[:end.end()])
                self._held = self._held[end.end():]
                continue
            if "\n" not in self._held and re.fullmatch(r"[ \t]*(?:`{0,2}|```+[ \t]*[a-z-]{0,13})", self._held, re.I):
                break                                       # it may be about to
            self._start = False
        return out

    @property
    def making(self) -> bool:
        return "```" in self._held

    def end(self) -> str:
        """What was held back when the reply is over."""
        held, self._held = self._held, ""
        return in_words(held)
