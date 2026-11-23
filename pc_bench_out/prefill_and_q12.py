"""Fresh (uncached) long-prompt prefill timing, and GSM8K Q11 -> Q12 replayed in benchmark order with text kept.

  python prefill_and_q12.py <dir of pc_bench.py> <extra.json to update>
"""
import json
import sys
import time
import urllib.request

sys.path.insert(0, sys.argv[1])
import pc_bench  # noqa: E402

BASE, MODEL = "http://127.0.0.1:11434/v1", "gemma4:e2b"


def post(body):
    req = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t = time.time()
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.load(r)
    return round(time.time() - t, 2), d


X = json.load(open(sys.argv[2], encoding="utf-8"))
X["note"] = "warm_short and gsm8k_last above went via localhost (+~2.04 s each); everything else via 127.0.0.1"

X["fresh_prefill"] = []
for seed in (11, 13):
    filler = " ".join(f"Line {i}: the sensor in room {i % 41} reported {i * seed % 103} units." for i in range(260))
    s, d = post({"model": MODEL, "messages": [{"role": "user", "content": filler + "\nWhich room reported on line 150? Answer with the number."}],
                 "temperature": 0, "max_tokens": 16, "reasoning_effort": "none"})
    u = d.get("usage", {})
    X["fresh_prefill"].append({"seconds": s, "prompt_tokens": u.get("prompt_tokens"),
                               "cached_tokens": (u.get("prompt_tokens_details") or {}).get("cached_tokens"),
                               "answer": d["choices"][0]["message"].get("content"), "gold": str(150 % 41)})
    print("fresh prefill:", X["fresh_prefill"][-1], flush=True)

suffix = "\nSolve the problem step by step. End with a final line of the form 'Answer: <number>'."
for label, q in (("q11", pc_bench.GSM8K[-2][0]), ("q12", pc_bench.GSM8K[-1][0])):
    s, d = post({"model": MODEL, "messages": [{"role": "user", "content": q + suffix}], "temperature": 0, "max_tokens": 1024,
                 "stream": False, "reasoning_effort": "none"})
    text = d["choices"][0]["message"].get("content") or ""
    if label == "q12":
        X["gsm8k_q12_in_order"] = {"completion_tokens": d["usage"]["completion_tokens"], "finish": d["choices"][0]["finish_reason"],
                                   "loop_share": round(pc_bench.loops(text), 3), "text": text}
        print("q12 in order:", d["usage"]["completion_tokens"], d["choices"][0]["finish_reason"], "loop_share", X["gsm8k_q12_in_order"]["loop_share"])
        print("tail:", repr(text[-700:]))

json.dump(X, open(sys.argv[2], "w", encoding="utf-8"), indent=1)
