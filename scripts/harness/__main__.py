"""Run the memory and computer-use harness against a running Primnox.

    python -m scripts.harness                    # both suites, installed app on :4109
    python -m scripts.harness --suite memory
    python -m scripts.harness --suite cua --only play
    python -m scripts.harness --base http://127.0.0.1:4119 --out report.json

It uses whatever model the app is set to, so it grades the route you actually
chat through — the point, since the failures it exists for (a route dropping
history, a scrubber eating app names) only exist end to end. Conversations it
creates are archived, not deleted; memories it plants are forgotten.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from .client import Backend
from .scenarios import SUITES


def is_web_route(model: str) -> bool:
    """A web bridge: an OmniRoute provider that drives a chat website instead of
    an API (deepseek-web, ds-web, copilot-web, gemini-web, gweb, qwen-web,
    zai-web …). These are the routes that drop history — deepseek-web forwarded
    only the last message — so they are what this harness is for."""
    model = model or ""
    return "/" in model and "web" in model.split("/", 1)[0].lower()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.harness")
    ap.add_argument("--base", default="http://127.0.0.1:4109")
    ap.add_argument("--suite", choices=[*SUITES, "all"], default="all")
    ap.add_argument("--only", default="", help="run scenarios whose function name contains this")
    ap.add_argument("--out", default="", help="write a JSON report here")
    ap.add_argument("--model", default="", help="web model to run against, e.g. deepseek-web/deepseek-v4-flash "
                    "(the app's model is switched for the run and restored after)")
    args = ap.parse_args(argv)

    backend = Backend(args.base)
    if not backend.alive():
        print(f"No Primnox backend answering at {args.base}. Start the app first.")
        return 2

    listing = backend.call("GET", "/models")
    profile = listing.get("active")
    original = next((p.get("model") for p in listing.get("profiles", []) if p.get("name") == profile), "")
    target = args.model or original
    if not is_web_route(target):
        print(f"'{target}' is not a web route. This harness runs against web-bridge models only — an "
              "OmniRoute provider with 'web' in its name, e.g. deepseek-web/deepseek-v4-flash. "
              "Pass one with --model.")
        return 2
    if target != original:
        backend.call("POST", f"/models/{profile}/model", {"model": target})
    try:
        return _run(backend, args)
    finally:
        if target != original and original:
            backend.call("POST", f"/models/{profile}/model", {"model": original})
            print(f"model restored to {original}")


def _run(backend: Backend, args) -> int:
    health = backend.call("GET", "/health")
    model = health.get("model") or {}
    print(f"Primnox at {args.base} · {model.get('provider')} / {model.get('model')}\n")

    suites = SUITES if args.suite == "all" else {args.suite: SUITES[args.suite]}
    results = []
    for suite, scenarios in suites.items():
        for scenario in scenarios:
            if args.only and args.only not in scenario.__name__:
                continue
            started = time.time()
            try:
                result = scenario(backend)
            except Exception as exc:                                  # noqa: BLE001
                from .scenarios import Result
                result = Result(scenario.__name__, suite)
                result.check("scenario ran", False, f"{type(exc).__name__}: {exc}")
                result.finish()
            results.append(result)
            mark = "PASS" if result.passed else "FAIL"
            print(f"[{mark}] {suite:6} {result.name}  ({time.time() - started:.0f}s)")
            for label, ok, detail in result.checks:
                if not ok:
                    print(f"         ✗ {label}" + (f" — {detail}" if detail else ""))

    passed = sum(r.passed for r in results)
    print(f"\n{passed}/{len(results)} scenarios passed")
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump({
                "base": args.base, "model": model, "at": time.time(),
                "passed": passed, "total": len(results),
                "results": [{
                    "name": r.name, "suite": r.suite, "passed": r.passed,
                    "checks": [{"label": l, "ok": ok, "detail": d} for l, ok, d in r.checks],
                    "turns": [{"text": t.text, "status": t.status, "reply": t.reply, "seconds": t.seconds,
                               "tools": [c.get("name") for c in t.tool_calls],
                               "scrubbed": [m.get("original") for m in t.scrubbed]} for t in r.turns],
                } for r in results],
            }, fh, indent=1)
        print(f"report: {args.out}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
