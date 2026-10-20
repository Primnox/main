"""Change detection by the memory judge (memory/head.py, Gemma 4 through Ollama)
on a blind set, run exactly as Memory-system `system_one/blind_pairs.py` runs the
trained head, so the two can be compared pair for pair with `system_one/paired.py`.

Statements arrive in date order. Each new one is compared with up to --k most
similar LIVE facts (MiniLM, as there) plus live facts sharing a named person or
thing (names learned only from statements seen so far). Each pair goes through
the app's own judge: Gemma's first look, a second look with its reasoning on
where it is unsure, and no safety fact retired on the first look alone
(`head.decide`). A retired fact leaves the live set. The threshold is fixed in
advance, never tuned on the blind set.

Scored by (old, successor) pair; "mistaken" = a retired fact the labels never
replace. Only totals are printed and saved, with the retired (old, new) statement
ids per scenario for paired tests: no statement text, no per-pair outcome. The
resume file holds a hash of each question and Gemma's answer, never the text.

    PYTHONIOENCODING=utf-8 <primnox>/backend/venv/Scripts/python scripts/bench_memory_judge_pairs.py \\
        --system-one C:/project/.worktrees/memory-system/system_one --tag gemma4 --out results.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "scripts/blind_memory/v2/test.json"))
    ap.add_argument("--system-one", required=True, help="Memory-system's system_one folder (the harness helpers)")
    ap.add_argument("--k", type=int, default=15)
    ap.add_argument("--max-linked", type=int, default=12)
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--scenarios", type=int, help="only the first N scenarios (runner checks on dev)")
    ap.add_argument("--resume", help="JSONL of answers already given (question hash -> answer)")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    sys.path.insert(0, str(Path(args.system_one).resolve()))
    sys.path.insert(0, str(ROOT / "backend"))
    from build_train import embed, entities, names_in   # the harness's own helpers
    from screen import state_text

    os.environ["PRIMNOX2_MEMORY_HEAD"] = "1"
    os.environ["PRIMNOX2_MEMORY_HEAD_THRESHOLD"] = str(args.threshold)
    from primnox2.storage import db
    db.configure(Path(tempfile.mkdtemp(prefix="judge-pairs-")) / "primnox.db")   # second looks are recorded here
    db.init()
    from primnox2.memory import head
    if not head.prepare():
        raise SystemExit(f"{head.model_name()} could not be reached in Ollama")

    # Resuming after a crash re-uses answers already given to the same question,
    # keyed by a hash: the same deterministic judge, not a second scoring.
    done: dict[str, dict] = {}
    resume = Path(args.resume) if args.resume else None
    if resume and resume.exists():
        for line in resume.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            done[row["k"]] = row
    log = resume.open("a", encoding="utf-8") if resume else None

    def key(kind: str, asked: str) -> str:
        return hashlib.sha256(f"{head.model_name()}\0{kind}\0{asked}".encode("utf-8")).hexdigest()

    first_ms: list[int] = []
    review_ms: list[int] = []
    first_look, review = head._first_look, head.review

    def cached_first(asked: str):
        k = key("first", asked)
        if k in done:
            return done[k]["p"]
        began = time.perf_counter()
        p = first_look(asked)
        first_ms.append(int((time.perf_counter() - began) * 1000))
        if log:
            log.write(json.dumps({"k": k, "p": p}) + "\n")
            log.flush()
        return p

    def cached_review(asked: str):
        k = key("review", asked)
        if k in done:
            v = done[k]
            return None if v["relation"] is None else head.verifier.Verdict(v["relation"], v["confidence"], v["ms"])
        verdict = review(asked)
        if verdict is not None:
            review_ms.append(verdict.ms)
        if log:
            log.write(json.dumps({"k": k, "relation": verdict and verdict.relation,
                                  "confidence": verdict and verdict.confidence, "ms": verdict and verdict.ms}) + "\n")
            log.flush()
        return verdict

    head.review = cached_review

    scenarios = json.loads(Path(args.data).read_text(encoding="utf-8"))
    if args.scenarios:
        scenarios = scenarios[:args.scenarios]
    vec = embed(sorted({s["text"] for sc in scenarios for s in sc["statements"]}))

    tot = {"true": 0, "predicted": 0, "correct": 0, "false_retire": 0, "candidates_scored": 0,
           "true_reachable": 0, "unanswered": 0, "escalated": 0}
    per = {}
    t0 = time.perf_counter()
    for sc in scenarios:
        sts = sorted(sc["statements"], key=lambda s: (s["date"], s["id"]))
        truth = {(o, s["id"]) for s in sts for o in s.get("replaces", [])}
        replaced_ever = {o for o, _ in truth}
        live, got, reachable = [], set(), 0
        before = dict(head.stats)
        for i, new in enumerate(sts):
            names = names_in(sts[:i + 1])
            ent_new = entities(new["text"], names)
            ranked = sorted(live, key=lambda o: -float(vec[o["text"]] @ vec[new["text"]]))
            cands = ranked[:args.k]
            cands += [o for o in ranked[args.k:] if entities(o["text"], names) & ent_new][:args.max_linked]
            reachable += sum(1 for o in cands if (o["id"], new["id"]) in truth)
            if cands:
                job = head.Job(new["id"], new["text"])
                retire = set()
                for o in cands:
                    asked = state_text({"old_text": o["text"], "new_text": new["text"],
                                        "old_date": o["date"], "new_date": new["date"]})
                    p = cached_first(asked)
                    if p is None:
                        tot["unanswered"] += 1
                        continue
                    if head.decide(job, {"id": o["id"], "text": o["text"]}, p, asked):
                        retire.add(o["id"])
                got |= {(o, new["id"]) for o in retire}
                live = [o for o in live if o["id"] not in retire]
                tot["candidates_scored"] += len(cands)
            live.append(new)
        tot["escalated"] += head.stats["escalated"] - before["escalated"]
        row = {"true": len(truth), "predicted": len(got), "correct": len(got & truth),
               "false_retire": sum(1 for o, _ in got if o not in replaced_ever), "true_reachable": reachable,
               "retired_pairs": sorted([o, n] for o, n in got)}
        per[sc["scenario"]] = row
        for k, v in row.items():
            if k in tot:
                tot[k] += v
        print(f"{len(per)}/{len(scenarios)} scenarios done ({time.perf_counter() - t0:.0f} s)", flush=True)

    secs = time.perf_counter() - t0

    def spread(ms: list[int]) -> dict | None:
        if not ms:
            return None
        ordered = sorted(ms)
        return {"n": len(ms), "mean": round(statistics.mean(ms)), "median": round(statistics.median(ms)),
                "p95": ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]}

    out = {"data": Path(args.data).name, "model": head.model_name(), "device": head.device(),
           "judge": "backend/primnox2/memory/head.py (first look, second look where unsure, safety rule)",
           "k": args.k, "max_linked": args.max_linked, "threshold": args.threshold, "seconds": round(secs),
           "ms_per_candidate": round(secs * 1000 / max(1, tot["candidates_scored"]), 1),
           "first_look_ms": spread(first_ms), "second_look_ms": spread(review_ms),
           "total": tot, "per_scenario": per}
    Path(args.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    p = tot["correct"] / tot["predicted"] if tot["predicted"] else 0.0
    print(f'\nchanges noticed {tot["correct"]}/{tot["true"]} ({tot["correct"] / max(1, tot["true"]):.0%}); '
          f'retired {tot["predicted"]}, mistaken {tot["false_retire"]}; pair precision {p:.0%}; '
          f'reachable from candidates {tot["true_reachable"]}/{tot["true"]}; '
          f'{tot["escalated"]} second looks, {tot["unanswered"]} unanswered; '
          f'{out["ms_per_candidate"]} ms per candidate; first look {out["first_look_ms"]}')


if __name__ == "__main__":
    main()
