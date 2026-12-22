"""Load and stability check for the Primnox backend, HTTP API plus the turns/events tables only.

  (a) 50 short messages in ONE conversation, one after another: latency and status of each turn;
  (c) in that same chat: "what was the 3rd thing I asked you?", checked against what was sent;
  (b) 10 conversations started at once (threads), one turn each: how many complete, fail or hang;
  (d) a JSON summary printed and written to results/stress-<timestamp>.json.

The messages are one-line questions so the run costs very little. It reads the
database exactly as run.py does and answers any permission or question prompt
conservatively (deny / first option) so a prompt cannot masquerade as a hang.

Usage (from the repo root):
  backend/venv/Scripts/python.exe scripts/cua_scenarios/stress_v10.py [--messages 50] [--parallel 10]
      [--timeout 300] [--skip-parallel]
"""
from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import primnox_key  # noqa: F401,E402  - sends the app's key to it

HERE = Path(__file__).parent
BACKEND = "http://127.0.0.1:4109"
DB = Path.home() / "Documents" / "Primnox2" / "primnox.db"
FINAL = {"completed", "failed", "cancelled"}

# The 3rd message must be recognisable in a later recall question.
FIXED = ["what is 2 plus 2? one word", "name one primary colour, one word", "what is the capital of Norway? one word"]
THIRD_MARKERS = ("norway", "oslo")


def _http(method: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BACKEND + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"{}")


def _events(turn_id: str) -> list[tuple[str, dict]]:
    db = sqlite3.connect(DB, timeout=30)
    try:
        rows = db.execute("SELECT kind, payload FROM events WHERE turn_id=? ORDER BY sequence", (turn_id,)).fetchall()
    finally:
        db.close()
    out = []
    for kind, payload in rows:
        try:
            out.append((kind, json.loads(payload)))
        except (TypeError, json.JSONDecodeError):
            out.append((kind, {}))
    return out


def _status(turn_id: str) -> str:
    db = sqlite3.connect(DB, timeout=30)
    try:
        row = db.execute("SELECT status FROM turns WHERE id=?", (turn_id,)).fetchone()
    finally:
        db.close()
    return row[0] if row else "missing"


def new_conversation(title: str) -> str:
    conv = _http("POST", "/conversations", {"title": title, "incognito": False})
    return conv.get("id") or conv.get("conversation", {}).get("id")


def run_turn(conv_id: str, text: str, timeout: float) -> dict:
    """Send one turn and wait for it. status: completed / failed / cancelled / hang / error."""
    started = time.time()
    rec = {"text": text, "turn_id": None, "status": "error", "seconds": None, "reply": "", "prompts": 0, "error": None}
    try:
        turn = _http("POST", f"/conversations/{conv_id}/turns", {"text": text})
        turn_id = turn.get("id") or turn.get("turn", {}).get("id") or turn.get("turn_id")
    except Exception as exc:  # the POST itself failed: server down or rejected
        rec["error"] = f"{type(exc).__name__}: {exc}"
        rec["seconds"] = round(time.time() - started, 2)
        return rec
    rec["turn_id"] = turn_id
    answered: set[str] = set()
    status = "queued"
    while time.time() - started < timeout:
        try:
            for kind, p in _events(turn_id):
                if kind in ("permission.request", "question.asked") and p.get("job_id") not in answered:
                    answered.add(p.get("job_id"))
                    rec["prompts"] += 1
                    choice = "deny"
                    if kind == "question.asked":
                        opts = [o for o in (p.get("options") or []) if isinstance(o, dict) and o.get("id")]
                        choice = opts[0]["id"] if opts else "none"
                    _http("POST", f"/permissions/{p.get('job_id')}", {"choice": choice})
            status = _status(turn_id)
        except Exception as exc:
            rec["error"] = f"{type(exc).__name__}: {exc}"
        if status in FINAL:
            break
        time.sleep(0.5)
    else:
        status = "hang"
        try:
            _http("POST", f"/turns/{turn_id}/cancel", {})
        except Exception:
            pass
    rec["status"] = status
    rec["seconds"] = round(time.time() - started, 2)
    try:
        rec["reply"] = next(((p.get("assistant_message") or {}).get("text") or ""
                             for k, p in _events(turn_id) if k == "turn.completed"), "")
    except Exception:
        pass
    return rec


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    return round(s[max(0, math.ceil(q * len(s)) - 1)], 2)


def latency_stats(recs: list[dict]) -> dict:
    ok = [r["seconds"] for r in recs if r["status"] == "completed" and r["seconds"] is not None]
    return {"n": len(ok), "p50_s": pct(ok, 0.5), "p95_s": pct(ok, 0.95), "max_s": max(ok) if ok else None}


def counts(recs: list[dict]) -> dict:
    return {"total": len(recs),
            "completed": sum(r["status"] == "completed" for r in recs),
            "failed": sum(r["status"] in ("failed", "cancelled") for r in recs),
            "hung": sum(r["status"] == "hang" for r in recs),
            "errors": sum(r["status"] == "error" for r in recs),
            "empty_replies": sum(r["status"] == "completed" and not r["reply"].strip() for r in recs),
            "prompts_answered": sum(r["prompts"] for r in recs)}


def failures(recs: list[dict], phase: str) -> list[dict]:
    return [{"phase": phase, "turn_id": r["turn_id"], "status": r["status"], "text": r["text"][:80],
             "seconds": r["seconds"], "error": r["error"]}
            for r in recs if r["status"] != "completed" or not r["reply"].strip()]


def sequential(n: int, timeout: float) -> tuple[str, list[dict]]:
    conv = new_conversation("[stress] sequential")
    messages = FIXED + [f"what is {i} plus {i + 3}? one word" for i in range(4, n + 1)]
    recs = []
    for i, text in enumerate(messages[:n], 1):
        r = run_turn(conv, text, timeout)
        recs.append(r)
        print(f"  seq {i:>2}/{n}: {r['status']} {r['seconds']}s", flush=True)
    return conv, recs


def parallel(n: int, timeout: float) -> list[dict]:
    recs: list[dict | None] = [None] * n

    def worker(i: int) -> None:
        try:
            conv = new_conversation(f"[stress] parallel {i + 1}")
            recs[i] = run_turn(conv, f"what is {i + 20} times 2? one word", timeout)
        except Exception as exc:
            recs[i] = {"text": f"parallel {i + 1}", "turn_id": None, "status": "error", "seconds": None,
                       "reply": "", "prompts": 0, "error": f"{type(exc).__name__}: {exc}"}

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout + 60)
    return [r or {"text": "?", "turn_id": None, "status": "hang", "seconds": None, "reply": "", "prompts": 0,
                  "error": "thread did not finish"} for r in recs]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--messages", type=int, default=50)
    ap.add_argument("--parallel", type=int, default=10)
    ap.add_argument("--timeout", type=float, default=300)
    ap.add_argument("--skip-parallel", action="store_true")
    args = ap.parse_args()

    stamp = time.strftime("%Y%m%d-%H%M%S")
    summary: dict = {"started": stamp, "backend": BACKEND, "timeout_s": args.timeout}
    fails: list[dict] = []

    print(f"(a) {args.messages} sequential messages", flush=True)
    conv, seq = sequential(args.messages, args.timeout)
    summary["sequential"] = {**counts(seq), "latency": latency_stats(seq)}
    fails += failures(seq, "sequential")

    print("(c) recall of the 3rd message", flush=True)
    recall = run_turn(conv, "what was the 3rd thing I asked you in this chat?", args.timeout)
    low = recall["reply"].lower()
    summary["recall"] = {"turn_id": recall["turn_id"], "status": recall["status"], "seconds": recall["seconds"],
                         "expected_any_of": list(THIRD_MARKERS),
                         "correct": any(m in low for m in THIRD_MARKERS), "reply": recall["reply"][:400]}
    if recall["status"] != "completed":
        fails += failures([recall], "recall")

    if not args.skip_parallel:
        print(f"(b) {args.parallel} conversations at once", flush=True)
        par = parallel(args.parallel, args.timeout)
        summary["parallel"] = {**counts(par), "latency": latency_stats(par)}
        fails += failures(par, "parallel")

    summary["failures"] = fails
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    path = out_dir / f"stress-{stamp}.json"
    path.write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    print("written to", path)


if __name__ == "__main__":
    main()
