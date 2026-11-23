"""What Primnox sends, turn by turn, for the things people actually do.

    python -m scripts.relay.server --dir Q --port 4201 --auto --usage   # no brain needed
    python -m scripts.relay.tokens --base http://127.0.0.1:4121 --queue Q [--only giant]

Each scenario is a scripted conversation; the relay logs every request it is
sent (requests.jsonl), so the cost of each turn is measured from the prompt
Primnox actually built, not estimated from the outside. Sizes are reported in
characters and as tokens at 3.5 characters each: a rough guide only, low for
logs, data and non-English text. For real counts, run a tokenizer over the
relay's done_*.json files; Primnox's own budget estimate
(context.estimate_tokens) is checked against two in tests/test_token_estimate.py.

At the end, Primnox's own usage page (/usage) is compared with what the relay
reported for the same conversations, so the accounting is checked too.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import random
import sys
import time
from pathlib import Path

from scripts.harness.client import Backend, run_turn

CPT = 3.5


def _rows(queue: Path, since: int) -> list[dict]:
    path = queue / "requests.jsonl"
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(l) for l in lines[since:]]


def _count(queue: Path) -> int:
    path = queue / "requests.jsonl"
    return len(path.read_text(encoding="utf-8").splitlines()) if path.exists() else 0


class Run:
    def __init__(self, backend: Backend, queue: Path):
        self.backend, self.queue = backend, queue
        self.conversations: list[str] = []

    def chat(self, title: str, incognito: bool = False) -> str:
        body = {"title": title, **({"incognito": True} if incognito else {})}
        cid = self.backend.call("POST", "/conversations", body)["id"]
        self.conversations.append(cid)
        return cid

    def say(self, cid: str, text: str) -> dict:
        start = _count(self.queue)
        turn = run_turn(self.backend, cid, text, on_permission=lambda p: "allow_turn")
        rows = _rows(self.queue, start)
        return {"status": turn.status, "error": turn.error, "reply": turn.reply,
                "requests": len(rows),
                "chars": sum(r["total_chars"] for r in rows),
                "max_chars": max((r["total_chars"] for r in rows), default=0),
                "system_chars": max((r["system_chars"] for r in rows), default=0),
                "rows": rows, "tools": [c.get("name") for c in turn.tool_calls],
                "events": [e.get("kind") for e in turn.events]}


def tok(chars: int) -> int:
    return int(chars / CPT)


# ── what people paste ────────────────────────────────────────────────────────
def server_log(chars: int, errors_every: int = 97) -> tuple[str, int]:
    rng = random.Random(7)
    lines, n, errors = [], 0, 0
    while sum(map(len, lines)) < chars:
        n += 1
        if n % errors_every == 0:
            errors += 1
            lines.append(f"2026-11-19T10:{n % 60:02d}:{n % 59:02d}Z ERROR worker-{n % 8} job {40000 + n} "
                         f"failed: upstream timeout after {rng.randint(3000, 9000)}ms\n")
        else:
            lines.append(f"2026-11-19T10:{n % 60:02d}:{n % 59:02d}Z INFO worker-{n % 8} processed job "
                         f"{40000 + n} in {rng.randint(20, 400)}ms\n")
    return "".join(lines), errors


HINDI = "आज मौसम बहुत अच्छा है और मैं शाम को बाज़ार जाकर सब्ज़ियाँ खरीदूँगा। "
CHINESE = "今天天气很好，我下午去市场买菜，然后回家做饭。"
EMOJI = "😀🎉🚀🔥💯🙏✨😂 "


# ── scenarios ────────────────────────────────────────────────────────────────
def baseline(run: Run) -> dict:
    cid = run.chat("tokens: hi")
    r = run.say(cid, "hi")
    return {"turns": [r], "note": "one-word message: the fixed cost of every turn"}


def long_chat(run: Run, turns: int = 40) -> dict:
    cid = run.chat("tokens: long chat")
    out = [run.say(cid, f"ok next one, whats {n} times 7? also my code word for today is lark-{n}")
           for n in range(1, turns + 1)]
    return {"turns": out, "note": f"{turns} short turns; history is re-sent every turn"}


def repeat_question(run: Run, times: int = 6) -> dict:
    cid = run.chat("tokens: repeats")
    out = [run.say(cid, "wait what's the capital of australia again") for _ in range(times)]
    return {"turns": out, "note": "the same question again and again"}


def giant_paste(run: Run) -> dict:
    log, errors = server_log(350_000)
    cid = run.chat("tokens: giant paste")
    out = [run.say(cid, "here's our server log from last night, whats going wrong?\n\n" + log)]
    for text in ("ok thanks", "how many errors were there?", "cool", "lol ok", "bye"):
        out.append(run.say(cid, text))
    return {"turns": out, "note": f"a {len(log):,}-char log ({errors} errors), then five short follow-ups"}


def over_window(run: Run) -> dict:
    log, _ = server_log(800_000)
    cid = run.chat("tokens: over the window")
    tail_marker = "THE-LAST-LINE-SAYS-PINEAPPLE"
    r = run.say(cid, "summarize this whole thing pls\n\n" + log + "\n" + tail_marker)
    sent = max((row["last_user_chars"] for row in r["rows"]), default=0)
    return {"turns": [r], "note": f"an {len(log):,}-char paste, bigger than the window; "
                                  f"{sent:,} chars of it reached the model",
            "reply_mentions_cut": any(w in r["reply"].lower() for w in ("cut", "truncat", "too long", "part of"))}


def non_english(run: Run) -> dict:
    out = []
    for label, unit in (("hindi", HINDI), ("chinese", CHINESE), ("emoji", EMOJI)):
        cid = run.chat(f"tokens: {label}")
        text = (unit * (180_000 // len(unit) + 1))[:180_000]
        out.append(run.say(cid, f"translate the gist of this:\n\n{text}"))
    return {"turns": out, "note": "180,000 characters each of Hindi, Chinese and emoji"}


def blob(run: Run) -> dict:
    data = base64.b64encode(os.urandom(240_000)).decode()
    cid = run.chat("tokens: base64")
    return {"turns": [run.say(cid, f"what is this file? {data}")],
            "note": f"a {len(data):,}-char base64 blob pasted inline"}


def memory_flood(run: Run, n: int = 30) -> dict:
    cid = run.chat("tokens: memory flood")
    out = []
    for i in range(1, n + 1):
        fact = f"My fact number {i} is that I like the colour {random.Random(i).choice(['teal', 'amber', 'plum', 'olive'])}."
        out.append(run.say(cid, f"remember this for future chats: {fact}\nAUTO-REPLY:<tool name=\"remember\">"
                                f"{{\"text\": \"{fact}\", \"asked_by_user\": true}}</tool>"))
    probe = run.chat("tokens: after the flood")
    out.append(run.say(probe, "hi"))
    return {"turns": out, "note": f"{n} remembered facts, then 'hi' in a new chat (memory is injected)"}


def tool_flood(run: Run) -> dict:
    cid = run.chat("tokens: huge output")
    code = "for i in range(400000):\\n    print(f'row {i}: ' + 'x' * 20)"
    r = run.say(cid, "print a lot of rows for me\nAUTO-REPLY:<tool name=\"run_python\">\\n" + code + "\\n</tool>")
    return {"turns": [r], "note": "run_python printing ~11 MB; what goes back to the model"}


def essay(run: Run) -> dict:
    cid = run.chat("tokens: essay")
    long = " ".join(["The container changed shipping by standardising the box."] * 1200)
    return {"turns": [run.say(cid, "write me a 10,000 word essay on shipping containers\nAUTO-REPLY:" + long),
                      run.say(cid, "now make it longer"),
                      run.say(cid, "thanks")],
            "note": "a ~70k-char reply, then follow-ups that carry it"}


SCENARIOS = {"baseline": baseline, "long": long_chat, "repeat": repeat_question,
             "giant": giant_paste, "over": over_window, "nonenglish": non_english,
             "blob": blob, "memory": memory_flood, "tool": tool_flood, "essay": essay}


def _print(name: str, result: dict) -> None:
    turns = result["turns"]
    total = sum(t["chars"] for t in turns)
    print(f"\n## {name} — {result['note']}")
    print(f"   turns {len(turns)} · model calls {sum(t['requests'] for t in turns)} · "
          f"sent {total:,} chars ≈ {tok(total):,} tokens")
    for i, t in enumerate(turns, 1):
        if len(turns) > 12 and 4 < i < len(turns) - 3:
            if i == 5:
                print("   …")
            continue
        flag = "" if t["status"] == "completed" else f"  [{t['status']} {t['error'] or ''}]"
        print(f"   t{i:>2}: {t['requests']} call(s), biggest {t['max_chars']:>9,} chars ≈ {tok(t['max_chars']):>7,} tok"
              f" (system {tok(t['system_chars']):>6,} tok){' tools: ' + ','.join(t['tools']) if t['tools'] else ''}{flag}")
    for k, v in result.items():
        if k not in ("turns", "note"):
            print(f"   {k}: {v}")


def usage_check(run: Run) -> None:
    reported = {}
    path = run.queue / "usage.jsonl"
    if not path.exists():
        print("\n## usage — relay ran without --usage; skipped")
        return
    rows = [json.loads(l) for l in path.read_text().splitlines()]
    total_in = sum(r["prompt_tokens"] for r in rows)
    total_out = sum(r["completion_tokens"] for r in rows)
    s = run.backend.call("GET", "/usage?session=true")
    print(f"\n## usage — relay reported {total_in:,} in / {total_out:,} out over {len(rows)} calls")
    print("   primnox /usage (this session): " + json.dumps(
        {k: s.get("totals", {}).get(k) for k in ("input", "output", "replies", "model_calls", "tool_calls")}))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.relay.tokens")
    ap.add_argument("--base", default="http://127.0.0.1:4121")
    ap.add_argument("--queue", required=True)
    ap.add_argument("--only", default="", help="comma-separated scenario names")
    args = ap.parse_args(argv)
    run = Run(Backend(args.base, timeout=600), Path(args.queue))
    names = [n for n in SCENARIOS if not args.only or n in args.only.split(",")]
    for name in names:
        started = time.time()
        try:
            result = SCENARIOS[name](run)
        except Exception as exc:                              # noqa: BLE001
            print(f"\n## {name} — crashed: {type(exc).__name__}: {exc}")
            continue
        _print(name, result)
        print(f"   ({time.time() - started:.0f}s)")
    usage_check(run)
    for cid in run.conversations:
        run.backend.archive(cid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
