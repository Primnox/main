"""Deterministic tool-domain classifier — per turn, which capability families
are plausibly relevant, so the ones that clearly are not don't compete for
the model's attention.

Same discipline as `cognition/router.py`: rule-based, not a model call, and
not semantic similarity. Semantic narrowing over the tool catalogue is
implemented (`tools/retrieval.py`) and measured WORSE — it concentrates
confusable tools rather than removing irrelevant ones, because near-synonym
tools are each other's nearest neighbours and survive narrowing together
(see that module, and the 2026-09-13 entry in
`.primnox/construction/predictions.md` for a second, independent
confirmation: isolating just the memory-tool cluster on its own — no
semantic ranking involved, a plain curated allowlist — also measured worse,
9/16 vs 16/16 correct on the same recall task).

So this classifier only narrows CATEGORIES that are cleanly separable from
everything else, the same shape already proven safe by `focus="desktop"`
in `tools/registry.py` (hiding non-desktop tools once a control session is
live, measured 4/10 -> 8/10). This module does the mirror case: hiding the
desktop-control tools when a turn plainly isn't about the desktop and no
session is live. It never touches the memory-tool cluster
(`recall_memory`, `recall_conversation`, `remember`, `forget_memory`,
`ask_user`) — that stays whole-catalogue-or-nothing, because isolating it is
exactly the move that was measured to backfire.
"""
from __future__ import annotations

import re

_DESKTOP_SHAPE_RE = re.compile(
    r'\b(window|desktop|screen|click|drag|scroll|taskbar|application|app|'
    r'notepad|excel|chrome|browser tab|minimize|maximize|resize|'
    r'type into|open .*\.exe|'
    # The verbs and nouns of operating an interface. Measured: "press the
    # Underline button in the formatting toolbar" and "make sure Wi-Fi is
    # turned on in Settings" matched nothing above, the desktop tools were
    # hidden, and the model replied that it could not control the computer.
    r'press|toggle|turn(?:ed)? (?:on|off)|switch (?:on|off|to)|button|toolbar|menu|'
    r'checkbox|dialog|tab|'
    # Files on this computer, and the apps people name. Measured on
    # 2026-09-18: "rename draft.txt in C:\...", "make a folder in Documents"
    # and "open Microsoft Paint" matched nothing, the desktop tools were
    # hidden from 13 of 17 real tasks, and the model used the sandboxed shell,
    # which cannot reach the user's files ("Access is denied").
    r'folders?|rename|downloads|file explorer|explorer|save as|'
    r'paint|calculator|vs ?code|visual studio code|'
    r'[a-z]:\\|'
    # Operating a media app, and naming the capability itself. Measured
    # 2026-09-26, every one of these hid the desktop tools: "can you play
    # shape of you in spotify", "skip this song on spotify", "pause the
    # music", "use CUA", "use computer use to do it", "yeah so control now".
    r'play|pause|resume|skip|song|music|track|playlist|volume|mute|unmute|'
    r'cua|computer[- ]use|control|launch|open|'
    # Browsers and what people do in them. Measured 2026-11-21: "In Nimbus
    # use find-in-page to count 'domain' on example.com" matched nothing, the
    # desktop tools were hidden, and the model said it could not use Nimbus.
    r'nimbus|firefox|arc|edge|brave|opera|browser|find[- ]in[- ]page|'
    # "Which programs are running in windows right now?" matched nothing (the
    # word above is singular), the model ran `tasklist` in the sandbox, which
    # cannot see the user's processes and hung for 300 s, twice.
    r'windows|programs? (?:are )?(?:running|open)|running (?:apps|programs)|'
    r'open (?:apps|programs|windows)|'
    r'address bar|url bar|gmail|compose|bookmark|reload|refresh|ctrl\+\w+)\b',
    re.IGNORECASE,
)

# Which families of tools (tools/registry.FAMILIES) a request is about. As
# permissive as the desktop words above and for the same reason: a needless
# match costs some tokens, a miss costs one more step, never the ability.
_FAMILY_RE = {
    "making": re.compile(
        r"\b(?:mak(?:e|ing)|creat\w*|writ(?:e|ing)|draft\w*|buil[dt]\w*|design\w*|draw\w*|generat\w*|prepar\w*|produc\w*|"
        r"sketch\w*|cod(?:e|ing)|program(?:me)?|script|html|css|react|page|website|web ?site|site|app|game|"
        r"docs?|docx|documents?|pdf|reports?|essays?|letters?|cv|resume|résumé|slides?|deck|pptx?|presentation|powerpoint|"
        r"sheets?|spreadsheets?|excel|xlsx?|csv|tables?|charts?|graphs?|diagrams?|flow ?charts?|mind ?maps?|whiteboard|board|"
        r"posters?|logo|svg|icons?|images?|pictures?|invitation|invite|flyer|brochure|templates?|forms?|calculator|tracker|"
        r"planner|timetable|dashboard|quiz|export|download|artifacts?|workspace|project|convert|turn (?:it|this|that) into)\b", re.I),
    "calendar": re.compile(
        r"\b(?:calendar|events?|meetings?|appointments?|remind\w*|schedul\w*|reschedul\w*|agenda|deadline|due|birthdays?|"
        r"anniversary|exams?|today|tonight|tomorrow|yesterday|weekend|week|month|mon|tues?|wed|thu(?:rs)?|fri|sat|"
        r"(?:mon|tues|wednes|thurs|fri|satur|sun)day|jan(?:uary)?|feb(?:ruary)?|march|april|june|july|aug(?:ust)?|"
        r"sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?|o'?clock|alarm|busy|free|postpone|cancel|booking|book|plans?|"
        r"noon|midnight|mornings?|evenings?|daily|weekly|monthly|every ?day|each day|later|\d{1,2}(?::\d\d)?\s?(?:am|pm)|\d{1,2}:\d\d|\d{1,2}(?:st|nd|rd|th))\b", re.I),
    "todo": re.compile(
        r"\b(?:to[- ]?dos?|tasks?|chores?|errands?|check ?list|lists?|remind\w*|don'?t forget|remember to|"
        r"(?:i|we) (?:need|have|want|must|should|gotta|got) (?:to )?|tick|cross (?:it |that )?off)\b", re.I),
    "own_tools": re.compile(
        r"\b(?:skills?|tools?|plugins?|automat\w*|every time|whenever|from now on|shortcut|install|uninstall|macro|workflow|"
        r"reus\w*|teach you|learn (?:how|to)|save (?:this|that|it)|command)\b", re.I),
}
# Words above are English. A request in another script says nothing to them, so
# nothing is left out for it; Latin-script languages get the names and one step.
_OTHER_SCRIPT_RE = re.compile(r"[^\W\d_a-zA-Z\u00c0-\u024f]")
_SHORT_WORDS = 8


def families(exchanges: "list[tuple[str, str]]") -> set[str]:
    """The families this chat has been about, from (what was said, the reply before it).

    The whole chat and not its last message: once described a family stays
    described, so "make it shorter" still has the tool that made it, and the
    prompt keeps the same beginning, which providers charge far less for.
    A short answer ("yes, do that") is read together with what it answers.
    """
    found: set[str] = set()
    for said, before in exchanges:
        said = said or ""
        if _OTHER_SCRIPT_RE.search(said):
            return set(_FAMILY_RE)
        text = f"{said}\n{before or ''}" if len(said.split()) <= _SHORT_WORDS else said
        # Read for signals in the reply only when it is short itself: a long one
        # uses half the dictionary.
        if text is not said and len((before or "").split()) > 120:
            text = said + "\n" + " ".join(before.split()[-60:])
        found |= {name for name, pattern in _FAMILY_RE.items() if pattern.search(text)}
    return found


# Window-title separators, and words too generic to count as naming an app.
_TITLE_SPLIT_RE = re.compile(r"\s+[-—–·|:]\s+")
_GENERIC = {"new", "tab", "home", "page", "untitled", "window", "document", "file", "the",
            "and", "for", "microsoft", "google", "windows"}


def wants_desktop(user_text: "str | None") -> bool:
    """Whether the turn's own words suggest desktop control, independent of
    whether a control session is already live.

    Deliberately permissive, the same asymmetry `cognition/router.py` uses:
    a false positive here costs nothing (the desktop tools simply stay
    listed alongside everything else, today's default behaviour) — a false
    negative costs a real capability going unmentioned on a turn that needed
    it. So this only ever narrows AWAY the desktop tools when there is no
    signal for them at all, never the reverse without a live session (that
    stronger signal is `tools/runtime.py::_focus()`'s job, not this one's).
    """
    return bool(user_text) and bool(_DESKTOP_SHAPE_RE.search(user_text))


def continues_desktop(recent_texts: "list[str]") -> bool:
    """Whether the conversation was just about the desktop.

    A reply to an offer carries none of the offer's words: the assistant says
    "want me to list your windows and control Spotify?", the user says "yes",
    and "yes" matches nothing — so the tools the offer was about vanished on
    exactly the turn that accepted it. Measured in a live chat: the model
    offered window control, heard "yes", and answered "I don't have a request
    yet". The previous exchange is the signal a short follow-up doesn't have.
    """
    return any(t and _DESKTOP_SHAPE_RE.search(t) for t in recent_texts)


def names_open_window(user_text: "str | None", titles: "list[tuple[str, str]]") -> bool:
    """Whether the request names an app that is open on screen right now.

    The words of a request can say nothing about windows and still be about
    one: "in Settings, turn on Wi-Fi", "in Mail, open the invoice". Those are
    only desktop requests because a window called Settings or Mail exists —
    which no regex over the text can know, and a list of window titles can.

    `titles` is (title, process name) for each open window. An app counts as
    named when one segment of its title (split on the usual " - " / " · "
    separators) or its process name appears in the text as a whole word.
    """
    if not user_text:
        return False
    text = user_text.lower()
    for title, process in titles:
        candidates = [s.strip() for s in _TITLE_SPLIT_RE.split(title or "") if s.strip()]
        candidates.append((process or "").lower().removesuffix(".exe"))
        # Single distinctive words too: "Primnox's Nimbus" is one segment, and
        # a request says "in Nimbus", never the whole segment. A false match
        # only keeps the desktop tools listed, which is harmless.
        candidates += [w for seg in list(candidates) for w in re.findall(r"[A-Za-z]{5,}", seg)]
        for candidate in candidates:
            word = candidate.lower()
            if len(word) < 3 or len(word) > 40 or all(part in _GENERIC for part in word.split()):
                continue
            if re.search(r"(?<![\w])" + re.escape(word) + r"(?![\w])", text):
                return True
    return False
