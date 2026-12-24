"""Somebody goes by another name now, or was written wrongly, and what is known of them goes along.

"My son Rohan is Riya now, she's my daughter" was kept as one more child: "Has a son named Rohan" and "Son Rohan is in class 9"
stood beside her, and the next chat would have asked how Rohan is doing (2026-12-24). The same with "it's Ayesha, not Aisha":
five facts went on about Aisha. So the other facts are put right too, each with an Undo on the Memory screen.
"""
from __future__ import annotations

import logging
import re
from difflib import SequenceMatcher

from ..cognition import side_by_side as side
from ..storage import db
from . import kept_out, leave_alone

log = logging.getLogger(__name__)

_WOMEN = frozenset("daughter sister girlfriend wife aunt niece granddaughter mother grandmother".split())
_AS_HER, _AS_HIM = {"he": "she", "him": "her", "his": "her", "himself": "herself"}, {"she": "he", "hers": "his", "herself": "himself"}
_MANY = {"sons": "kids", "daughters": "kids", "brothers": "siblings", "sisters": "siblings", "grandsons": "grandkids", "granddaughters": "grandkids", "uncles": "relatives", "aunts": "relatives"}


def _like(word: str, as_in: str) -> str:
    return word[0].upper() + word[1:] if as_in[0].isupper() else word


def _kin(text: str, was: str, now: str) -> str:
    """ "Son" as "Daughter", and "he" as "she"."""
    if side.OTHER_WORD.get(was) != now:
        return text
    words = [w for w in re.findall(r"[a-z]+", text.lower())]
    if any(w in _MANY and _MANY[w] == _MANY.get(was + "s") for w in words):            # "Has two sons, Rohan and Kiran"
        return re.sub(rf"\b{was}s\b", lambda m: _like(_MANY[was + "s"], m.group(0)), text, flags=re.I)
    text = re.sub(rf"\b{was}\b", lambda m: _like(now, m.group(0)), text, flags=re.I)
    if now in _WOMEN:
        return re.sub(r"\b(?:he|him|his|himself)\b", lambda m: _like(_AS_HER[m.group(0).lower()], m.group(0)), text, flags=re.I)
    text = re.sub(r"\b(?:she|hers|herself)\b", lambda m: _like(_AS_HIM[m.group(0).lower()], m.group(0)), text, flags=re.I)
    return re.sub(r"\bher\b(?P<next> \w)?", lambda m: _like("his" if m["next"] else "him", m.group(0)) + (m["next"] or ""), text, flags=re.I)


def _named(text: str, before: str, now: str) -> str:
    """With the new name for the old one. Of a surname that changed only where it stands."""
    if before.split()[0].lower() == now.split()[0].lower():
        return re.sub(rf"\b{re.escape(before)}\b", now, text)
    text = re.sub(rf"\b{re.escape(before)}\b", now, text)
    return re.sub(rf"\b{re.escape(before.split()[0])}\b", now.split()[0], text)


def _is_called(text: str, name: str) -> bool:
    return side._is_said_of(name.lower(), text)


def move(before: str, now: str, is_: str, was: str, *, beside: "str | None" = None) -> int:
    """Put every standing fact and note about `before` right: they are `now`, and the person's `is_` (once `was`). `beside`: the
    memory that says so. Returns how many changed."""
    from . import folders, service
    done, first = 0, before.split()[0].lower()
    rows = [m for m in service.live(limit=5_000) if not m.get("superseded_by") and m["id"] != beside]
    of = {m["id"]: side.somebody(m["text"]) for m in rows}
    another = any(w and w[1].split()[0] == first and not side.kindred(w[0], was) for w in of.values())           # friend Rohan, beside the son
    alone = sum(1 for w in {w for w in of.values() if w} if w[0] == was) <= 1
    for m in rows:
        who, text = of[m["id"]], m["text"]
        theirs = who is not None and who[1].split()[0] == first and side.kindred(who[0], was)
        if theirs or _is_called(text, before) and not another and not (who and who[1].split()[0] == first):
            text = _named(text, before, now)
            text = _kin(text, was, is_) if theirs or re.search(rf"\b{was}s?\b", text, re.I) else text
        elif alone and who is None and side._begins_with(text, side._SAME.get(was, was)) and side.OTHER_WORD.get(was) == is_:
            text = _kin(text, was, is_)                 # "Son is in class 9", and there is one
        if text == m["text"]:
            continue
        try:
            if beside and side._introduces(text) and side.somebody(text) == side.somebody((service.get(beside) or {}).get("text") or ""):
                service.apply_head(beside, service.get(beside)["text"], [{"id": m["id"], "text": m["text"]}], [])
                folders.log("replace", actor="rules", memory_id=m["id"], detail={"new_id": beside, "old_text": m["text"]})
            elif service.update(m["id"], text):
                folders.log("rename", actor="rules", memory_id=m["id"], detail={"old_text": m["text"], "new_text": text, "before": first})
            done += 1
        except ValueError:                              # refused: it stays as it was
            log.info("a renamed fact was not kept")
    with db.tx() as c:
        for r in c.execute("SELECT id, text FROM memory_lately").fetchall():
            if _is_called(r["text"], before) and not another:
                c.execute("UPDATE memory_lately SET text = ? WHERE id = ?", (_kin(_named(r["text"], before, now), was, is_), r["id"]))
        # Who wasn't to be brought up isn't now either.
        c.execute("INSERT OR IGNORE INTO memory_kept_out (what, kind, at_ms) SELECT ?, kind, at_ms FROM memory_kept_out WHERE what = ? AND kind != 'chat'", (now.split()[0].lower(), first))
    for f in folders.folders():
        if f["name"].lower() in {before.lower(), first} and f["type"] in ("person", "pet") and not another:
            folders.update_folder(f["id"], name=now, add_aliases=[before], link=_kin(f["link"] or "", was, is_) or None, actor="rules")
    return done


def carry_over(new_id: str, text: str) -> int:
    """`text` has just been kept. "Has a daughter named Riya, formerly Rohan": then what stood of Rohan is hers."""
    from . import service
    who = side.somebody(text)
    if who is None:
        return 0
    change = side.renamed(text)
    is_, now, before = change or (who[0], side._SOMEBODY.search(text)["name"], side._SOMEBODY.search(text)["name"])
    known = {w[0] for m in service.live(limit=5_000) if m["id"] != new_id and m.get("superseded_by") in (None, new_id) and (w := side.somebody(m["text"]))
             and w[1].split()[0] == before.lower().split()[0] and side.kindred(w[0], is_)}
    was = next((w for w in known if change or side.OTHER_WORD.get(is_) == w), None)
    if was is None:
        return 0
    return move(before, now, is_, was, beside=new_id)


# ── in their own words ───────────────────────────────────────────────────────
_W = r"[^\W\d_]{2,}"
_SAID = re.compile(
    rf"\b(?P<a>{_W}) (?:(?:now|also) )?(?:goes by|is going by|is called|is named|wants to be called|would like to be called|wants us to call (?:him|her|them)|(?:has |have )?(?:legally )?changed (?:his|her|their|the) name to|is known as) (?P<b>{_W})\b"
    rf"|\b(?P<a2>{_W}) is (?:now )?(?P<b2>{_W})(?: now)?\b(?=[^?]*\b(?:(?:she|he)(?:['’]?s| is) (?:now )?(?:my|our)|name|call (?:her|him|them)|trans\w*|came out|pronouns?|not (?P=a2))\b)|\b(?:it['’]?s|(?:her|his|their|the|my \w+['’]?s?) name(?:['’]?s| is)|she['’]?s|he['’]?s|they['’]?re|(?:is |are )?(?:called|named|spell?ed|spelt|written)) (?:now )?(?:called |named |spell?ed |spelt )?(?P<b3>{_W})(?: now)?,? (?:and |with \w+,? )?not (?P<a3>{_W})\b"
    rf"|\bcall (?:him|her|them|my \w+) (?P<b4>{_W})(?: now| from now on)?,? (?:and )?(?:not|instead of) (?P<a4>{_W})\b", re.I)
_BY_WHAT = frozenset("bus train car bike foot metro auto cab taxi plane flight scooter road air ship boat tram cycle himself herself itself themselves mistake accident hand default".split())
_IS_MY = re.compile(r"\b(?:she|he|they|who)(?:['’]?s| is| are) (?:now |actually |still )?(?:my|our) (?P<who>[a-z]+)\b|\b(?:is|has) (?:now )?(?:my|our) (?P<who2>daughter|son|brother|sister|wife|husband|girlfriend|boyfriend|niece|nephew|aunt|uncle) now\b", re.I)


def _spelled_alike(a: str, b: str) -> bool:
    """Aisha and Ayesha. Not Priya and Riya."""
    return a[0].lower() == b[0].lower() and SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.7


def heard(text: str, reply_before: str = "") -> int:
    """ "Rohan is Riya now, she's my daughter", as they say it: put right before the answer is written. Only of somebody who is
    known by the first name, and by a name that nobody known has. `reply_before`: what Primnox had just said: "it's Ayesha, not
    Aisha" corrects that. Said of a colleague, "her name is Riya, not Priya" had renamed the sister."""
    if not text or len(text) > 1_000 or not re.search(r"\bnot\b|\bname|\bnow\b|\bcall|\bgoes by|\bknown as\b|\binstead of\b", text, re.I):
        return 0
    if _SAID.search(text) is None:
        return 0
    from . import service
    known: "dict[str, dict[str, str]]" = {}             # rohan: {"son": "Rohan", "friend": "Rohan Rao"}
    for m in service.live(limit=5_000):
        if not m.get("superseded_by") and (w := side.somebody(m["text"])):
            known.setdefault(w[1].split()[0], {}).setdefault(w[0], side._SOMEBODY.search(m["text"])["name"])
    for m in _SAID.finditer(text) if known else ():
        before, now = (next((g for k, g in m.groupdict().items() if k[0] == side_ and g), "") for side_ in "ab")
        low = now.lower()
        if before.lower() not in known or low in known or low in kept_out._NO_NAME or low in _BY_WHAT or low in leave_alone.KIN or kept_out._DOES.match(low) or text[m.end():].lstrip().startswith("?"):
            continue
        # "My son Rohan", where there is a friend of that name too. Without a word for him nobody can tell which.
        those, which = known[before.lower()], re.search(rf"\bmy (?:\w+ )?(\w+) {re.escape(before)}\b", text, re.I)
        said_of = side._SAME.get(which.group(1).lower(), which.group(1).lower()) if which else None
        was = said_of if said_of in those else next(iter(those)) if len(those) == 1 else None
        if was is None:
            continue
        # "It's Ayesha, not Aisha" says a name, and not whose: hers only where they say who, or Primnox had just written it so.
        if m["b3"] and said_of != was and not re.search(r"\bnow\b", m.group(0), re.I) and not (_spelled_alike(before, now) and re.search(rf"\b{re.escape(before)}\b", reply_before, re.I)) and not re.search(rf"\bmy (?:\w+ )?{re.escape(was)}\b", text, re.I):
            continue
        name, said = those[was], _IS_MY.search(text)
        mine = side._SAME.get((said["who"] or said["who2"]).lower(), (said["who"] or said["who2"]).lower()) if said else None
        other = side.OTHER_WORD.get(was)
        is_ = mine if mine and side.kindred(mine, was) else other if other and (other in _WOMEN and re.search(r"\b(?:she|her)\b", text, re.I) or other not in _WOMEN and re.search(r"\b(?:he|him|his)\b", text, re.I)) else was
        return move(name.split()[0], now[0].upper() + now[1:], is_, was)
    return 0
