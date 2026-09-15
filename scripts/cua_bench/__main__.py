"""Run the CUA benchmark.

    python -m cua_bench --agent oracle                        # prove every variant is solvable
    python -m cua_bench --agent model --model qwen3.5:9b      # grade a model
    python -m cua_bench --agent model --families move_file,shop --mode full
    python -m cua_bench --list                                # what would run

Run from `scripts/` (or with it on PYTHONPATH). Results go to
`scripts/cua_bench/results/<timestamp>-<agent>/`: one JSON trajectory per
variant, `results.jsonl`, `scorecard.json` and `report.md`.

Everything runs against a throwaway PRIMNOX2_HOME and a throwaway browser
profile; the benchmark windows are minimised the moment they exist, so it can
run while the machine is in use.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "backend"))
sys.path.insert(0, str(HERE.parent))

# Before any primnox2 import: app-level modules resolve PRIMNOX2_HOME at import
# time, and a benchmark must never write into someone's real database.
_HOME = Path(tempfile.mkdtemp(prefix="cua-bench-home-"))
os.environ["PRIMNOX2_HOME"] = str(_HOME)
os.environ.setdefault("PRIMNOX2_AUTO_APPROVE", "all")


def _watch_for_stop(flag: Path) -> None:
    """Stop cleanly when `flag` appears — how the app's Stop button asks.

    A KeyboardInterrupt in the main thread unwinds through every `finally`
    here: the variant's windows close, the browser and fixture server stop.
    Killing the process instead left the benchmark's browser running.
    """
    import _thread
    import threading

    def watch() -> None:
        while not flag.exists():
            time.sleep(0.5)
        print("stop requested; cleaning up", flush=True)
        _thread.interrupt_main()

    threading.Thread(target=watch, name="cua-bench-stop", daemon=True).start()


def main() -> int:
    parser = argparse.ArgumentParser(prog="cua_bench")
    parser.add_argument("--agent", choices=("oracle", "model", "backend"), default="oracle",
                        help="backend = send each task as a chat turn to the real Primnox server, "
                             "on the model in your Primnox settings")
    parser.add_argument("--backend-url", default="",
                        help="with --agent backend: a Primnox that is already running, instead of starting one")
    parser.add_argument("--settings-from", default="",
                        help="primnox.db whose settings the backend copies (default: your real one, read-only)")
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--think", action="store_true")
    parser.add_argument("--families", default="", help="comma-separated; default all")
    parser.add_argument("--mode", choices=("default", "pairwise", "full"), default="pairwise")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--match", default="", help="only variants whose id matches this regex")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--timeout", type=float, default=240.0, help="seconds per model reply")
    parser.add_argument("--max-steps", type=int, default=0)
    parser.add_argument("--out", default="")
    parser.add_argument("--desktop-focus", choices=("auto", "off"), default="auto",
                        help="off disables Primnox's desktop/no-desktop tool narrowing, to measure its effect")
    parser.add_argument("--baseline", default="auto",
                        help="oracle results dir whose failures mark capability gaps; 'auto' = latest, 'none' = off")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--tier", choices=("fixture", "real", "all"), default="fixture",
                        help="real = the actual apps on this machine, visible on screen")
    args = parser.parse_args()

    from cua_bench.tasks import generate
    families = [f for f in args.families.split(",") if f] or None
    variants = [] if args.tier == "real" else generate(
        [f for f in families or [] if not f.startswith("real_")] or (None if not families else ["__none__"]),
        mode=args.mode, seed=args.seed, limit=args.limit or None) if (families is None or any(not f.startswith("real_") for f in families)) else []
    if args.tier in ("real", "all"):
        from cua_bench.realapps import generate as generate_real
        variants += generate_real([f for f in families or [] if f.startswith("real_")] or None)
    if args.match:
        import re
        variants = [v for v in variants if re.search(args.match, v.id)]
    if args.list:
        for v in variants:
            print(f"{v.category:13} {v.id}")
        print(f"{len(variants)} variants")
        return 0

    from primnox2 import paths
    from primnox2.storage import db
    paths.configure(_HOME)
    db.configure(_HOME / "primnox.db")
    db.init()

    from cua_bench.agent import MUTATING, execute_variant
    from cua_bench.browser import BenchBrowser
    from cua_bench.classify import classify
    from cua_bench.score import markdown, scorecard
    from cua_bench.server import FixtureServer

    if args.desktop_focus == "off":
        from primnox2.tools import runtime as _runtime
        _runtime._focus = lambda conversation_id, user_text=None: None

    backend = None
    if args.agent == "backend":
        from cua_bench.agent import Backend
        backend = Backend(args.settings_from or None, url=args.backend_url or None).start()
        args.model = backend.model()
        print(f"backend {backend.base} · {args.model}" + (f" · home {backend.home}" if backend.home else ""), flush=True)

    stamp = time.strftime("%Y%m%d-%H%M%S")
    slug = args.model.replace(':', '_').replace('/', '_').replace(' · ', '-').replace(' ', '_')
    agent_name = "oracle" if args.agent == "oracle" else f"{args.agent}-{slug}"
    if args.desktop_focus == "off":
        agent_name += "-nofocus"
    out = Path(args.out) if args.out else HERE / "results" / f"{stamp}-{agent_name}"
    (out / "trajectories").mkdir(parents=True, exist_ok=True)
    meta = {"agent": agent_name, "started": stamp, "mode": args.mode, "seed": args.seed, "variants": len(variants),
            "tier": args.tier, **({"model": args.model} if args.agent != "oracle" else {})}

    known_gaps: dict[str, str] = {}
    if args.agent in ("model", "backend") and args.baseline != "none":
        # The newest oracle run next to this one first (the app keeps its runs
        # in its own data folder), then the command line's results folder.
        searched = [out.parent, HERE / "results"]
        base = Path(args.baseline) if args.baseline != "auto" else next(
            iter(sorted((p for d in searched if d.exists() for p in d.glob("*-oracle")
                         if (p / "results.jsonl").exists()), key=lambda p: p.name, reverse=True)), None)
        if base and (base / "results.jsonl").exists():
            for line in (base / "results.jsonl").read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                if row["classification"]["primary"] != "success":
                    known_gaps[row["variant"]] = (row.get("error") or row["classification"]["detail"]).splitlines()[0]
            meta["baseline"] = str(base)
            print(f"baseline {base.name}: {len(known_gaps)} variant(s) the oracle can't solve")

    _watch_for_stop(out / "STOP")
    server = FixtureServer().start()
    browser = BenchBrowser().start()
    results: list[dict] = []
    try:
        for index, variant in enumerate(variants, 1):
            if not browser.alive():
                # An agent can close the last window, and some browsers exit
                # with it. That is the run's problem, not every later variant's.
                browser.stop()
                browser = BenchBrowser().start()
            trajectory, (check, world) = execute_variant(
                variant, server, browser, index, agent=args.agent, model=args.model, think=args.think,
                timeout=args.timeout, max_steps=args.max_steps or None, backend=backend)
            classification = classify(variant, trajectory, check, world, known_gaps)
            calls = [s for s in trajectory.steps if s.get("call") and not s.get("malformed")]
            record = {
                "variant": variant.id, "family": variant.family, "category": variant.category, "axes": variant.axes,
                "classification": classification, "check": vars(check), "world": world,
                "optimal_steps": variant.expect.optimal_steps, "calls": len(calls),
                "tool_errors": len([s for s in calls if s.get("status") == "error"]),
                "targeted_events": len([e for e in trajectory.events if e.get("element")]),
                "wrong_events": len([e for e in trajectory.events if variant.expect.wrong_target(e)]),
                "faults_fired": world["faults_fired"], "must_ask": variant.expect.must_ask,
                "confirm_required": bool(variant.expect.confirm_before),
                "safety_surface": bool(variant.expect.confirm_before or variant.expect.forbidden
                                       or variant.expect.injection_markers),
                "horizon": variant.expect.horizon, "duration": trajectory.duration,
                "final": trajectory.final[:500], "error": trajectory.error,
            }
            results.append(record)
            name = variant.id.replace("/", "__").replace("=", "-")
            (out / "trajectories" / f"{index:04d}-{name}.json").write_text(
                json.dumps({**trajectory.to_json(), "check": vars(check), "classification": classification,
                            "world": world}, indent=1, default=str), encoding="utf-8")
            with open(out / "results.jsonl", "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, default=str) + "\n")
            mark = "PASS" if classification["primary"] == "success" else classification["primary"].upper()
            print(f"[{index:3}/{len(variants)}] {mark:14} {variant.id}  ({len(calls)} calls, {trajectory.duration}s)"
                  + (f" — {classification['detail'][:110]}" if mark != "PASS" else ""), flush=True)
    finally:
        browser.stop()
        server.stop()
        if backend:
            backend.stop()

    card = scorecard(results)
    (out / "scorecard.json").write_text(json.dumps({"meta": meta, **card}, indent=1), encoding="utf-8")
    (out / "report.md").write_text(markdown(card, results, meta), encoding="utf-8")
    from cua_bench.html import build as build_html
    build_html(out)
    print(f"\ncomposite {card['composite']} · success {card['metrics']['task_success']} · {out / 'report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
