"""Baselines for the anti-drift harness (plan task 0b).

The spec deferred one number: how much time the harness may add to a turn.
That target has to come from what Gemma actually costs on this machine, so this
measures the three calls the harness will make, against Ollama's native
/api/chat (the route Primnox uses), and prints a table plus JSON:

  judge     a short structured verdict (the answers / contradiction checks)
  extract   a structured fact list from one turn (state updates)
  chat      one ordinary turn with a realistic amount of context
  brief     how many tokens a typical "Keeping in mind" brief costs, counted by
            the model's own tokenizer (prompt_eval_count), not estimated

Run:  python scripts/drift_suite/baseline.py [--model gemma4:26b-a4b-it-q4_K_M]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.request

OLLAMA = "http://127.0.0.1:11434/api/chat"

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {"answers": {"type": "boolean"}, "reason": {"type": "string"}},
    "required": ["answers", "reason"],
}
EXTRACT_SCHEMA = {
    "type": "object",
    "properties": {
        "facts": {"type": "array", "items": {"type": "object", "properties": {
            "text": {"type": "string"}, "quote": {"type": "string"}},
            "required": ["text", "quote"]}},
        "constraints": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["facts", "constraints"],
}

QUESTION = "Wait, why is the balance factor of node 30 +2 and not -2?"
REPLY = (
    "Your textbook counts balance as left height minus right height. The left "
    "subtree of 30 is two levels tall and the right subtree is empty, so the "
    "balance is 2 - 0 = +2. Your lecture slides count it the other way round, "
    "so they would write -2 for the same tree."
)
TURN = (
    "User: I'm revising AVL trees for my midterm on the 31st. Use my textbook's "
    "convention, left height minus right height, and keep explanations short. "
    "I already understand BST insertion. Assistant: Got it. After inserting 30, "
    "20 and 10, node 30 has balance +2 because its left side is two levels taller. "
    "That is the left-left case, fixed by one right rotation at 30, which makes "
    "20 the new root with 10 and 30 as its children."
)
BRIEF = """Keeping in mind for this conversation:
Goal: Understand AVL rotations for the midterm on 31 Oct.
Now: Lesson 6.3, step 4 of 9. Selected: node 30.
Question Q7 (verbatim): "Wait, why +2 and not -2?"
Established:
  F1 Balance = left height minus right height (textbook p.309)
  F2 Node 30 has balance +2 after inserting 10 (AVL engine)
  F3 Left-left case is fixed by one right rotation (textbook p.312)
Conventions: balance sign follows the textbook (set by the user on import).
Level: beginner, visual first. Explain new terms.
About the learner: mixes up balancing and sorting (3 answers).
Out of bounds: concepts more than one step away on the course map unless asked."""


def _chat(model: str, messages: list[dict], *, schema: dict | None, num_predict: int,
          num_ctx: int) -> dict:
    body = {
        "model": model, "messages": messages, "stream": False, "think": False,
        "options": {"num_predict": num_predict, "num_ctx": num_ctx, "temperature": 0},
    }
    if schema is not None:
        body["format"] = schema
    req = urllib.request.Request(OLLAMA, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=900) as r:
        data = json.loads(r.read())
    data["_wall_s"] = time.perf_counter() - t0
    return data


def _summary(name: str, runs: list[dict]) -> dict:
    walls = sorted(r["_wall_s"] for r in runs)
    tok_s = [r["eval_count"] / (r["eval_duration"] / 1e9)
             for r in runs if r.get("eval_count") and r.get("eval_duration")]
    p95 = walls[min(len(walls) - 1, round(0.95 * (len(walls) - 1)))]
    return {
        "call": name, "runs": len(runs),
        "p50_s": round(statistics.median(walls), 2), "p95_s": round(p95, 2),
        "prompt_tokens": runs[-1].get("prompt_eval_count"),
        "output_tokens_median": statistics.median(r.get("eval_count", 0) for r in runs),
        "gen_tok_per_s": round(statistics.median(tok_s), 1) if tok_s else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="gemma4:26b-a4b-it-q4_K_M")
    ap.add_argument("--num-ctx", type=int, default=8192)
    ap.add_argument("--judge-runs", type=int, default=10)
    ap.add_argument("--extract-runs", type=int, default=5)
    ap.add_argument("--chat-runs", type=int, default=3)
    args = ap.parse_args()

    judge_msgs = [
        {"role": "system", "content": "You check whether a tutor's reply answers the learner's question. Reply with JSON only."},
        {"role": "user", "content": f"Question: {QUESTION}\nReply: {REPLY}\nDoes the reply answer the question?"},
    ]
    extract_msgs = [
        {"role": "system", "content": "List facts and constraints the user or assistant settled in this exchange. Each fact must quote the text it comes from. JSON only."},
        {"role": "user", "content": TURN},
    ]
    filler = (TURN + " ") * 24  # ~3k tokens of prior conversation
    chat_msgs = [
        {"role": "system", "content": "You are Primnox, a helpful local assistant.\n\n" + BRIEF},
        {"role": "user", "content": filler},
        {"role": "assistant", "content": REPLY},
        {"role": "user", "content": "Now explain the left-right case in two short paragraphs."},
    ]

    t0 = time.perf_counter()
    warm = _chat(args.model, judge_msgs, schema=JUDGE_SCHEMA, num_predict=64, num_ctx=args.num_ctx)
    load_s = round(time.perf_counter() - t0, 1)

    results = {"model": args.model, "num_ctx": args.num_ctx, "first_call_incl_load_s": load_s,
               "load_duration_s": round(warm.get("load_duration", 0) / 1e9, 1)}
    judge = [_chat(args.model, judge_msgs, schema=JUDGE_SCHEMA, num_predict=128, num_ctx=args.num_ctx)
             for _ in range(args.judge_runs)]
    extract = [_chat(args.model, extract_msgs, schema=EXTRACT_SCHEMA, num_predict=384, num_ctx=args.num_ctx)
               for _ in range(args.extract_runs)]
    chat = [_chat(args.model, chat_msgs, schema=None, num_predict=320, num_ctx=args.num_ctx)
            for _ in range(args.chat_runs)]
    brief = _chat(args.model, [{"role": "user", "content": BRIEF}], schema=None, num_predict=1,
                  num_ctx=args.num_ctx)

    results["calls"] = [_summary("judge", judge), _summary("extract", extract), _summary("chat", chat)]
    results["brief_prompt_tokens"] = brief.get("prompt_eval_count")
    try:
        results["judge_sample"] = json.loads(judge[-1]["message"]["content"])
    except (KeyError, ValueError):
        results["judge_sample"] = judge[-1].get("message", {}).get("content")

    print(f"model {args.model}  num_ctx {args.num_ctx}  first call incl. load {load_s}s")
    print(f"{'call':<8} {'runs':>4} {'p50 s':>7} {'p95 s':>7} {'prompt tok':>10} {'out tok':>8} {'gen tok/s':>9}")
    for c in results["calls"]:
        print(f"{c['call']:<8} {c['runs']:>4} {c['p50_s']:>7} {c['p95_s']:>7} "
              f"{str(c['prompt_tokens']):>10} {str(c['output_tokens_median']):>8} {str(c['gen_tok_per_s']):>9}")
    print(f"brief prompt tokens: {results['brief_prompt_tokens']}")
    print("JSON " + json.dumps(results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
