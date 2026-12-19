"""Measure the PII model — base or base + adapter — through the Privacy Mirror.

Through mirror._detect_spans, not the raw pipeline: what reaches the cloud is
what the mirror redacts after its regex backstop, its per-label score gates,
its never-scrub list, its sentence-isolation pass and its repeat propagation.
A model change that looks good raw and is undone (or made worse) by those is
not an improvement, so the model is installed as mirror._pipeline and the
mirror is what gets scored.

Scored on data/pii_eval.jsonl (held out — see pii_adapter_data.py), plus
backend/bench_scrubber.py's three sections, unchanged.

  LEAK       a gold PII value not fully covered by any redaction span. Any
             label counts: the question is whether it reached the provider.
  FLAGGED    a negative row's target word (a greeting, a dual-use word) that
             was redacted.
  OVER       a negative row with any redaction at all.

Usage:
    python scripts/pii_adapter_eval.py --name base --out reports/base.json
    python scripts/pii_adapter_eval.py --adapter backend/models/pii-adapter \\
        --name adapter --out reports/adapter.json
    python scripts/pii_adapter_eval.py --compare reports/base.json reports/adapter.json
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import pathlib
import re
import sys
import time
from collections import defaultdict

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

NAME_LABELS = {"FIRSTNAME", "LASTNAME", "MIDDLENAME"}
GIVEN_NAME_LABELS = {"FIRSTNAME", "GIVENNAME", "LASTNAME", "SURNAME", "MIDDLENAME"}


def _covered(text: str, start: int, end: int, spans: list[dict]) -> bool:
    for i in range(start, end):
        if text[i].isspace():
            continue
        if not any(s["start"] <= i < s["end"] for s in spans):
            return False
    return True


def _occurrences(text: str, target: str) -> list[tuple[int, int]]:
    if not target:
        return []
    return [(m.start(), m.end()) for m in re.finditer(re.escape(target), text, re.IGNORECASE)]


def score_row(row: dict, spans: list[dict]) -> dict:
    text = row["text"]
    out: dict = {"n_spans": len(spans)}
    if row["spans"]:
        out["gold"] = [{"label": g["label"], "value": text[g["start"]:g["end"]],
                        "covered": _covered(text, g["start"], g["end"], spans)}
                       for g in row["spans"]]
    else:
        occ = _occurrences(text, row.get("target", ""))
        out["flagged"] = any(s["start"] < b and a < s["end"] for s in spans for a, b in occ)
        out["over"] = bool(spans)
        out["redacted"] = [(s["label"], text[s["start"]:s["end"]]) for s in spans]
    return out


def evaluate(adapter: str | None, eval_path: pathlib.Path) -> dict:
    from pii_model import load_pipeline
    from primnox2.privacy import mirror

    started = time.perf_counter()
    mirror._pipeline = load_pipeline(adapter)
    rows = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line]
    print(f"model loaded in {time.perf_counter() - started:.0f}s; scoring {len(rows)} rows…", flush=True)

    per_row = []
    started = time.perf_counter()
    for i, row in enumerate(rows):
        per_row.append(score_row(row, mirror._detect_spans(row["text"])))
        if (i + 1) % 250 == 0:
            print(f"  {i + 1}/{len(rows)}  ({time.perf_counter() - started:.0f}s)", flush=True)

    import bench_scrubber as bench
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        bench.bench_shapes()
        bench_leaks = bench.bench_v1_corpus()
        bench.bench_clean()
    return {"adapter": adapter, "eval": str(eval_path.relative_to(ROOT)), "rows": rows,
            "results": per_row, "bench_v1_leaks": bench_leaks, "bench_output": buf.getvalue()}


def summarise(report: dict) -> dict[str, dict]:
    """{"kind/group": {...counts}} plus a few roll-ups."""
    table: dict[str, dict] = defaultdict(lambda: defaultdict(int))

    def bump(key: str, **counts: int) -> None:
        for k, v in counts.items():
            table[key][k] += v

    for row, res in zip(report["rows"], report["results"]):
        key = f"{row['kind']}/{row.get('group', '')}"
        if "gold" in res:
            for g in res["gold"]:
                bump(key, values=1, leaked=int(not g["covered"]))
                if row["kind"] in ("translit_eval", "latin_gold") and g["label"] in GIVEN_NAME_LABELS:
                    bump(f"{row['kind']}/{row.get('group', '')} names", values=1,
                         leaked=int(not g["covered"]))
            bump(key, rows=1)
        else:
            bump(key, rows=1, flagged=int(res["flagged"]), over=int(res["over"]))
    return {k: dict(v) for k, v in sorted(table.items())}


def _rate(n: int, d: int) -> str:
    return f"{n}/{d} ({n / d:.1%})" if d else "-"


def print_summary(report: dict) -> None:
    for key, c in summarise(report).items():
        if "values" in c:
            print(f"  {key:<42} leaked {_rate(c['leaked'], c['values'])}")
        else:
            print(f"  {key:<42} flagged {_rate(c['flagged'], c['rows'])}   any redaction {_rate(c['over'], c['rows'])}")
    print(f"\n  bench V1 corpus leaks: {report['bench_v1_leaks']}")
    print(report["bench_output"])


def compare(base: dict, new: dict) -> int:
    assert [r["text"] for r in base["rows"]] == [r["text"] for r in new["rows"]], \
        "the two reports were scored on different eval sets"
    sb, sn = summarise(base), summarise(new)
    print(f"| slice | base | adapter |\n|---|---|---|")
    for key in sb:
        b, n = sb[key], sn[key]
        if "values" in b:
            print(f"| {key} — leaked | {_rate(b['leaked'], b['values'])} | {_rate(n['leaked'], n['values'])} |")
        else:
            print(f"| {key} — target redacted | {_rate(b['flagged'], b['rows'])} | {_rate(n['flagged'], n['rows'])} |")
            print(f"| {key} — any redaction | {_rate(b['over'], b['rows'])} | {_rate(n['over'], n['rows'])} |")

    # The paired view: what the adapter leaks that the base model caught. This
    # is the number that decides whether the adapter is safe to ship.
    new_leaks, fixed_leaks, new_flags, fixed_flags = [], [], [], []
    for row, rb, rn in zip(base["rows"], base["results"], new["results"]):
        if "gold" in rb:
            for gb, gn in zip(rb["gold"], rn["gold"]):
                if gb["covered"] and not gn["covered"]:
                    new_leaks.append((row["kind"], row.get("group"), gb["label"], gb["value"], row["text"]))
                elif gn["covered"] and not gb["covered"]:
                    fixed_leaks.append((row["kind"], gb["label"], gb["value"]))
        else:
            if rn["over"] and not rb["over"]:
                new_flags.append((row["kind"], row.get("group"), rn["redacted"], row["text"]))
            elif rb["over"] and not rn["over"]:
                fixed_flags.append(row["kind"])
    print(f"\nPAIRED: leaks fixed {len(fixed_leaks)}, NEW LEAKS {len(new_leaks)}; "
          f"over-redactions fixed {len(fixed_flags)}, new over-redactions {len(new_flags)}")
    for kind, group, label, value, text in new_leaks:
        print(f"  NEW LEAK  [{kind}/{group}] {label} {value!r}  in  {text[:120]!r}")
    for kind, group, redacted, text in new_flags[:40]:
        print(f"  NEW OVER  [{kind}/{group}] {redacted}  in  {text[:100]!r}")
    print(f"\nbench V1 leaks: base {base['bench_v1_leaks']}, adapter {new['bench_v1_leaks']}")
    print("\n--- bench, base ---\n" + base["bench_output"])
    print("--- bench, adapter ---\n" + new["bench_output"])
    return 1 if new["bench_v1_leaks"] > base["bench_v1_leaks"] else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--eval", default="data/pii_eval.jsonl")
    ap.add_argument("--name", default="model")
    ap.add_argument("--out", default=None)
    ap.add_argument("--compare", nargs=2, metavar=("BASE", "NEW"))
    args = ap.parse_args()

    if args.compare:
        base, new = (json.loads(pathlib.Path(p).read_text(encoding="utf-8")) for p in args.compare)
        return compare(base, new)

    report = evaluate(args.adapter, ROOT / args.eval)
    report["name"] = args.name
    print_summary(report)
    if args.out:
        out = pathlib.Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        print(f"report -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
