"""What Primnox itself costs and how it holds up, measured on the real engine with a stand-in model.

    python -m scripts.engine_bench                 # every scenario, about four minutes
    python -m scripts.engine_bench many long       # some of them
    python -m scripts.engine_bench --out r.json    # keep the numbers, to compare two versions

No real model, no key, no money: the model answers with exact timing (model.py), so the times left are
Primnox's. Each scenario gets an engine and a data folder of its own; yours is not touched."""
from __future__ import annotations

import argparse
import json
import os
import signal
import statistics as st
import sys
import threading
import time

from .engine import Engine
from .model import Model


def ms(x: float) -> int:
    return round(x * 1000)


def rest(e: Engine) -> dict:
    """Starting, and doing nothing."""
    start = e.start()
    time.sleep(8)
    a = e.usage()
    time.sleep(10)
    b = e.usage()
    return {"start_ms": ms(start), "idle_cpu_percent": round((b["cpu"] - a["cpu"]) * 10, 2), "idle_wakeups_per_s": round((b["wakeups"] - a["wakeups"]) / 10, 1),
            "idle_rss_mb": round(b["rss"]), "threads": b["threads"], "stop_ms": ms(e.stop())}


def turn(e: Engine) -> dict:
    """One short message, twenty times: the time that is Primnox's, before and after the model."""
    e.start()
    cid = e.chat()
    e.ask(cid, "warm up")
    before, first, after = [], [], []
    for i in range(20):
        n = len(e.model.requests)
        r = e.ask(cid, f"hello {i}")
        q = e.model.requests[n]
        before.append(q["at"] - r["sent"])
        first.append(r["first"] - q["at"])
        after.append(r["done"] - e.model.requests[-1]["done"])
    return {"to_the_model_ms": ms(st.median(before)), "first_word_ms": ms(st.median(first)), "after_the_last_word_ms": ms(st.median(after)),
            "request_kb": round(q["bytes"] / 1000, 1)}


def stream(e: Engine) -> dict:
    """A long, fast reply: what each word costs in processor time, events and disk."""
    e.start()
    cid = e.chat()
    e.ask(cid, "warm up")
    size, cpu, rows = _db(e), e.usage()["cpu"], e.sql("SELECT COUNT(*) FROM events")[0][0]
    r = e.ask(cid, "[words=3000,ms=2]")
    q = e.model.requests[-1]
    return {"words": 3000, "model_took_ms": ms(q["done"] - q["at"]), "behind_the_model_ms": ms(r["done"] - q["done"]),
            "cpu_ms": ms(e.usage()["cpu"] - cpu), "events": e.sql("SELECT COUNT(*) FROM events")[0][0] - rows, "db_grew_kb": round((_db(e) - size) / 1000)}


def _db(e: Engine) -> int:
    return sum(p.stat().st_size for p in e.home.glob("primnox.db*"))


def many(e: Engine) -> dict:
    """Several chats at once: how long the last one waits before its model is even asked."""
    e.start()
    chats = [e.chat() for _ in range(8)]
    e.ask(chats[0], "warm up")
    out = {}
    for n in (1, 3, 8):
        start = len(e.model.requests)
        sent = [e.send(c, f"[words=100,ms=20] for {i}") for i, c in enumerate(chats[:n])]
        for tid, _ in sent:
            e.wait(tid)
        asked = sorted(q["at"] for q in e.model.requests[start:])
        out[f"{n}_at_once_last_asked_after_ms"] = ms(asked[-1] - sent[0][1])
    return out


def approvals(e: Engine) -> dict:
    """Chats left waiting for a yes or no. Can another chat still answer?"""
    e.start()
    out = {}
    for n in range(1, 6):
        cid = e.chat()
        tid, _ = e.send(cid, '[tool=run_shell {"command": "echo hi"}]')
        try:
            e.wait(tid, {"permission.request"}, 10)
        except TimeoutError:
            out["blocked_by"] = n - 1
            break
        other = e.chat()
        t0, at = e.send(other, "are you there?")
        try:
            out[f"{n}_waiting_another_chat_answers_ms"] = ms(e.wait(t0, timeout=6)[0] - at)
        except TimeoutError:
            out["another_chat_cannot_answer_when_waiting"] = n
            break
    return out


def long(e: Engine) -> dict:
    """One chat of 150 messages: what is sent each time, and how much of it the last request also began with."""
    e.start()
    cid = e.chat()
    sizes, same, before = [], [], []
    for i in range(150):
        n = len(e.model.requests)
        r = e.ask(cid, f"message {i}: " + "some ordinary words about the plan " * 12)
        q = e.model.requests[n]
        before.append(q["at"] - r["sent"])
        sizes.append(q["bytes"])
        if n:
            a, b = json.dumps(e.model.requests[n - 1]["messages"]), json.dumps(q["messages"])
            k = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            same.append(k / len(a))
    return {"request_kb_at_10_75_150": [round(sizes[i] / 1000) for i in (9, 74, 149)], "prefix_kept_median": round(st.median(same), 3), "prefix_kept_worst": round(min(same), 3),
            "to_the_model_ms_at_10_and_150": [ms(st.median(before[5:15])), ms(st.median(before[-10:]))]}


def leaks(e: Engine) -> dict:
    """Three hundred turns, some cut, stopped or refused: does anything stay behind?"""
    e.start()
    chats = [e.chat() for _ in range(6)]
    for c in chats:
        e.ask(c, "warm up")
    time.sleep(2)
    # Once with all six at it: buffers and the model that finds personal details fill then, and stay.
    warm = [e.send(c, "[words=200,ms=2]")[0] for c in chats]
    [e.wait(t) for t in warm]
    a = e.usage()

    def work(c):
        for i in range(50):
            if i % 10 == 3:
                e.ask(c, "[words=20,ms=1][cut]")
            elif i % 10 == 6:
                tid, _ = e.send(c, "[words=400,ms=10]")
                time.sleep(0.15)
                e.cancel(tid)
                e.wait(tid)
            else:
                e.ask(c, f"turn {i}")
    ts = [threading.Thread(target=work, args=(c,)) for c in chats]
    [t.start() for t in ts]
    [t.join() for t in ts]
    time.sleep(3)
    b = e.usage()
    return {k: round(b[k] - a[k], 1) for k in ("rss", "threads", "fds")} | {"db_mb": round(_db(e) / 1e6, 1), "events_rows": e.sql("SELECT COUNT(*) FROM events")[0][0],
            "events_share_of_db": _share(e)}


def _share(e: Engine) -> float:
    total = e.sql("SELECT SUM(LENGTH(payload) + 150) FROM events")[0][0] or 0
    words = e.sql("SELECT SUM(LENGTH(text)) FROM messages")[0][0] or 1
    return round(total / words, 1)


def stop(e: Engine) -> dict:
    """Stop, pressed in the middle of a reply: until the screen says so, and until the model is let go."""
    e.start()
    cid = e.chat()
    e.ask(cid, "warm up")
    said, dropped = [], []
    for _ in range(5):
        tid, _at = e.send(cid, "[words=2000,ms=10]")
        e.wait(tid, {"token"})
        time.sleep(0.2)
        at = time.time()
        e.cancel(tid)
        said.append(e.wait(tid)[0] - at)
        end = time.time() + 5
        while "dropped" not in e.model.requests[-1] and time.time() < end:
            time.sleep(0.01)
        dropped.append(e.model.requests[-1].get("dropped", at + 99) - at)
    return {"screen_ms": ms(st.median(said)), "model_let_go_ms": ms(st.median(dropped))}


def crash(e: Engine) -> dict:
    """Killed in the middle of a reply (a power cut, for the program): what is there afterwards."""
    e.start()
    cid = e.chat()
    e.ask(cid, "kept")
    tid, _ = e.send(cid, "[words=500,ms=10]")
    e.wait(tid, {"token"})
    time.sleep(1.5)
    os.kill(e.proc.pid, signal.SIGKILL)
    e.proc.wait()
    ok = e.sql("PRAGMA integrity_check")[0][0]
    again = e.start()
    turns = e.call("GET", f"/conversations/{cid}/history")["turns"]
    t = next(t for t in turns if t["turn_id"] == tid)
    words = len(((t.get("assistant_message") or {}).get("text") or "").split())
    r = e.ask(cid, "and now?")
    return {"database": ok, "start_again_ms": ms(again), "turn_after": t["status"], "words_kept_of_about_150": words, "next_message": r["how"]}


def cut(e: Engine) -> dict:
    """The model's line drops half way, and a model that answers with errors."""
    e.start()
    cid = e.chat()
    n = len(e.model.requests)
    r = e.ask(cid, "[words=40,ms=1][cut]", timeout=90)
    calls = len(e.model.requests) - n
    out = {"dropped": r["how"], "dropped_calls": calls, "dropped_took_ms": ms(r["done"] - r["sent"])}
    for code in (500, 429, 401):
        c, n = e.chat(), len(e.model.requests)
        r = e.ask(c, f"[status={code}]", timeout=90)
        out[f"{code}"] = f"{r['how']} after {len(e.model.requests) - n} calls, {ms(r['done'] - r['sent'])} ms"
    return out


ALL = [rest, turn, stream, many, approvals, long, leaks, stop, crash, cut]


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.engine_bench", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("only", nargs="*", choices=[[], *[f.__name__ for f in ALL]], help=", ".join(f.__name__ for f in ALL))
    ap.add_argument("--out")
    ap.add_argument("--port", type=int, default=4177)
    args = ap.parse_args()
    results = {}
    for f in ALL:
        if args.only and f.__name__ not in args.only:
            continue
        e = Engine((m := Model()).url, port=args.port)
        e.model = m
        try:
            results[f.__name__] = f(e)
        except Exception as exc:                               # noqa: BLE001 - the other scenarios still count
            results[f.__name__] = {"error": f"{type(exc).__name__}: {exc}"[:300]}
        finally:
            if e.proc and e.proc.poll() is None:
                e.proc.kill()
                e.proc.wait()
            m.server.shutdown()
        print(f"{f.__name__:10} {(f.__doc__ or '').splitlines()[0]}\n" + "\n".join(f"           {k}: {v}" for k, v in results[f.__name__].items()), flush=True)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(results, fh, indent=1)
    return 1 if any("error" in r for r in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
