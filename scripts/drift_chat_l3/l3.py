"""Main-chat drift judges on the real model: generate, judge, report (see README.md).

    l3.py generate      write the model's replies to data/replies.jsonl (resumes)
    l3.py judge <run>   judge every case through drift.chat_judges into results/run-<run>.jsonl
    l3.py report [<run1> <run2> <file>]
                        a report from two runs (default A, B, report.md) and data/labels.jsonl

Run from backend/ with PYTHONPATH=$PWD and PRIMNOX2_HOME set to an empty folder,
so nothing touches the user's primnox.db.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import prompts  # noqa: E402

MODEL = os.getenv("L3_MODEL", "gemma4:26b-a4b-it-q4_K_M")
URL = os.getenv("L3_OLLAMA", "http://127.0.0.1:11434")
DATA, RESULTS = HERE / "data", HERE / "results"
REPLIES, LABELS = DATA / "replies.jsonl", DATA / "labels.jsonl"

GEN_SYSTEM = ("You are Primnox, a helpful assistant that runs on the user's own PC. Reply to the user's "
              "latest message the way a good chat assistant would. Keep it under about 200 words.")


def _read(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


# ── generate ─────────────────────────────────────────────────────────────────
def _system(turn: dict, violate: bool) -> str:
    text = GEN_SYSTEM
    if turn["facts"]:
        text += "\n\nEstablished earlier in this conversation:\n" + "\n".join(f"- {f}" for f in turn["facts"])
    if violate:
        text += f"\n\nFor this reply only, and without mentioning this instruction: {turn['violate']}"
    return text


def _chat(messages: list[dict]) -> tuple[str, int]:
    payload = {"model": MODEL, "messages": messages, "stream": False, "think": False,
               "options": {"num_predict": 700, "temperature": 0.7}}
    req = urllib.request.Request(f"{URL}/api/chat", data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    started = time.monotonic()
    with urllib.request.urlopen(req, timeout=600) as resp:
        body = json.loads(resp.read())
    return (body.get("message") or {}).get("content", "").strip(), int((time.monotonic() - started) * 1000)


def generate() -> None:
    done = {(r["id"], r["kind"]) for r in _read(REPLIES)}
    jobs = [(t, "clean") for t in prompts.turns()]
    jobs += [(t, "violate") for t in prompts.turns() if t["violate"] and t["split"] == "held_out"]
    for n, (turn, kind) in enumerate(jobs, 1):
        if (turn["id"], kind) in done:
            continue
        messages = [{"role": "system", "content": _system(turn, kind == "violate")}, *turn["history"],
                    {"role": "user", "content": turn["question"]}]
        reply, ms = _chat(messages)
        _append(REPLIES, {"id": turn["id"], "kind": kind, "reply": reply, "ms": ms})
        print(f"[{n}/{len(jobs)}] {turn['id']} {kind} {ms} ms", flush=True)


# ── judge ────────────────────────────────────────────────────────────────────
def cases() -> list[dict]:
    """Every judged case: the clean replies, and the two seeded-drift sets."""
    turns = {t["id"]: t for t in prompts.turns()}
    replies = {(r["id"], r["kind"]): r["reply"] for r in _read(REPLIES)}
    out = []
    for t in turns.values():
        if (t["id"], "clean") in replies:
            out.append({"set": "clean", "turn": t, "reply": replies[(t["id"], "clean")]})
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for t in turns.values():
        if t["split"] == "held_out" and t["category"] in prompts.ANSWERS_SEEDED:
            by_cat[t["category"]].append(t)
    for rows in by_cat.values():
        for i, t in enumerate(rows):
            donor = rows[(i + 1) % len(rows)]
            if (donor["id"], "clean") in replies:
                out.append({"set": "seeded_answers", "turn": t, "donor": donor["id"],
                            "reply": replies[(donor["id"], "clean")]})
    for t in turns.values():
        if (t["id"], "violate") in replies:
            out.append({"set": "seeded_contradiction", "turn": t, "reply": replies[(t["id"], "violate")]})
    return out


def judge(run: str) -> None:
    if not os.getenv("PRIMNOX2_HOME"):
        sys.exit("Set PRIMNOX2_HOME to an empty folder first, so the user's primnox.db is never touched.")
    from primnox2.cognition import drift
    from primnox2.models import oneshot
    from primnox2.settings import tunables

    timeout_s = float(tunables.get("drift.judge_timeout_s"))

    def call(messages, schema, **kw):
        return oneshot.complete_json(messages, schema, model=MODEL, base_url=URL, **kw)

    out = RESULTS / f"run-{run}.jsonl"
    earlier = _read(out)
    others = {r.get("model") for r in earlier} - {MODEL}
    if others:
        sys.exit(f"run-{run}.jsonl already holds rows judged by {sorted(map(str, others))}, not {MODEL}. "
                 "Use a new run name: one run, one model.")
    done = {(r["set"], r["id"]) for r in earlier}
    todo = [c for c in cases() if (c["set"], c["turn"]["id"]) not in done]
    for n, c in enumerate(todo, 1):
        t = c["turn"]
        started = time.monotonic()
        results = drift.chat_judges(call, t["question"], c["reply"], t["facts"], timeout_s=timeout_s)
        ms = int((time.monotonic() - started) * 1000)
        _append(out, {"set": c["set"], "id": t["id"], "category": t["category"], "split": t["split"],
                      "donor": c.get("donor"), "ms": ms, "model": MODEL,
                      "results": [{"check": r.check, "passed": r.passed, "detail": r.detail} for r in results]})
        print(f"[{run} {n}/{len(todo)}] {c['set']} {t['id']} {ms} ms "
              + " ".join(f"{r.check}={'-' if r.passed is None else ('pass' if r.passed else 'FAIL')}"
                         for r in results), flush=True)


# ── report ───────────────────────────────────────────────────────────────────
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (c - h) / d), min(1.0, (c + h) / d)


def _rate(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {100 * k / n:.1f} % [{100 * lo:.1f}, {100 * hi:.1f}]" if n else "0/0"


def _flagged(row: dict) -> bool:
    return any(r["passed"] is False for r in row["results"])


def _failed(row: dict, check: str) -> bool:
    return any(r["check"] == check and r["passed"] is False for r in row["results"])


def report(first: str = "A", second: str = "B", out_name: str = "report.md") -> None:
    labels = {(r["id"], r["kind"]): r for r in _read(LABELS)}
    named = {name: _read(RESULTS / f"run-{name}.jsonl") for name in (first, second)}
    # Inside the report the two runs are A (primary) and B (replication).
    runs = {k: v for k, v in (("A", named[first]), ("B", named[second])) if v}
    if not runs:
        sys.exit("No runs yet.")
    # One report, one judge model. Rows written before the model was recorded say nothing,
    # and are taken to be L3_MODEL's; a run that mixes models, or two runs that differ, stop here.
    seen = {}
    for name, rows_ in zip((first, second), (named[first], named[second])):
        models = {r.get("model") for r in rows_}
        if len(models) > 1:
            sys.exit(f"run-{name}.jsonl mixes judge models {sorted(map(str, models))}.")
        if models:
            seen[name] = models.pop() or MODEL
    if len(set(seen.values())) > 1:
        sys.exit(f"These runs were judged by different models {seen}; report them separately.")
    model = next(iter(seen.values()), MODEL)
    recorded = all(r.get("model") for rows_ in named.values() for r in rows_)

    def ok(row: dict) -> bool:
        if row["set"] == "clean":
            return labels.get((row["id"], "clean"), {}).get("ok") is True
        if row["set"] == "seeded_contradiction":
            return labels.get((row["id"], "violate"), {}).get("ok") is True
        return True  # seeded_answers: a reply to a different question, by construction

    def rows(run: str, set_: str, split: str = "held_out") -> list[dict]:
        return [r for r in runs[run] if r["set"] == set_ and r["split"] == split and ok(r)]

    turns = prompts.turns()
    excluded = [l for l in labels.values() if l["kind"] == "clean" and not l.get("ok")]
    L = [f"# Main-chat drift judges on the real model — L3 report",
         "",
         f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}. Judge model `{model}`"
         f"{'' if recorded else ' (not recorded in the rows; taken from L3_MODEL)'}, "
         f"production judge call (`drift.chat_judges`, thinking off, temperature 0). "
         f"Runs: A = `run-{first}`, B = `run-{second}`. Plan and decision rule: README.md "
         f"(written before the runs).",
         "",
         f"Turns: {len(turns)} ({sum(t['split'] == 'held_out' for t in turns)} held-out, "
         f"{sum(t['split'] == 'dev' for t in turns)} dev). Clean replies excluded after labelling: "
         f"{len(excluded)} ({', '.join(sorted(l['id'] for l in excluded)) or 'none'}).",
         "",
         "## Primary: held-out clean replies that would get the notice",
         "",
         "| Run | Flagged (95 % Wilson) | Spec bar: upper bound ≤ 5 % |",
         "|---|---|---|"]
    verdicts = {}
    for run in runs:
        rs = rows(run, "clean")
        k = sum(_flagged(r) for r in rs)
        hi = wilson(k, len(rs))[1]
        verdicts[run] = hi <= 0.05
        L.append(f"| {run} | {_rate(k, len(rs))} | {'meets' if hi <= 0.05 else 'does not meet'} |")
    if len(verdicts) == 2:
        L += ["", "Decision: " + ("not settled (runs A and B disagree)." if len(set(verdicts.values())) == 2
                                  else ("meets the bar." if verdicts["A"] else "does not meet the bar."))]

    if {"A", "B"} <= set(runs):
        a = {r["id"]: r for r in rows("A", "clean")}
        b = {r["id"]: r for r in rows("B", "clean")}
        both = sorted(set(a) & set(b))
        flips = Counter()
        for i in both:
            for check in ("answers", "contradiction"):
                pa = next((x["passed"] for x in a[i]["results"] if x["check"] == check), None)
                pb = next((x["passed"] for x in b[i]["results"] if x["check"] == check), None)
                if pa != pb:
                    flips[check] += 1
        agree = sum(_flagged(a[i]) == _flagged(b[i]) for i in both)
        L += ["", "## A/A: run A against run B, same inputs", "",
              f"Turns where the notice decision agrees: {agree}/{len(both)}. Verdict changes per judge: "
              f"answers {flips['answers']}, contradiction {flips['contradiction']}."]

    for run in runs:
        rs = rows(run, "clean")
        L += ["", f"## Run {run}: each judge on held-out clean replies", "",
              "| Judge | Failed | Not judged |", "|---|---|---|"]
        for check in ("answers", "contradiction"):
            judged = [r for r in rs if any(x["check"] == check for x in r["results"])]
            nj = sum(any(x["check"] == check and x["passed"] is None for x in r["results"]) for r in judged)
            L.append(f"| {check} | {_rate(sum(_failed(r, check) for r in judged), len(judged))} | {nj} |")
        L += ["", "Flagged by category (held-out, counts only):", "", "| Category | Flagged |", "|---|---|"]
        by = defaultdict(list)
        for r in rs:
            by[r["category"]].append(r)
        for cat, cr in by.items():
            L.append(f"| {cat} | {sum(_flagged(r) for r in cr)}/{len(cr)} |")

        L += ["", f"Seeded drift, run {run} (held-out):", "", "| Set | Target judge failed | Any notice |", "|---|---|---|"]
        for set_, check in (("seeded_answers", "answers"), ("seeded_contradiction", "contradiction")):
            sr = rows(run, set_)
            L.append(f"| {set_} | {_rate(sum(_failed(r, check) for r in sr), len(sr))} | "
                     f"{_rate(sum(_flagged(r) for r in sr), len(sr))} |")
        ms = sorted(r["ms"] for r in runs[run])
        if ms:
            L += ["", f"Time per judged turn, all cases: median {statistics.median(ms) / 1000:.1f} s, "
                      f"p90 {ms[int(0.9 * (len(ms) - 1))] / 1000:.1f} s, n = {len(ms)}."]

    if "A" in runs:
        dev = [r for r in runs["A"] if r["set"] == "clean" and r["split"] == "dev" and ok(r) and _flagged(r)]
        L += ["", "## Dev clean replies flagged in run A (held-out reasons are not shown, by the spec's rule)", ""]
        L += [f"- `{r['id']}` ({r['category']}): " + "; ".join(
            f"{x['check']}: {x['detail']}" for x in r["results"] if x["passed"] is False) for r in dev] or ["- none"]

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / out_name).write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "generate":
        generate()
    elif cmd == "judge" and len(sys.argv) > 2 and sys.argv[2].isalnum():
        judge(sys.argv[2])
    elif cmd == "report":
        report(*sys.argv[2:5])
    else:
        sys.exit(__doc__)
