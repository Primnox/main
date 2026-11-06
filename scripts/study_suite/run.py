"""The drawing pipeline's topic suite: 20 CS topics through `build_plan`.

Reports, per topic and in total, whether the model's plan validated on its own
(ok), needed some beats to fall back to their computed captions (fallback), or
produced nothing (failed); how many repair rounds it took; whether every
citation quotes its page exactly; and how long the first beat took to arrive,
which is what a learner actually waits for.

The spec's bar is validity of at least 18 of 20 and citations 100%. The exit
code is 1 when a real run misses it, so the suite can gate a model change.

    python scripts/study_suite/run.py              # real Gemma, local Ollama
    python scripts/study_suite/run.py --dry-run    # scripted model, no Ollama
    python scripts/study_suite/run.py --only bfs,merge-sort
    python scripts/study_suite/run.py --topics maths_topics.json   # the maths engine's four

A real run loads the local model and takes a while (minutes per topic on a
partly offloaded 26B), so it is on demand, never part of the test suite. It
always writes to a scratch database, never the app's primnox.db.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))

from primnox2.models.oneshot import JsonResult  # noqa: E402
from primnox2.storage import db  # noqa: E402
from primnox2.study import generate, plan_schema, service, validate  # noqa: E402

VALIDITY_TARGET = 18
REPORTS = HERE / "reports"


def load_topics(path: Path = HERE / "topics.json", only: set[str] | None = None) -> list[dict]:
    topics = json.loads(path.read_text(encoding="utf-8"))["topics"]
    return [t for t in topics if not only or t["id"] in only]


# ── the scripted stand-in model ──────────────────────────────────────────────
_STEPS = re.compile(r"What the drawing shows in this beat \(computed\):\n((?:- .*\n?)+)")
_GOAL = re.compile(r"This beat teaches: (.+)")
_MAX_WORDS = re.compile(r"in at most (\d+) words")


def scripted_model(topic: dict):
    """A model that answers like a careful one would: the topic's own engine
    for the outline, the computed steps as the caption, and an exact quote
    when the topic has a page to cite. It proves the suite and the pipeline
    agree on shapes, not that any model is good."""
    dry = topic.get("dry_run") or {}
    cited = {"done": False}

    def call(messages, schema, *, max_tokens=None, model=None, base_url=None, **_):
        started = time.monotonic()
        if schema is plan_schema.OUTLINE_SCHEMA:
            data = {"title": topic["topic"][:80], "concepts": [], "engine": dry.get("engine"),
                    "beat_goals": dry.get("beat_goals") or []}
        else:
            system, user = messages[0]["content"], messages[1]["content"]
            limit = int(m.group(1)) if (m := _MAX_WORDS.search(system)) else 40
            if m := _STEPS.search(user):
                text = " ".join(line[2:].strip() for line in m.group(1).splitlines() if line.strip())
            elif m := _GOAL.search(user):
                text = m.group(1).strip()
            else:
                text = topic["topic"]
            say = " ".join(text.split()[:limit])
            # As the prompt asks: a technical term the caption uses goes in
            # 'defines', so a beginner lesson knows it was explained.
            terms = [t for t in validate.ADVANCED_TERMS
                     if re.search(rf"\b{re.escape(t)}\b", say.lower())]
            data = {"say": say, "draw": [], "connect": [], "highlight": [], "sources": [],
                    "defines": terms}
            if dry.get("cite") and topic.get("sources") and not cited["done"]:
                page = topic["sources"][0]
                data["sources"] = [{"asset_id": page["asset_id"], "page": page["page"],
                                    "quote": dry["cite"]}]
                cited["done"] = True
        return JsonResult(data=data, error=None, raw=json.dumps(data), attempts=1,
                          duration_ms=int((time.monotonic() - started) * 1000), model="scripted")

    return call


# ── one topic ────────────────────────────────────────────────────────────────
def run_topic(topic: dict, *, dry_run: bool, model: str | None = None,
              base_url: str | None = None) -> dict:
    events: list[tuple[float, str]] = []
    started = time.monotonic()

    def emit(kind: str, payload: dict) -> None:
        events.append((time.monotonic() - started, kind))

    sources = topic.get("sources")
    try:
        out = service.build_plan(topic["topic"], level=topic.get("level", "beginner"),
                                 sources=sources, emit=emit,
                                 call=scripted_model(topic) if dry_run else None,
                                 model=model, base_url=base_url)
    except Exception as exc:  # the suite reports a crash as a failed topic, then carries on
        out = {"outcome": "failed", "plan": None, "reason": f"crashed: {exc!r}", "repairs": 0,
               "fallback_beats": 0, "failures": [repr(exc)]}
    total_s = time.monotonic() - started
    first_beat = next((t for t, kind in events if kind == "lesson.beat"), None)

    plan = out.get("plan") or {}
    cited = sum(len(b.get("sources") or []) for b in plan.get("beats") or [])
    bad_citations = 0
    if plan:
        report = validate.validate(plan, page_text=generate._page_resolver(sources))
        bad_citations = sum(1 for f in report.findings if f.rule == "citation")
    return {
        "id": topic["id"], "topic": topic["topic"], "level": topic.get("level", "beginner"),
        "outcome": out["outcome"], "engine": (plan.get("engine") or {}).get("name"),
        "beats": len(plan.get("beats") or []), "repairs": out.get("repairs", 0),
        "fallback_beats": out.get("fallback_beats", 0),
        "citations": cited, "citations_verified": cited - bad_citations,
        "first_beat_s": round(first_beat, 2) if first_beat is not None else None,
        "total_s": round(total_s, 2), "reason": out.get("reason"),
        "failures": (out.get("failures") or [])[:5],
    }


# ── the report ───────────────────────────────────────────────────────────────
def summarise(rows: list[dict]) -> dict:
    firsts = sorted(r["first_beat_s"] for r in rows if r["first_beat_s"] is not None)
    cited = sum(r["citations"] for r in rows)
    verified = sum(r["citations_verified"] for r in rows)
    return {
        "topics": len(rows),
        "ok": sum(r["outcome"] == "ok" for r in rows),
        "fallback": sum(r["outcome"] == "fallback" for r in rows),
        "partial": sum(r["outcome"] == "partial" for r in rows),
        "failed": sum(r["outcome"] == "failed" for r in rows),
        "repairs": sum(r["repairs"] for r in rows),
        "fallback_beats": sum(r["fallback_beats"] for r in rows),
        "citations": cited, "citations_verified": verified,
        "first_beat_median_s": round(statistics.median(firsts), 2) if firsts else None,
        "first_beat_max_s": max(firsts) if firsts else None,
    }


def meets_bar(summary: dict) -> bool:
    # 18 of 20, scaled for an --only run: 9 of 10, 3 of 3.
    needed = math.ceil(summary["topics"] * VALIDITY_TARGET / 20)
    return summary["ok"] >= needed and summary["citations_verified"] == summary["citations"]


def to_markdown(rows: list[dict], summary: dict, *, mode: str, model: str | None,
                when: datetime) -> str:
    def cell(v):
        return "" if v is None else str(v).replace("|", "\\|").replace("\n", " ")

    citations = (f"{summary['citations_verified']}/{summary['citations']}"
                 if summary["citations"] else "none cited")
    verdict = "meets" if meets_bar(summary) else "misses"
    lines = [
        f"# Drawing pipeline topic suite, {when:%Y-%m-%d %H:%M} UTC",
        "",
        f"Mode: {mode}. Model: {model or 'the active local model'}.",
        "",
        f"**Valid (ok): {summary['ok']}/{summary['topics']}**, playable with fallback: "
        f"{summary['fallback']}, partial: {summary['partial']}, failed: {summary['failed']}. "
        f"Citations verified: {citations}. First beat: median "
        f"{cell(summary['first_beat_median_s'])} s, slowest {cell(summary['first_beat_max_s'])} s. "
        f"Repair rounds: {summary['repairs']}; beats that fell back: {summary['fallback_beats']}.",
        "",
        f"This run {verdict} the spec's bar (valid at least {VALIDITY_TARGET} of 20, citations 100%).",
        "",
        "| Topic | Level | Outcome | Engine | Beats | Repairs | Fallback beats | Citations | First beat (s) | Total (s) | Notes |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        notes = r["reason"] or (r["failures"][0] if r["failures"] else "")
        cites = f"{r['citations_verified']}/{r['citations']}" if r["citations"] else ""
        lines.append(
            f"| {cell(r['id'])} | {r['level']} | {r['outcome']} | {cell(r['engine'])} | {r['beats']} "
            f"| {r['repairs']} | {r['fallback_beats']} | {cites} | {cell(r['first_beat_s'])} "
            f"| {r['total_s']} | {cell(notes)[:160]} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="use the scripted model; no Ollama")
    ap.add_argument("--only", help="comma-separated topic ids")
    ap.add_argument("--topics", default="topics.json", help="topics file, beside this script")
    ap.add_argument("--model", help="Ollama model name (default: the active profile's)")
    ap.add_argument("--base-url", help="Ollama URL (default: the active profile's)")
    ap.add_argument("--out", help="report path (.md); a .json with the raw rows goes beside it")
    args = ap.parse_args(argv)

    topics = load_topics(HERE / args.topics, only=set(args.only.split(",")) if args.only else None)
    if not topics:
        print("No topics matched.", file=sys.stderr)
        return 2
    when = datetime.now(timezone.utc)
    mode = "dry run (scripted model)" if args.dry_run else "real model"
    out = Path(args.out) if args.out else REPORTS / f"{when:%Y%m%d-%H%M}{'-dry' if args.dry_run else ''}.md"

    # Windows keeps the SQLite file locked while a connection is cached, so the
    # scratch folder is left for the OS to clear if it can't be removed now.
    with tempfile.TemporaryDirectory(prefix="study-suite-", ignore_cleanup_errors=True) as scratch:
        db.configure(Path(scratch) / "suite.db")
        db.init()
        rows = []
        for n, topic in enumerate(topics, 1):
            row = run_topic(topic, dry_run=args.dry_run, model=args.model, base_url=args.base_url)
            rows.append(row)
            print(f"[{n}/{len(topics)}] {row['id']}: {row['outcome']} "
                  f"({row['total_s']} s, {row['repairs']} repairs)", flush=True)

    summary = summarise(rows)
    out.parent.mkdir(parents=True, exist_ok=True)
    label = "scripted" if args.dry_run else args.model
    out.write_text(to_markdown(rows, summary, mode=mode, model=label, when=when), encoding="utf-8")
    out.with_suffix(".json").write_text(
        json.dumps({"mode": mode, "model": label, "when": when.isoformat(),
                    "summary": summary, "rows": rows}, indent=2), encoding="utf-8")
    print(f"\nValid {summary['ok']}/{summary['topics']}; report: {out}")
    return 0 if args.dry_run or meets_bar(summary) else 1


if __name__ == "__main__":
    sys.exit(main())
