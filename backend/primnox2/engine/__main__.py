"""Talk to Primnox Core in a terminal, or benchmark it.

    python -m primnox2.engine                 chat (memory in ~/.primnox_core/memory.json)
    python -m primnox2.engine --memory x.json chat with a specific memory file
    python -m primnox2.engine --fresh         chat with memory that is not saved
    python -m primnox2.engine --bench         measure latency over a scripted workload
    python -m primnox2.engine --eval          rules vs the weight-space network, measured

In chat: /memory shows what it knows, /trace toggles its reasoning, /quit leaves.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from .engine import PrimnoxCore
from .memory import MemoryStore

BENCH_SCRIPT = [
    "hey", "Aniketh", "I love chess and coding", "I'm working on Primnox, an AI OS",
    "I finished the memory layer", "the dynamic island toggle", "I'm bored.", "another one",
    "What do you think?", "add a task to fix smart paste, urgent", "remind me to call mom in 20 minutes",
    "Help me organise the day", "Continue where we left off.", "should I learn rust or go?",
    "I'm thinking of quitting my job", "what's 15% of 240", "what do you know about me",
    "I'm so stressed and overwhelmed", "what time is it", "tell me a joke", "write a haiku about rain",
    "I want to learn japanese", "yes", "what are my tasks", "I don't like chess anymore", "bye",
]


def bench(rounds: int = 40) -> dict:
    timings: list[float] = []
    start_clock = datetime(2026, 11, 5, 9, 0)
    for r in range(rounds):
        clock = {"now": start_clock}
        core = PrimnoxCore(MemoryStore(), clock=lambda: clock["now"])
        history: list[tuple[str, str]] = []
        for msg in BENCH_SCRIPT:
            clock["now"] += timedelta(minutes=2)
            t0 = time.perf_counter()
            reply = core.respond(msg, history)
            timings.append((time.perf_counter() - t0) * 1000)
            history += [("user", msg), ("assistant", reply.text)]
    timings.sort()
    return {"turns": len(timings), "mean_ms": round(statistics.mean(timings), 3),
            "p50_ms": round(timings[len(timings) // 2], 3), "p95_ms": round(timings[int(len(timings) * 0.95)], 3),
            "max_ms": round(timings[-1], 3), "turns_per_second": round(1000 / statistics.mean(timings))}


def chat(memory_path: Path | None) -> None:
    core = PrimnoxCore(MemoryStore(memory_path))
    history: list[tuple[str, str]] = []
    show_trace = False
    where = memory_path or "memory only (not saved)"
    print(f"Primnox Core — no model, no network. Memory: {where}\n/memory  /trace  /quit\n")
    while True:
        try:
            msg = input("you › ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not msg:
            continue
        if msg in ("/quit", "/exit"):
            break
        if msg == "/memory":
            print(json.dumps(core.memory.data, indent=1, ensure_ascii=False)[:4000])
            continue
        if msg == "/trace":
            show_trace = not show_trace
            print(f"(trace {'on' if show_trace else 'off'})")
            continue
        t0 = time.perf_counter()
        reply = core.respond(msg, history)
        ms = (time.perf_counter() - t0) * 1000
        if show_trace:
            print("\033[2m" + "\n".join(f"  · {line}" for line in reply.trace) + f"\n  · {ms:.2f} ms\033[0m")
        print(f"primnox › {reply.text}\n")
        history += [("user", msg), ("assistant", reply.text)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m primnox2.engine")
    ap.add_argument("--memory", type=Path, default=Path.home() / ".primnox_core" / "memory.json")
    ap.add_argument("--fresh", action="store_true", help="don't load or save memory")
    ap.add_argument("--bench", action="store_true", help="print latency over a scripted workload")
    ap.add_argument("--eval", action="store_true", help="score the rules against the weight-space network")
    args = ap.parse_args(argv)
    if args.eval:
        from .evaluate import render
        print(render())
        return 0
    if args.bench:
        print(json.dumps(bench(), indent=1))
        return 0
    chat(None if args.fresh else args.memory)
    return 0


if __name__ == "__main__":
    sys.exit(main())
