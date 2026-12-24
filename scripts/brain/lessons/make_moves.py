"""Lessons for the chat itself: python scripts/brain/lessons/make_moves.py --chats 6000 --out moves.jsonl

What to do first with a message and what to say after a tool, out of moves.py. Each question is what the app itself sends
(asking.py): its instructions, short or full, its tools, what is known of the person. Sums are worked out here by running
the very code the answer calls for."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import random
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE.parent) not in sys.path:
    sys.path.insert(0, str(HERE.parent))

import asking  # noqa: E402
from lessons import moves as M, style  # noqa: E402
from lessons.make import _more, _others  # noqa: E402
from lessons.scene import Scene, _fill, a, slots  # noqa: E402

# By how many different ones there are: "the capital of new zealand" seventeen times over teaches nothing but itself. What
# keeps the model as good at everything else is replay.py.
SHARE = {"asked": 13, "told": 13, "known": 6, "task": 3, "plain": 4, "small": 1.5, "heart": 5, "secret": 3, "forget": 5, "recall": 5, "past": 4, "web": 14, "link": 4, "sum": 12, "sum_again": 1, "pc": 3, "cal": 5, "orders": 1, "incognito": 2}
AS_IS = {"link", "task", "orders", "sum", "sum_again", "secret"}         # a typo would change what is asked
CALM = [m for m in M.MOVES if m["kind"] in ("plain", "small", "task")]
ZONES = ["UTC+00:00", "UTC+05:30", "UTC+01:00", "UTC+02:00", "UTC-05:00", "UTC-08:00", "UTC+09:00", "UTC+08:00"]


def _run(code: str) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(code, {})                          # noqa: S102 - the code stands in moves.py
    return out.getvalue().strip()


def _typed(text: str, kind: str, r: random.Random) -> str:
    if kind in AS_IS:
        return text
    text = style.finished(style.template(text, "-", r) if "{" in text else text, "", r)
    return text


def lesson(seed: int) -> "tuple[list[dict], str | None]":
    r = random.Random(seed)
    kind = r.choices(list(SHARE), list(SHARE.values()))[0]
    of = [m for m in M.MOVES if m["kind"] == kind]
    m = r.choices(of, [x.get("weight", 1.0) for x in of])[0]
    today = date(2026, 1, 5) + timedelta(days=r.randrange(1080))
    s = Scene("move", [], who=m.get("who", "other"))
    c = slots(r, s)
    _more(c, s, r, today)
    c.update(M.slots(r, c, today))
    c["a_job"] = a(c["job"])
    fill = lambda t: _fill(t, c)                                                               # noqa: E731
    say = fill(style.template(r.choice(m["say"]), "-", r) if kind not in AS_IS else r.choice(m["say"]))
    if kind not in AS_IS:
        say = style.finished(say, "", r)
    c["when_w"] = "now" if "right now" in say.lower() else c["weekday"] if c["weekday"] in say.lower() else "weekend" if "wochenende" in say.lower() else "tomorrow"
    fact = fill(m["forget"]) if m.get("forget") else None
    known = [fill(k) for k in m["known"]]
    if "about me, everything" not in say.lower():
        around = Scene("move", [], about={"asked": "food,self,work,family,pet,health,ways", "told": "food,self,work,home,family,pet,health,hobby,study", "known": "food,self,work,home,family,pet"}.get(kind, "none"), known=[f"={k}" for k in m["known"]])
        known += [k for k in _others(around, c, r) if k != fact]
    r.shuffle(known)
    before, replies = [], []
    for x in r.sample(CALM, r.choice([0, 0, 0, 1, 1, 2])):
        before.append(fill(r.choice(x["say"])))
        replies.append(fill(r.choice(x["answer"])))
    window = asking.SMALL if r.random() < 0.55 else asking.FULL
    messages = asking.for_chat(known, [*before, say], window, bool(m.get("incognito")), replies)
    stamp = f"Today is {today:%A %d %B %Y} ({r.choice(ZONES)})"
    old = (today - timedelta(days=r.randint(3, 300))).isoformat()
    messages = [{**x, "content": re.sub(r"\(20\d\d-\d\d-\d\d\)", f"({old})", re.sub(r"Today is \w+ \d\d \w+ \d{4} \(UTC[+-]\d\d:\d\d\)", stamp, x["content"]))} if x["role"] == "system" else x for x in messages]
    if m["call"] is None:
        return [{"job": "move", "scene": kind, "messages": [*messages, {"role": "assistant", "content": fill(r.choice(m["answer"]))}]}], None
    tool, args = m["call"]
    args = {k: [fill(v) for v in w] if isinstance(w, list) else fill(w) if isinstance(w, str) else w for k, w in args.items()}
    if f'<tool name="{tool}">' not in " ".join(x["content"] for x in messages if x["role"] == "system"):
        return [], f"{kind}: {tool} isn't offered"
    if m["back"] == "run":
        c["out"] = _run(args["code"])
        result = {"status": "success", "summary": "ran in 0.1 s", "output": c["out"]}
    else:
        c["fact"] = fact or ""
        result = {"status": "error" if m.get("error") else "success", "summary": fill(m["back"][0]), "output": fill(m["back"][1])}
    out = [] if m.get("error") else [{"job": "move", "scene": kind, "messages": [*messages, {"role": "assistant", "content": asking.call_block(tool, args)}]}]
    if m.get("error") or r.random() < 0.5:
        then = asking.call_block(tool, {k: fill(v) for k, v in m["retry"].items()}) if m.get("retry") else (f"Yes, {c['odd']} is prime." if c["out"] == "True" else f"No, {c['odd']} isn't prime.") if m.get("prime") else fill(r.choice(m["then"]))
        out.append({"job": "after", "scene": kind, "messages": [*asking.after(messages, {"call": tool, "arguments": args, "result": result}, say), {"role": "assistant", "content": then}]})
    return out, None


def _some(seeds: range) -> "tuple[list[dict], Counter]":
    import logging
    logging.disable(logging.CRITICAL)
    asking.home()
    out, why = [], Counter()
    for seed in seeds:
        found, no = lesson(seed)
        out += found
        if no:
            why[no] += 1
    return out, why


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--chats", type=int, default=6_000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="moves.jsonl")
    a_ = ap.parse_args()
    # The app's small encoder looks at each fact. With all cores in every worker they stood in each other's way.
    os.environ.update(OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    first, step = a_.seed * 10_000_000, 200
    with ProcessPoolExecutor(a_.workers) as pool:
        parts = list(pool.map(_some, [range(first + i, first + min(i + step, a_.chats)) for i in range(0, a_.chats, step)]))
    found, why = [x for p, _ in parts for x in p], sum((w for _, w in parts), Counter())
    random.Random(a_.seed).shuffle(found)
    with open(a_.out, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in found)
    print(f"{len(found)} lessons ({dict(Counter(x['scene'] for x in found))}) out of {a_.chats} chats; left out: {dict(why)}")


if __name__ == "__main__":
    main()
