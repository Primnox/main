"""Memory against a BLIND dataset: written from a spec by someone who never saw
this code, frozen before the first run.

`bench_memory.py` was tuned against its own corpora — every miss there was
looked at and fixed — so its scores are development scores. This is the test.

Rules this script enforces, because the point is that they cannot be broken by
accident:

  * The TEST split prints aggregates only. `--misses` is refused for it: a
    miss read is a miss tuned against, and the set is then spent.
  * Every rate carries a 95% Wilson interval. 12/12 is "somewhere between 74%
    and 100%", and should be read that way.
  * Ground truth is the dataset's. Nothing here reinterprets it.

Query modes (how the question becomes a search):

  question  the user's question verbatim, no date. The floor.
  oracle    the question verbatim plus the dataset's own `as_of`. Retrieval
            alone, with time handed over — an upper bound for time questions.
  model     a local model (Ollama, qwen2.5:7b-instruct by default) is given the
            question, today's date and the recall_memory tool's own description,
            and writes {query, as_of} itself. The realistic one.

Load paths:

  chat      `remember()` one statement at a time, with the clock set to that
            statement's date — the path a conversation takes.
  import    `import_many()` with each statement's date.

Usage:
    python scripts/bench_memory_blind.py --split dev --misses
    python scripts/bench_memory_blind.py --split test --query oracle
    python scripts/bench_memory_blind.py --split test --query model --load chat
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

DEFAULT_DATA = Path(tempfile.gettempdir()) / "claude" / "C--Users-aniketh-Projects-Primnox" / \
    "af93c951-661c-46e7-a4d6-66d8a37d28d3" / "scratchpad" / "blind"


def wilson(k: int, n: int) -> tuple[float, float, float] | None:
    """Point estimate and 95% Wilson interval, in percent."""
    if n == 0:
        return None
    z = 1.96
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return round(100 * p, 1), round(100 * max(0.0, centre - half), 1), round(100 * min(1.0, centre + half), 1)


def fmt(k: int, n: int) -> str:
    w = wilson(k, n)
    return "   n/a" if w is None else f"{w[0]:5.1f}% [{w[1]:5.1f}–{w[2]:5.1f}]  ({k}/{n})"


def ms(date: str, end_of_day: bool = False) -> int:
    d = datetime.fromisoformat(date).replace(tzinfo=timezone.utc)
    return int(d.timestamp() * 1000) + (86_400_000 - 1 if end_of_day else 12 * 3_600_000)


# ── the model as query writer ────────────────────────────────────────────────
def model_query(question: str, today: str, model: str, tool_description: str) -> dict:
    prompt = (
        f"Today is {today}. You are deciding how to call a memory tool.\n\n"
        f"Tool recall_memory: {tool_description}\n"
        "Arguments: query (string, what to look for), as_of (optional, YYYY-MM or "
        "YYYY-MM-DD — only when the user asks how things were at an earlier time).\n\n"
        f"User: {question}\n\n"
        'Reply with JSON only: {"query": "...", "as_of": null or "YYYY-MM-DD"}')
    body = json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json",
                       "options": {"temperature": 0}}).encode()
    req = urllib.request.Request("http://localhost:11434/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        raw = json.loads(r.read())["response"]
    try:
        out = json.loads(raw)
    except json.JSONDecodeError:
        return {"query": question, "as_of": None, "malformed": True}
    as_of = out.get("as_of")
    if as_of in ("", "null", "None"):
        as_of = None
    return {"query": str(out.get("query") or question), "as_of": as_of}


# ── one scenario ─────────────────────────────────────────────────────────────
def run_scenario(sc: dict, load: str, query_mode: str, model: str) -> dict:
    from primnox2.storage import db
    path = Path(tempfile.mkdtemp(prefix="blind-")) / "primnox.db"
    db.configure(path)
    db.init()
    from primnox2.memory import service as mem
    from primnox2.tools import builtins  # noqa: F401
    from primnox2.tools.registry import get as get_tool

    statements = sorted(sc["statements"], key=lambda s: (s["date"], s["id"]))
    if load == "import":
        mem.import_many([{"text": s["text"], "created_at": ms(s["date"])} for s in statements])
    else:
        real_now = mem.now_ms
        try:
            for s in statements:
                stamp = ms(s["date"])
                mem.now_ms = lambda stamp=stamp: stamp
                try:
                    mem.remember(s["text"])
                except (mem.MemoryRejected, mem.MemoryTooLong, ValueError):
                    pass   # a refusal is the system's answer; scored as a miss downstream
        finally:
            mem.now_ms = real_now

    rows = [dict(r) for r in db.connect().execute("SELECT * FROM memories")]
    sid_of_text = {s["text"].strip(): s["id"] for s in statements}
    sid = {r["id"]: sid_of_text.get(r["text"].strip()) for r in rows}

    # supersession, by (old, successor) pair
    truth = {(old, s["id"]) for s in statements for old in s.get("replaces", [])}
    replaced_ever = {old for old, _ in truth}
    got = {(sid[r["id"]], sid.get(r["superseded_by"])) for r in rows if r.get("superseded_by")}
    sup = {"true": len(truth), "predicted": len(got), "correct": len(got & truth),
           "false_retire": sum(1 for old, _ in got if old not in replaced_ever)}

    tool_desc = get_tool("recall_memory").description
    today_ms = ms(sc["today"], end_of_day=True)
    current_stale = {old for old, new in truth}  # replaced by something dated <= today (all are)
    qs = []
    for q in sc["questions"]:
        if query_mode == "question":
            query, as_of, malformed = q["text"], None, False
        elif query_mode == "oracle":
            query, as_of, malformed = q["text"], (q.get("as_of") or None), False
        else:
            mq = model_query(q["text"], sc["today"], model, tool_desc)
            query, as_of, malformed = mq["query"], mq["as_of"], mq.get("malformed", False)
        if as_of and mem.parse_as_of(as_of) is None:
            as_of = None
        hits = mem.search(query, limit=10, as_of=as_of)
        if as_of is None:
            # "now" for the scenario is its own `today`, not the wall clock
            hits = [h for h in hits if h["created_at"] <= today_ms]
        ids = [sid.get(h["id"]) for h in hits]
        answers = set(q.get("answer_ids") or [])
        k = max(1, len(answers))
        qs.append({
            "type": q["type"], "malformed": malformed,
            "top1": bool(ids) and ids[0] in answers,
            "top3": bool(answers & set(ids[:3])),
            "all_k2": bool(answers) and answers <= set(ids[:k + 2]),
            "recall_k2": (len(answers & set(ids[:k + 2])) / len(answers)) if answers else None,
            "empty": not ids,
            "stale_top": q["type"] == "current" and bool(ids) and ids[0] in current_stale,
            "model_as_of": as_of if query_mode == "model" else None,
            "true_as_of": q.get("as_of"),
            "id": q["id"], "text": q["text"], "query": query, "want": sorted(answers),
            "got": ids[:3],
        })
    return {"scenario": sc["scenario"], "sup": sup, "qs": qs}


# ── reporting ────────────────────────────────────────────────────────────────
def report(results: list[dict], show_misses: bool) -> None:
    qs = [q for r in results for q in r["qs"]]
    print(f"\n{len(results)} scenarios, {len(qs)} questions")
    print(f"{'':<10}{'top-1':>36}{'top-3':>36}")
    for t in ("current", "past", "multi"):
        sub = [q for q in qs if q["type"] == t]
        if not sub:
            continue
        print(f"{t:<10}{fmt(sum(q['top1'] for q in sub), len(sub)):>36}"
              f"{fmt(sum(q['top3'] for q in sub), len(sub)):>36}")
    multi = [q for q in qs if q["type"] == "multi"]
    if multi:
        print(f"multi: every value in top k+2  {fmt(sum(q['all_k2'] for q in multi), len(multi))}")
    answerable = [q for q in qs if q["type"] != "absent"]
    print(f"{'answerable':<10}{fmt(sum(q['top1'] for q in answerable), len(answerable)):>36}"
          f"{fmt(sum(q['top3'] for q in answerable), len(answerable)):>36}")
    cur = [q for q in qs if q["type"] == "current"]
    print(f"stale memory on top for a 'now' question  {fmt(sum(q['stale_top'] for q in cur), len(cur))}")
    absent = [q for q in qs if q["type"] == "absent"]
    if absent:
        print(f"absent: returned nothing (retrieval can rarely do this)  "
              f"{fmt(sum(q['empty'] for q in absent), len(absent))}")
    model_past = [q for q in qs if q["type"] == "past"]
    if any(q["model_as_of"] for q in qs):
        print(f"past: model supplied a date at all  {fmt(sum(bool(q['model_as_of']) for q in model_past), len(model_past))}")
        wrongly_dated = [q for q in qs if q["type"] == "current" and q["model_as_of"]]
        print(f"current: model added a date it shouldn't  {fmt(len(wrongly_dated), len(cur))}")
    mal = sum(q["malformed"] for q in qs)
    if mal:
        print(f"malformed model replies: {mal}")

    tot = {k: sum(r["sup"][k] for r in results) for k in ("true", "predicted", "correct", "false_retire")}
    print("\nsupersession (by old→successor pair)")
    print(f"  recall     {fmt(tot['correct'], tot['true'])}")
    print(f"  precision  {fmt(tot['correct'], tot['predicted'])}")
    print(f"  retired something never replaced: {tot['false_retire']} of {tot['predicted']} retirements")

    if show_misses:
        print("\nmisses (DEV ONLY)")
        for q in qs:
            if q["type"] != "absent" and not q["top1"]:
                print(f"  [{q['type']}] {q['text']}\n     query={q['query']!r} as_of={q['model_as_of'] or q['true_as_of']}"
                      f"\n     want={q['want']} got={q['got']}")
        for r in results:
            print(f"  {r['scenario']} supersession {r['sup']}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--split", choices=("dev", "test"), required=True)
    ap.add_argument("--data", default=str(DEFAULT_DATA))
    ap.add_argument("--load", choices=("chat", "import"), default="chat")
    ap.add_argument("--query", choices=("question", "oracle", "model"), default="oracle")
    ap.add_argument("--model", default="qwen2.5:7b-instruct")
    ap.add_argument("--misses", action="store_true")
    ap.add_argument("--json")
    args = ap.parse_args()
    if args.misses and args.split == "test":
        print("refused: --misses on the test split. Reading test misses spends the set.")
        return 2

    data = json.loads((Path(args.data) / f"{args.split}.json").read_text(encoding="utf-8"))
    t = time.perf_counter()
    results = [run_scenario(sc, args.load, args.query, args.model) for sc in data]
    print(f"split={args.split} load={args.load} query={args.query}"
          f"{' model=' + args.model if args.query == 'model' else ''}  ({time.perf_counter() - t:.1f}s)")
    report(results, args.misses)
    if args.json:
        slim = [{"scenario": r["scenario"], "sup": r["sup"],
                 "qs": [{k: q[k] for k in ("type", "top1", "top3", "all_k2", "empty", "stale_top")}
                        for q in r["qs"]]} for r in results]
        Path(args.json).write_text(json.dumps(slim, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
