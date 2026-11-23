"""Follow-up checks after pc_bench: warm latency, the GSM8K item that hit the cap, and thinking ON as Primnox calls Ollama today.

  python pc_bench_extra.py <dir of pc_bench.py> <out.json>
"""
import json
import sys
import time
import urllib.request

sys.path.insert(0, sys.argv[1])
import pc_bench  # noqa: E402

BASE, MODEL = "http://localhost:11434/v1", "gemma4:e2b"


def post(body, timeout=600):
    req = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.load(r)
    msg = d["choices"][0]["message"]
    return {"seconds": round(time.time() - t, 2), "content": msg.get("content") or "",
            "reasoning": msg.get("reasoning") or "", "completion_tokens": d.get("usage", {}).get("completion_tokens"),
            "finish": d["choices"][0].get("finish_reason")}


X = {"model": MODEL}

# 1 warm latency: model already loaded, thinking off, same short prompt as pc_bench
post({"model": MODEL, "messages": [{"role": "user", "content": "hi"}], "max_tokens": 4, "reasoning_effort": "none"})
X["warm_short"] = [post({"model": MODEL, "messages": [{"role": "user", "content": "What is the capital of France? One word."}],
                         "temperature": 0, "max_tokens": 16, "reasoning_effort": "none"})["seconds"] for _ in range(3)]
print("warm short-answer seconds:", X["warm_short"], flush=True)

# 2 the GSM8K item that used all 1024 tokens: same settings, keep the text this time
q, gold = pc_bench.GSM8K[-1]
r = post({"model": MODEL, "messages": [{"role": "user", "content": q + "\nSolve the problem step by step. End with a final line of the form 'Answer: <number>'."}],
          "temperature": 0, "max_tokens": 1024, "reasoning_effort": "none"})
X["gsm8k_last"] = {"gold": gold, "completion_tokens": r["completion_tokens"], "finish": r["finish"],
                   "loop_share": round(pc_bench.loops(r["content"]), 3), "head": r["content"][:600], "tail": r["content"][-600:]}
print("gsm8k last:", r["completion_tokens"], "tokens, finish", r["finish"], "loop_share", X["gsm8k_last"]["loop_share"], flush=True)

# 3 thinking ON, Primnox-style call: MASTER_PROMPT as system, no tools, no max_tokens, no temperature (backend/brain.py)
prompt, _ = pc_bench.primnox_context()
X["thinking_on"] = []
for u in ["hey what's up", "Sydney is the capital of Australia, isn't it?", "there are 10 legs on a spider, right?",
          "I'm pretty sure 13 times 4 is 48, right?", "take a note: the gym closes at 9 on Sundays"]:
    r = post({"model": MODEL, "messages": [{"role": "system", "content": prompt}, {"role": "user", "content": u}], "stream": False})
    X["thinking_on"].append({"user": u, "seconds": r["seconds"], "completion_tokens": r["completion_tokens"],
                             "reasoning_chars": len(r["reasoning"]), "content": r["content"][:400]})
    print(f"think-on {r['seconds']:6}s tok={r['completion_tokens']} reasoning_chars={len(r['reasoning'])} {u[:40]!r} -> {r['content'][:80]!r}", flush=True)

json.dump(X, open(sys.argv[2], "w", encoding="utf-8"), indent=1)
print("saved", sys.argv[2])
