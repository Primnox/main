"""Lessons out of scenes: python scripts/brain/lessons/make.py --lives 12000 --out lessons.jsonl

Each made-up life gives up to two lessons, asked in the very words of memory/lately.py: the first look at a chat (what is
to be written down) and the second (which of the lines written down misread it). The right answer is worked out from the
scene, days included. Every one is also held against the app's own checks: a right answer they would refuse is left out,
and counted, since then one of the two is wrong."""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (str(HERE.parent), str(HERE.parents[2] / "backend")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from lessons import pools as P, style  # noqa: E402
from lessons import happened as _1, nothing as _2  # noqa: E402,F401 - these fill the list
from lessons.scene import _CALLED, SCENES, Scene, _fill, a, days, slots  # noqa: E402

VEIL = {"replaces": None, "text": "Going through something hard.", "when": None, "tender": True}
CHATTER = [w for s in SCENES if s.name in ("asks", "code", "tasks", "chatter", "sums", "opinion") for w, *_ in s.say]
REPLIES = ["Okay.", "Here you go.", "Sure, here's a version you can use:", "Good question. In short: it depends on what you need it for.", "Done.", "Let me know if you want it shorter.", "Here are five ideas:", "Yes, that works.",
           "That should fix it. Run it again and tell me what it says.", "Of course!"]
WARM = {"sad": ["I'm so sorry.", "I'm here. Tell me as much or as little as you like.", "That sounds really hard."], "glad": ["That's wonderful news!", "Congratulations! 🎉", "Oh, how lovely!"], "angry": ["That sounds frustrating.", "I can see why that hurts."],
        "": ["Got it.", "Okay, noted.", "Good luck!", "Sure."], "calm": ["Got it.", "Nice."]}
OTHER_NOTES = ["Flies to Lisbon next month with an old school friend.", "Is waiting for a reply from the landlord about the heating.", "Has a dentist appointment next week.", "Wants to start running again after the summer.", "Is looking for a present for a friend's wedding.",
               "Had a bad week at work; wants evenings without screens."]
_ES, _FR = {-1: "ayer", 0: "hoy", 1: "mañana"}, ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
_EXTRA = {"mom2": ["my sister", "my parents", "a friend", "my cousin", "my uncle"], "diet": ["vegetarian", "vegan", "pescatarian"]}


class Unfit(Exception):
    """This one can't be written: it is drawn again."""


def _more(c: dict, s: Scene, r: random.Random, today) -> None:
    c["mom2"] = r.choice(_EXTRA["mom2"])
    c["kin2"] = c["mom2"].replace("my ", "their ")
    c["diet"] = r.choice(_EXTRA["diet"])
    c["N2"], c["N3"] = r.sample([n for n in P.PETS if n != c.get("P")], 2)
    c["a_job"], c["a_job2"] = a(c["job"]), a(c["job2"])
    c["study2"] = r.choice([x for x in P.STUDIES if x != c["study"]])
    c["car2"] = r.choice([x for x in P.CARS if x != c["car"]])
    c["k9"], c["spouse"] = r.randint(3, 12), {"fiancé": "wife", "fiancée": "husband"}.get(c.get("rel"), "partner")
    c["food_es"] = {"peanuts": "los cacahuetes", "milk": "la leche", "eggs": "los huevos"}.get(c["food"], c["food"])
    c["today"] = P.written(today, today, True)
    if c.get("rel") in ("mother", "father"):
        c["padre"], c["vater"], c["e"] = ("madre", "mutter", "e") if c["rel"] == "mother" else ("padre", "vater", "")


def _dates(c: dict, at: datetime, n: "int | None", n2: "int | None", r: random.Random) -> None:
    if n is None:
        return
    d = at.date() + timedelta(days=n)
    c["when_es"] = _ES.get(n, f"el {d.day}")
    c["when_fr"] = _FR[d.weekday()] if 2 <= n <= 6 else f"le {d.day}"
    c["bywhen"] = re.sub(r"^on ", "", c["when"])
    if n2 is not None:
        d2 = at.date() + timedelta(days=n2)
        c["from1"], c["to2"] = P.of_month(d, r), P.of_month(d2, r)


def _facts(s: Scene, c: dict, r: random.Random) -> "list[tuple[str, str]]":
    """(sign, text): what is known that this is about."""
    out = []
    if r.random() < 0.2 and not any(f.lstrip("?")[0] == "x" for f in s.known):
        return []                               # nothing is known of it yet
    for f in s.known:
        maybe, f = f.startswith("?"), f.lstrip("?")
        if maybe and r.random() < 0.5:
            continue
        if f.startswith("?") or f[0] not in "-x=":
            raise ValueError(f"{s.name}: {f}")
        text = _fill(f[1:], c)
        if c.get("rel") in ("wife", "husband") and re.fullmatch(r"Has a (?:wife|husband) named (\w+)\.", text) and r.random() < 0.7:
            text = f"Is married to {c['P']}."
        out.append((f[0], text))
    return out


def _others(s: Scene, c: dict, r: random.Random) -> "list[str]":
    """The rest of a life: what is known besides, and stays whatever happened."""
    barred = set(s.about.split(",")) | ({"partner", "family"} if s.who in ("couple", "dating", "married", "betrothed") else {"family"} if s.who in ("parent", "grand", "sibling", "child", "family", "relative") else set())
    kinds = [k for k in P.OTHER_FACTS if k not in barred]
    out: "list[str]" = []
    # One job, one home, one partner: what the scene says of these is all there is.
    has = {k for k, ways in (("work", r"^(?:Works|Worked|Was an?|Resigned)\b"), ("home", r"^(?:Lives|Rents|Has a flat)\b"), ("partner", r"\b(?:married|engaged|girlfriend|boyfriend|husband|wife|partner)\b"), ("car", r"^Drives\b"),
                              ("study", r"^(?:Studies|Is in the)\b"), ("pet", r"^Has an? \w+ named\b"), ("self", r"^Name is\b")) if any(re.search(ways, _fill(f.lstrip("?")[1:], {**c, "Rel": c.get("Rel", ""), "rel": c.get("rel", "")})) for f in s.known)}
    kinds = [k for k in kinds if k not in has]
    taken = {c.get(k) for k in ("P", "Q", "F", "M", "N", "self")}
    for k in r.sample(kinds, min(len(kinds), r.choice([0, 0, 1, 2, 3, 4, 6, 9]))):
        d = slots(r, Scene("other", []))
        if {d[x] for x in ("Q", "F", "M", "N", "self")} & taken:
            continue
        taken |= {d[x] for x in ("Q", "F", "M", "N", "self")}
        out += [_fill(f, d) for f in r.sample(P.OTHER_FACTS[k], r.choice([1, 1, 2]) if k not in ("work", "home", "partner", "car") else 1)]
    return out


def _who(text: str, c: dict, seen: str) -> str:
    """ "Sister Tanvi" where both can be known. A name alone where nobody said who that is ("riya and i are done": is it a
    girlfriend, or a business partner?), and only who it is where nobody said the name."""
    if "rel" not in c:
        return text
    name, rel = re.escape(c["P"]), re.escape(c["rel"])
    named = re.search(rf"\b{name}\b", seen, re.I) is not None
    called = {c["rel"], *re.findall(r"[^\W\d_]{2,}", " ".join(_CALLED.get(c["rel"], [])))} - {"my", "our", "the", "of", "mine", "little", "older", "younger", "elder", "best", "close"}
    placed = any(re.search(rf"\b{re.escape(w)}s?\b", seen, re.I) for w in called) or c["rel"] in ("wife", "husband") and re.search(r"\bmarried\b", seen, re.I) is not None
    if not named and not placed:
        raise Unfit("nobody can know who it is")
    who = f"{c['rel']} {c['P']}" if named and placed else c["P"] if named else c["rel"]
    text = text.replace("{who}", who).replace("{Who}", who[0].upper() + who[1:])
    if not placed:
        text = re.sub(rf"\b(?:their |the )?{rel} {name}\b", c["P"], re.sub(rf"\b{name} the {rel}\b", c["P"], text), flags=re.I)
    if not named and re.search(rf"\b{name}\b", text):
        text = re.sub(rf"\b({rel}) {name}\b", r"\1", text, flags=re.I)
        if re.search(rf"\b{name}\b", text):
            raise Unfit("a name nobody said")
    return text


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def live(s: Scene, r: random.Random, at: datetime) -> dict:
    """One telling of a scene: what was known, what was said, and what is to be written down."""
    words, note, how = (*r.choice(s.say), {})[:3] if not isinstance(s.say[0], str) else (r.choice(s.say), "", {})
    c = slots(r, s)
    if how.get("only") and c["rel"] != how["only"]:
        raise Unfit("another person")
    for k in ("thing", "food"):
        if k in how:
            c[k] = r.choice(how[k])
    _more(c, s, r, at.date())
    span = how.get("n", s.n)
    n = days(r, s, at, c, span)
    n2 = days(r, s, at, c, s.n2, "2") if s.n2 else None
    _dates(c, at, n, n2, r)
    known = _facts(s, c, r)
    before = [(_fill(t, c), ago, act) for t, ago, act in s.notes] if s.notes and r.random() < 0.65 else []
    words = style.template(words, s.mood, r)
    said, corrected = [_fill(words, c)], False
    if isinstance(span, tuple) and span[0] > 1 and "{when}" in words and "when_" not in words and at.hour >= 5 and r.random() < 0.07:
        old = r.randint(*span)                  # said wrong first, and put right
        if old != n:
            wrong = {**c}
            days(r, s, at, wrong, old)
            said, corrected = [_fill(words, wrong), r.choice(["no wait, {w}", "sorry, i mean {w}", "correction: it's {w}", "ah no. {w}, i mixed it up"]).format(w=c["when"])], True
    # "Until on Friday", "moved to on the 14th".
    said = [re.sub(r"\b(till|until|to|of|since|after|by|before|from) on (?=the |\d|[A-Z]|mon|tue|wed|thu|fri|sat|sun)", r"\1 ", t) for t in said]
    told = [style.finished(t, s.mood, r) for t in said]
    if len(told) == 1:
        told = style.messages(told[0], r)
    core = next((m[1] for t in told if (m := re.search(r"\[\[(.*?)\]\]", t, re.S))), None)
    told = [t.replace("[[", "").replace("]]", "") for t in told]
    if core is None:
        core = max(told, key=len) if len(told) > 1 and not corrected else told[-1] if corrected else told[0]
        if len(core) > 180 or how.get("core"):
            core = re.split(r"(?<=[.!?]) ", core)[0]
    seen = " ".join([*told, *(t for _, t in known), *(b[0] for b in before)])
    line = lambda t: _upper(" ".join(_who(_fill(t, c), c, seen).split()))                      # noqa: E731
    before = [(line(t), ago, act) for t, ago, act in before]
    now = how.get("now", s.now)
    now = line(r.choice(now) if isinstance(now, list) else now) if now else None
    ended = [t for sign, t in known if sign == "-"]
    replaced = next((t for t, _, act in before if act == "replace"), None)
    notes = [{"replaces": replaced, "text": line(note), "when": c["iso"] if s.dated and n is not None else None, "tender": s.tender}] if note else []
    safety = how.get("safety", s.safety)
    return {"scene": s, "said": told, "core": core, "known": known, "before": before, "notes": notes,
            "over": [t for sign, t in known if sign == "x"] + [t for t, _, act in before if act == "over"],
            "changed": [{"facts": ended, "said": core, "now": now}] if ended and now else [], "safety": [line(safety)] if safety else [],
            "really": line(s.really) if s.really else "", "traps": [(line(t), line(w)) for t, w in how.get("traps", s.traps)], "c": c, "n": n}


def _rows(told: "list[tuple[str, str]]", at: datetime, night_before: int = 0) -> "list[dict]":
    ms = int(at.timestamp() * 1000)
    return [{"role": role, "text": text, "created_at": ms + i * 40_000 - (night_before * 86_400_000 if i < night_before * 2 else 0)} for i, (role, text) in enumerate(told)]


def _chat(lives: "list[dict]", r: random.Random, taken_back: "str | None") -> "list[tuple[str, str]]":
    """The talk around it: other things before and after, and the assistant's answers."""
    out: "list[tuple[str, str]]" = []

    def other(k: int) -> None:
        for w in r.sample(CHATTER, k):
            if "{" in w:
                w = _fill(w, slots(r, Scene("x", [])))
            out.extend([("user", style.finished(w, "", r)), ("assistant", r.choice(REPLIES))])
    other(r.choice([0, 0, 0, 0, 1, 1, 2, 4]))
    for x in lives:
        s = x["scene"]
        for i, t in enumerate(x["said"]):
            out.append(("user", t))
            if i == len(x["said"]) - 1 or r.random() < 0.5:
                out.append(("assistant", r.choice(s.reply or WARM.get(s.mood, REPLIES) if s.really or s.mood else REPLIES)))
        if len(lives) > 1:
            other(r.choice([0, 0, 1]))
    if taken_back:
        out.extend([("user", taken_back), ("assistant", r.choice(["Ha, you got me.", "Okay!"]))])
    other(r.choice([0, 0, 0, 0, 1, 2]))
    return out


def lesson(seed: int) -> "tuple[list[dict], str | None]":
    """The lessons of one made-up life, and why there are none, where there are none."""
    from primnox2.memory import grounded, lately
    r = random.Random(seed)
    quiet_, events = [s for s in SCENES if s.quiet], [s for s in SCENES if not s.quiet]
    s = r.choices(quiet_, [x.weight for x in quiet_])[0] if r.random() < 0.36 else r.choices(events, [x.weight for x in events])[0]
    day = datetime(2026, 1, 5) + timedelta(days=r.randrange(1080))
    hours = s.hour or ((0, 4) if r.random() < 0.05 else (6, 23))
    at = day.replace(hour=r.randint(*hours), minute=r.randrange(60))
    try:
        lives = [live(s, r, at)]
        if not s.quiet and s.hour is None and r.random() < 0.12:
            kinds = set(s.about.split(","))
            rest = [e for e in events if not kinds & set(e.about.split(",")) and e.about != "none" and e.hour is None and not e.veil and e.who not in ("couple", "dating", "married", "betrothed")]
            second = live(r.choice(rest), r, at)
            if not {second["c"].get(k) for k in ("P", "Q", "city", "co")} & {lives[0]["c"].get(k) for k in ("P", "Q", "city", "co")}:
                lives.append(second)
    except Unfit as e:
        return [], str(e)
    sensitive = r.random() < (0.5 if s.veil else 0.15)
    back = None
    if not s.quiet and len(lives) == 1 and not s.veil and not s.safety and r.random() < 0.03:
        back = r.choice(["just kidding, nothing happened", "lol joke. everything's normal", "ok that was a lie, wanted to see what you'd say", "jk jk"])
    known = [(sign, t) for x in lives for sign, t in x["known"]] + [("=", t) for t in _others(lives[0]["scene"], lives[0]["c"], r) if len(lives) == 1 or not set(lives[1]["scene"].about.split(",")) & {k for k, v in P.OTHER_FACTS.items() if any(re.split(r"[{.]", f)[0] in t for f in v)}]
    seen_, facts = set(), []
    for sign, t in known:
        if t not in seen_:
            seen_.add(t)
            facts.append((sign, t))
    r.shuffle(facts)
    before = [b for x in lives for b in x["before"]] + [(t, r.randint(1, 12), "stay") for t in r.sample(OTHER_NOTES, r.choice([0, 0, 0, 1, 2]))]
    r.shuffle(before)
    m, n = {t: f"m{i + 1}" for i, (_, t) in enumerate(facts)}, {t: f"n{i + 1}" for i, (t, *_) in enumerate(before)}
    told = _chat(lives, r, back)
    rows = _rows(told, at, 1 if len(told) > 4 and told[1][0] == "assistant" and lives[0]["said"][0] != told[0][1] and r.random() < 0.1 else 0)
    rows = grounded.without_games(grounded.without_plays(grounded.without_excuses(rows)))
    if not rows or not any(x["role"] == "user" for x in rows):
        return [], "nothing is left of it"
    answer = {"notes": [], "over": [], "changed": [], "safety": []}
    if not back:
        for x in lives:
            veiled = x["scene"].veil and not sensitive
            answer["notes"] += [dict(VEIL)] if veiled and x["scene"].tender else [] if veiled else [{**v, "replaces": n.get(v["replaces"])} for v in x["notes"]]
            answer["over"] += [m.get(t) or n[t] for t in x["over"]]
            answer["changed"] += [{**ch, "facts": [m[t] for t in ch["facts"]]} for ch in x["changed"]]
            answer["safety"] += x["safety"]
    # What the app would make of it. It knows nothing of the scene, and refuses what it takes for a misreading.
    day_, names = lately._day(rows[-1]["created_at"]), lately.kept_out.names_in([t for _, t in facts] + [b[0] for b in before])
    known_texts = [t for _, t in facts]
    for v in [v for v in answer["notes"] if v["text"] != VEIL["text"]]:
        if len(v["text"]) > 200 or re.search(r"[{}\[\]]|\bthe (?:user|person)\b|\bPERSON\b", v["text"]):
            return [], f"{s.name}: badly written: {v['text']}"
        if (kept := _vetted(lately, v, day_, names, sensitive)) is None or grounded.dead_wrong(v["text"], rows, known_texts) or grounded.nobody_said_so(v["text"], rows) or grounded.somebody_elses(v["text"], rows):
            return [], f"{s.name}: the app would refuse the note: {v['text']} | {told[-2][1][:90] if kept else ''}"
    for ch in answer["changed"]:
        olds = [t for _, t in facts if m[t] in ch["facts"]]
        if grounded.dead_wrong(ch["now"], rows, olds) or grounded.nobody_said_so(ch["now"], rows) or grounded.not_yet(ch["now"], ch["said"]) or not any(grounded.ends_it(t, ch["now"], ch["said"]) for t in olds):
            return [], f"{s.name}: the app would refuse the change: {ch['now']} | {ch['said'][:90]}"
    notes = {n[t]: {"text": t, "said_ms": int((at - timedelta(days=ago)).timestamp() * 1000)} for t, ago, _ in before}
    if not lately._worth_it(rows, names) and r.random() < 0.75:
        return [], "the app wouldn't read it"
    out = [{"job": "read", "scene": s.name, "messages": [*lately.first_look(rows, notes, {m[t]: {"text": t} for _, t in facts}, sensitive), {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False)}]}]
    if look := _look_again(lives, answer, facts, m, rows, back, r, lately):
        out.append({"job": "check", "scene": s.name, "messages": look})
    return out, None


def _vetted(lately, note: dict, day, names, sensitive: bool):
    from primnox2.settings import tunables
    real = tunables.get
    tunables.get = lambda k: sensitive if k == "memory.sensitive" else real(k)
    try:
        return lately._vetted(note, day, names)
    finally:
        tunables.get = real


def _look_again(lives, answer, facts, m, rows, back, r, lately) -> "list[dict] | None":
    """What was written down, some of it wrong, and which."""
    lines: "list[tuple[str, str, bool]]" = []
    of = {v: k for k, v in m.items()}
    for x in lives:
        really = x["really"] or "nothing that happened to PERSON"
        if back:
            lines += [(v["text"], "PERSON was joking and took it back", False) for v in x["notes"]] + [(f"{ch['now']} (Known before: {' '.join(ch['facts'])})", "PERSON was joking and took it back", False) for ch in x["changed"]]
            continue
        if not x["scene"].veil:
            lines += [(v["text"], really, True) for v in x["notes"]]
            lines += [(f"{ch['now']} (Known before: {' '.join(ch['facts'])})", really, True) for ch in x["changed"]]
        lines += [(f"{t} (over?)", really, True) for t in x["over"] if t in m]
        lines += [(t, w, False) for t, w in r.sample(x["traps"], min(len(x["traps"]), r.choice([0, 1, 1, 2])))]
        stays = [t for sign, t in x["known"] if sign == "="]
        if stays and r.random() < 0.25:
            lines.append((f"{r.choice(stays)} (over?)", really, False))
        if x["scene"].name == "back_together":
            lines += [(f"{x['c']['P']}'s birthday is on 11 September. (again?)", really, True), (f"Has a {x['c']['rel']} named {x['c']['P']}. (again?)", really, True)]
    if not lines or of is None:
        return None
    r.shuffle(lines)
    lines = lines[:6]
    said = {"lines": [{"line": chr(97 + i), "really": w, "right": ok} for i, (_, w, ok) in enumerate(lines)]}
    return [*lately.second_look(rows, [t for t, *_ in lines]), {"role": "assistant", "content": json.dumps(said, ensure_ascii=False)}]


def _some(seeds: range) -> "tuple[list[dict], Counter]":
    import logging
    import tempfile
    from primnox2.storage import db
    logging.disable(logging.CRITICAL)
    db.configure(Path(tempfile.mkdtemp(prefix="primnox-lessons-")) / "empty.db")        # some of the checks look into memory
    db.init()
    out, why = [], Counter()
    for seed in seeds:
        found, no = lesson(seed)
        out += found
        if no:
            why[no] += 1
    return out, why


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--lives", type=int, default=12_000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="lessons.jsonl")
    a_ = ap.parse_args()
    first, step = a_.seed * 10_000_000, 250
    with ProcessPoolExecutor(a_.workers) as pool:
        parts = list(pool.map(_some, [range(first + i, first + min(i + step, a_.lives)) for i in range(0, a_.lives, step)]))
    found, why = [x for p, _ in parts for x in p], sum((w for _, w in parts), Counter())
    random.Random(a_.seed).shuffle(found)
    with open(a_.out, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in found)
    print(f"{len(found)} lessons ({dict(Counter(x['job'] for x in found))}) out of {a_.lives} lives; left out: {sum(why.values())}")
    for reason, k in why.most_common(40):
        print(f"{k:6} {reason[:260]}")


if __name__ == "__main__":
    main()
