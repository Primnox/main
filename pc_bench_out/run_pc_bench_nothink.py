"""Run pc_bench.py unchanged, except every request carries reasoning_effort="none".

Ollama's gemma4:e2b thinks by default and puts the thinking in message.reasoning, which eats max_tokens
and leaves content empty. The full-precision baseline had thinking off, so this keeps the comparison clean.

  python run_pc_bench_nothink.py <dir of pc_bench.py> --model gemma4:e2b --quant Q4_K_M --out <file>
"""
import json
import sys
import time
import urllib.request

sys.path.insert(0, sys.argv.pop(1))
import pc_bench  # noqa: E402

EFFORT = "none"


def chat(base, model, messages, tools=None, max_tokens=512, timeout=600):
    body = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens, "stream": False,
            "reasoning_effort": EFFORT}
    if tools:
        body["tools"] = tools
    req = urllib.request.Request(base.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    dt = time.time() - t
    msg = d["choices"][0]["message"]
    usage = d.get("usage", {})
    return {"text": msg.get("content") or "", "tool_calls": msg.get("tool_calls") or [],
            "seconds": round(dt, 2), "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"), "finish": d["choices"][0].get("finish_reason"),
            "reasoning_chars": len(msg.get("reasoning") or "")}


pc_bench.chat = chat

if __name__ == "__main__":
    out = sys.argv[sys.argv.index("--out") + 1]
    pc_bench.main()
    R = json.load(open(out))
    R["harness"] = {"reasoning_effort": EFFORT, "wrapper": "run_pc_bench_nothink.py (pc_bench.py otherwise unchanged)"}
    json.dump(R, open(out, "w"), indent=1)
