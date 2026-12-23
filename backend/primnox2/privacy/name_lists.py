"""Names the model missed, by where they stand beside names it found.

Shown ten first names in a row the model finds two, and in a chat log the one who speaks
most is the one it stops seeing (docs/PII_REDTEAM.md: 22 of 50 went out). It needs no
second look: in a list of people the rest are people too, and so is everybody in the same
place on the lines of a log.
"""
from __future__ import annotations

import re

_CAP = r"[^\W\d_a-z][^\W\d_]{1,20}(?:[-'’][^\W\d_]{1,20})?"
_NAME = _CAP + r"(?: " + _CAP + r"){0,2}"
# Two found, and there are three or more: a list. "Paris, Rahul, who" ends at "who".
_LIST = re.compile(r"(?<![\w.])" + _NAME + r"(?:, (?:and |& )?" + _NAME + r"){2,40}(?![\w])")
_ITEM = re.compile(_NAME)
# A line of a log or a list: a bullet, a number or a time, then who, then what ends it.
_LINE = re.compile(r"(?m)^(?P<before>[ \t]*(?:[-*•‣]|\d{1,3}[.)]|\[[^\]\n]{1,30}\]|\d[\d/.:, apmAPM\-]{3,30} -)?[ \t]{0,3})"
                   r"(?P<who>" + _NAME + r")(?=(?P<after>:|\t| [—–-] |,|$))")
# After these comes a name, in the languages people here write in.
_CALLED = re.compile(
    r"(?i)(?<!\w)(?:(?:mera|meraa|uska|uski|iska|unka|hamara|tera|aapka) naam|na+ peru|ma+ (?:peru|abbayi peru)|en (?:peyar|peru|per)|enna(?:de|oda) peru"
    r"|amar na+m|ma[jz]h[ae] na+v|nanna hesaru|ente per[u]?|maru na+m"
    r"|मेरा नाम|उसका नाम|उनका नाम|माझं नाव|माझे नाव|నా పేరు|என் பெயர்|আমার নাম|ನನ್ನ ಹೆಸರು|എന്റെ പേര്|ਮੇਰਾ ਨਾਮ|મારું નામ|میرا نام)"
    r"[ :]{1,3}(?P<who>[^\W\d_][^\s,.!?;:।۔|()\"']{1,24}(?: [^\W\d_][^\s,.!?;:।۔|()\"']{1,24})?)")
_NOT_ONE = frozenset("""
    kya hai h hain kaun to toh nahi nahin bhi likho likh daal dal enti ento enna theriyuma ki kyon क्या है हैं नहीं ఏమిటి என்ன কি
    और मैं हम जी था थी हूँ हूं aur main mera and mai ani naan nenu మరియు నేను మా మాది ఉంది மற்றும் நான் எனது ಮತ್ತು ನಾನು ഞാൻ ആണ് এবং আমি ਹੈ ਅਤੇ ਮੈਂ છે અને ہے اور میں کیا
""".split())


def beside(text: str, names: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """More of the kind of `names` (places in `text` already found to be somebody's name)."""
    more = []
    for m in _CALLED.finditer(text):
        first, _, second = m.group("who").partition(" ")
        if first.lower() in _NOT_ONE:
            continue
        # A surname too: "मेरा नाम प्रिया नायर है". In Latin letters it has its capital, as the first has.
        whole = second and second.lower() not in _NOT_ONE and (not second.isascii() or (second[0].isupper() and first[0].isupper()))
        more.append((m.start("who"), m.start("who") + len(m.group("who") if whole else first)))
    if len(names) < 2:
        return more
    known = {i for s, e in names for i in range(s, e)}

    def is_known(s: int, e: int) -> bool:
        return any(i in known for i in range(s, e))

    for m in _LIST.finditer(text):
        items = [(m.start() + i.start(), m.start() + i.end()) for i in _ITEM.finditer(m.group(0))]
        found = {text[s:e] for s, e in items if is_known(s, e)}
        if len(found) >= 2:
            more += [it for it in items if not is_known(*it)]
    places: dict[tuple[str, str], list[tuple[int, int]]] = {}
    for m in _LINE.finditer(text):
        shape = re.sub(r"\d+", "0", m.group("before"))
        places.setdefault((re.sub(r"\b[ap]m\b", "", shape, flags=re.IGNORECASE), m.group("after")), []).append((m.start("who"), m.end("who")))
    for (before, after), who in places.items():
        if len(who) < 3 or not (before.strip() or after in (":", "\t")):
            continue
        found_here = sum(is_known(s, e) for s, e in who)
        if found_here >= 2 and found_here * 3 >= len(who):
            more += [w for w in who if not is_known(*w)]
    return more
