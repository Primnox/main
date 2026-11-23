"""A learner's side of Study: make a lesson, read it step by step, ask about it.

    python -m scripts.relay.study --base http://127.0.0.1:4121 new "how a hash table works"
    python -m scripts.relay.study --base … new "AVL rotations" --quick --style clean
    python -m scripts.relay.study --base … show <lesson_id> --png out/
    python -m scripts.relay.study --base … ask <lesson_id> "why did 20 move up?" --step 3 --select n20

`new` waits while the model writes the lesson (Study plans on a local model,
one call per step, so this can take minutes), then prints what a learner
gets: each step's caption, the drawing in words, and anything the drawing
harness finds unreadable. `--png` writes each step as an image to look at.
`ask` prints the tutor's answer and how its anti-drift checks came out.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from scripts.harness import drawing


def _call(base: str, method: str, path: str, body: dict | None = None, timeout: float = 600) -> dict:
    req = urllib.request.Request(base.rstrip("/") + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise SystemExit(f"{method} {path} -> HTTP {exc.code}: {detail}") from None


def _show(base: str, lesson_id: str, png: str) -> int:
    lesson = _call(base, "GET", f"/lessons/{lesson_id}")
    print(f"lesson {lesson_id} · status {lesson.get('status')}"
          + (f" · reason: {lesson['reason']}" if lesson.get("reason") else ""))
    print(drawing.report(lesson))
    if png:
        for path in drawing.write_pngs(lesson, Path(png)):
            print(f"  image: {path}")
    return 0 if lesson.get("status") == "ready" else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.relay.study")
    ap.add_argument("--base", default="http://127.0.0.1:4121")
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new")
    n.add_argument("topic")
    n.add_argument("--depth", default="beginner", choices=["beginner", "detailed"])
    n.add_argument("--style", default="clean", choices=["clean", "whiteboard"])
    n.add_argument("--quick", action="store_true", help="a built-in lesson, no model")
    n.add_argument("--wait", type=float, default=900)
    n.add_argument("--png", default="")
    s = sub.add_parser("show")
    s.add_argument("lesson_id")
    s.add_argument("--png", default="")
    a = sub.add_parser("ask")
    a.add_argument("lesson_id")
    a.add_argument("question")
    a.add_argument("--step", type=int, default=0)
    a.add_argument("--select", default="", help="comma-separated object ids from the drawing")
    args = ap.parse_args(argv)

    if args.cmd == "new":
        made = _call(args.base, "POST", "/lessons", {"topic": args.topic, "depth": args.depth,
                                                      "style": args.style, "quick": args.quick})
        lesson_id, started = made["id"], time.time()
        while time.time() - started < args.wait:
            status = _call(args.base, "GET", f"/lessons/{lesson_id}").get("status")
            if status != "generating":
                break
            time.sleep(3)
        print(f"(took {time.time() - started:.0f}s)")
        return _show(args.base, lesson_id, args.png)
    if args.cmd == "show":
        return _show(args.base, args.lesson_id, args.png)

    selected = [x for x in args.select.split(",") if x]
    out = _call(args.base, "POST", f"/lessons/{args.lesson_id}/ask",
                {"question": args.question, "selected": selected, "step": args.step})
    text = out.get("answer") or ""
    print(f"--- answer ({len(text.split())} words) ---")
    print(text or "(no answer)")
    print(f"on topic: {out.get('on_topic')} · passed the anti-drift checks: {out.get('checked')}"
          + (f" · about: {', '.join(out.get('refers_to') or [])}" if out.get("refers_to") else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
