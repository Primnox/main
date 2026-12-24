"""The exam: how well a model does the jobs Primnox gives it, in Primnox's own code.

  python scripts/brain/exam.py --url http://127.0.0.1:11434 --model gemma4:e2b [--subject reads] [--only name,name] [--workers 1] [--out scores.json]

moves   what it does first with a message (`exam/moves.json`, 79 messages): saves it, looks it up, works it out, or just
        answers, and what it says once a tool has done its work. Asked twice, with the short instructions a small window
        gets and with the full ones.

reads   a chat is read for memory (memory/lately.py): `exam/reads.json`, 138 chats written by hand for the two rounds of
        edge cases of December 2026. Each says what must be known afterwards and what must never be.

Two marks for each chat. "alone": what the model wrote down at first sight. "in the app": what is known in the end, after
the second look and the checks in memory/grounded.py. The first says how good the model is, the second what a person gets.
None of these chats may stand in the lessons (tests/test_brain_lessons.py)."""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "backend")]
DAY = datetime(2026, 12, 24)                    # the chats speak of "tomorrow" and "on Monday"


def cases(subject: str = "reads") -> "list[dict]":
    return json.loads((HERE / "exam" / f"{subject}.json").read_text(encoding="utf-8"))


def _judge(case: dict, lines: "list[str]", days: "list[str | None]") -> "list[str]":
    all_, wrong = "\n".join(lines), []
    if case["must"] and not re.search(case["must"], all_, re.M):
        wrong.append(f"lacks {case['must']}")
    if case["never"] and (said := re.search(case["never"], all_, re.M)):
        wrong.append(f"says {said.group(0)!r}")
    if case.get("day") and case["day"] not in days:
        wrong.append(f"has the day {days or 'nowhere'}, not {case['day']}")
    return wrong


def _alone(answer: "dict | None", given: "dict[str, str]", notes: "list[str]") -> "tuple[list[str], list[str | None]]":
    """What would be known if the model's first answer were taken as it is."""
    if not isinstance(answer, dict):
        return [*given.values(), *notes], []
    gone, lines, days = set(), [], []
    for c in answer.get("changed") or []:
        if isinstance(c, dict):
            gone |= {str(f) for f in c.get("facts") or []}
            lines.append(str(c.get("now") or ""))
    gone |= {str(o) for o in answer.get("over") or []}
    for n in answer.get("notes") or []:
        if isinstance(n, dict):
            gone.add(str(n.get("replaces")))
            lines.append(str(n.get("text") or ""))
            days.append(n.get("when"))
    kept = [text for name, text in given.items() if name not in gone] + [text for i, text in enumerate(notes) if f"n{i + 1}" not in gone]
    return [*kept, *lines, *map(str, answer.get("safety") or [])], days


def sit(case: dict, url: str, model: str) -> dict:
    """One chat, in a home of its own."""
    logging.disable(logging.CRITICAL)
    home = tempfile.mkdtemp(prefix="primnox-exam-")
    os.environ.update(PRIMNOX2_HOME=home, PRIMNOX_HOME=home, HF_HUB_OFFLINE="1", TQDM_DISABLE="1")
    if datetime.now().date() != DAY.date():
        from freezegun import freeze_time
        import primnox2.memory.lately  # noqa: F401 - imported first, so that its clock is held too
        freeze_time(DAY.replace(hour=12), tick=True).start()
    from primnox2.chat import turns
    from primnox2.memory import agent, kept_out, lately, service as memory
    from primnox2.models import oneshot
    from primnox2.settings import tunables
    from primnox2.storage import db
    db.configure(Path(home) / "exam.db")
    db.init()
    agent.submit = lambda *a, **k: None
    oneshot.active_is_local = lambda: True      # the checks for a small model on this PC are on
    lately.oneshot_is_local = lambda: True
    real, allowed = tunables.get, [bool(case.get("kept_while_allowed"))]
    tunables.get = lambda key: allowed[0] if key == "memory.sensitive" else real(key)
    for fact in case["known"]:
        memory.remember(fact)
    noon = int(DAY.replace(hour=12).timestamp() * 1000)
    for new, olds in (case.get("away") or {}).items():
        put_away = []
        for fact in olds:
            memory.remember(fact)
            put_away.append(next(m for m in memory.live() if m["text"] == fact))
        lately._change([{"facts": put_away, "said": "x", "now": new}], [{"role": "user", "text": "x", "created_at": noon - 4 * 86_400_000}], turns.create_conversation()["id"])
    before = turns.create_conversation()["id"]
    for i, note in enumerate(case.get("notes") or []):
        with db.tx() as c:
            c.execute("INSERT INTO memory_lately (id, conversation_id, text, when_day, tender, said_ms, until_ms) VALUES (?,?,?,?,?,?,?)",
                      (f"ltl_{i}", before, note, None, 1, noon - 9_000_000, noon + 9 * 86_400_000))
    allowed[0] = bool(case.get("sensitive"))
    given = {}
    cid, hour = turns.create_conversation()["id"], case.get("at", 12)
    at = int(DAY.replace(hour=int(hour), minute=int(hour % 1 * 60)).timestamp() * 1000)
    for i, text in enumerate(case["said"]):
        kept_out.heard(text)
        turn = turns.create_turn(cid, text)["turn_id"]
        turns.complete(turn, "Okay.")
        with db.tx() as c:
            c.execute("UPDATE turns SET created_at = ? WHERE id = ?", (at + i * 1000, turn))
            c.execute("UPDATE messages SET created_at = ? WHERE turn_id = ?", (at + i * 1000, turn))
    asked = []

    def call(messages, schema, **kw):
        kw.pop("background", None)
        r = oneshot.complete_json(messages, schema, model=model, base_url=url, **kw)
        if not asked:
            for line in messages[-1]["content"].split("Known facts:\n")[-1].split("\n\nThe chat")[0].splitlines():
                name, _, text = line.partition(" ")
                if text:
                    given[name] = text
        asked.append({"messages": messages, "answer": r.data, "raw": r.raw, "error": r.error, "ms": r.duration_ms})
        return r

    started = time.monotonic()
    lately.read(cid, call=call)
    rows = lately.rows()
    known = [r["text"] for r in rows] + [m["text"] for m in memory.live() if not m["superseded_by"]]
    out = {"name": case["name"], "seconds": round(time.monotonic() - started, 1), "calls": len(asked), "known": known,
           "app": _judge(case, known, [r["when_day"] for r in rows]), "answers": [a["answer"] for a in asked], "errors": [a["error"] for a in asked if a["error"]]}
    # A chat that never goes to the model is Primnox's work, not the model's. And no answer is no right one: "nothing to
    # write down" was right for half of the chats, and a server that had died passed them (2026-12-24).
    out["alone"] = _judge(case, *_alone(asked[0]["answer"], given, case.get("notes") or [])) if asked else None
    if asked and asked[0]["answer"] is None:
        out["alone"] = out["app"] = [f"no answer: {asked[0]['error']}"]
    return out


def _say(url: str, model: str, messages: "list[dict]") -> str:
    """One answer, thinking off: from Ollama, or a server that speaks like OpenAI's."""
    root = url.rstrip("/").removesuffix("/v1")
    ways = ((f"{root}/api/chat", {"model": model, "messages": messages, "stream": False, "think": False, "options": {"temperature": 0, "num_predict": 500, "num_ctx": 32_768}}),
            (f"{root}/v1/chat/completions", {"model": model, "messages": messages, "stream": False, "temperature": 0, "max_tokens": 500, "chat_template_kwargs": {"enable_thinking": False}}))
    for at, body in ways:
        req = urllib.request.Request(at, data=json.dumps(body).encode(), headers={"content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=900) as r:
                got = json.load(r)
            return (got.get("message") or got["choices"][0]["message"])["content"] or ""
        except urllib.error.HTTPError as e:
            if e.code != 404 or at == ways[-1][0]:
                raise
    return ""


def move(case: dict, url: str, model: str, window: int) -> dict:
    """What it does with one message."""
    logging.disable(logging.CRITICAL)
    import asking
    asking.home()
    messages = asking.for_chat(case.get("known") or [], case["said"], window, bool(case.get("incognito")))
    if did := case.get("did"):
        messages = asking.after(messages, did, case["said"][-1])
    started, wrong = time.monotonic(), []
    try:
        reply = _say(url, model, messages)
    except (OSError, KeyError, ValueError) as e:
        return {"name": case["name"], "window": window, "seconds": 0.0, "reply": "", "app": [f"no answer: {e}"], "alone": [f"no answer: {e}"], "errors": [f"didn't answer: {e}"]}
    did_, args = asking.first_move(reply)
    if did_ not in case["want"].split("|"):
        wrong.append(f"{did_}, not {case['want']}")
    elif did_ != "answer":
        if "malformed" in args or case.get("args") and not re.search(case["args"], json.dumps(args, ensure_ascii=False)):
            wrong.append(f"calls it with {json.dumps(args, ensure_ascii=False)[:120]}")
    else:
        if case.get("must") and not re.search(case["must"], reply):
            wrong.append(f"lacks {case['must']}")
        if case.get("never") and (said := re.search(case["never"], reply)):
            wrong.append(f"says {said.group(0)!r}")
        if case.get("words") and len(reply.split()) > case["words"]:
            wrong.append(f"{len(reply.split())} words, not {case['words']}")
    return {"name": case["name"], "window": window, "seconds": round(time.monotonic() - started, 1), "reply": reply, "app": wrong, "alone": wrong, "errors": []}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    ap.add_argument("--model", default="gemma4:e2b")
    ap.add_argument("--subject", choices=["reads", "moves", "all"], default="all")
    ap.add_argument("--window", type=int, default=0, help="moves: only with this much room")
    ap.add_argument("--only", default="")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    only = set(filter(None, a.only.split(",")))
    from asking import FULL, SMALL
    todo = [(sit, (c, a.url, a.model)) for c in cases("reads") if a.subject != "moves" and (not only or c["name"] in only)]
    todo += [(move, (c, a.url, a.model, w)) for w in ([a.window] if a.window else [SMALL, FULL]) for c in cases("moves") if a.subject != "reads" and (not only or c["name"] in only)]
    done, started = [], time.monotonic()
    with ProcessPoolExecutor(a.workers, max_tasks_per_child=1) as pool:
        for f in as_completed([pool.submit(how, *what) for how, what in todo]):
            r = f.result()
            done.append(r)
            mark = "" if r.get("window") else " alone" if r["alone"] == [] else " -----" if r["alone"] is None else " ALONE"
            print("ok " if not r["app"] else "BAD", f"{r['seconds']:6.1f}s{mark}", r["name"], r.get("window") or "", *r["app"], flush=True)
            if a.out:
                Path(a.out).write_text(json.dumps(done, ensure_ascii=False, indent=1), encoding="utf-8")
            if len(done) >= 3 and all("didn't answer" in str(d["errors"]) for d in done[-3:]):
                pool.shutdown(cancel_futures=True)
                sys.exit(f"{a.url} has stopped answering. {len(done) - 3} chats were read, and no mark is given.")
    moves, done = [r for r in done if r.get("window")], [r for r in done if not r.get("window")]
    for w in sorted({r["window"] for r in moves}):
        of = [r for r in moves if r["window"] == w]
        print(f"moves, with {'short' if w == SMALL else 'full'} instructions: {sum(not r['app'] for r in of)} of {len(of)} right")
    if not done:
        return
    asked = [r for r in done if r["alone"] is not None]
    print(f"reads: in the app {sum(not r['app'] for r in done)} of {len(done)} right; the model alone {sum(not r['alone'] for r in asked)} of {len(asked)}; "
          f"{round(time.monotonic() - started)} s")


if __name__ == "__main__":
    main()
