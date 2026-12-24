"""What the model can do already, so that it doesn't unlearn it while it learns something else.

  python replay.py --fetch questions.json                          everyday questions, picked and cleaned
  python replay.py --url http://127.0.0.1:8000 --model brain --questions questions.json --out replay.jsonl

A model that sees nothing but our lessons for hours forgets how to explain a water-cooled PC. So before it learns, it
answers some 1,800 everyday questions in many languages, asked the way Primnox asks, and its own answers become lessons
beside ours. The questions are the first messages of OpenAssistant Conversations 2 (Apache 2.0, OpenAssistant contributors),
without those marked there as spam, personal, hateful, sexual, violent or poor."""
from __future__ import annotations

import argparse
import gzip
import json
import random
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (str(HERE.parent),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

SOURCE = "https://huggingface.co/datasets/OpenAssistant/oasst2/resolve/179dd21fc55192153d94adb0e0ce8f69e222bf75/2023-11-05_oasst2_ready.messages.jsonl.gz"
BAD = ("spam", "not_appropriate", "pii", "hate_speech", "sexual_content", "toxicity", "violence")
HOW_MANY = {"en": 1000, "es": 250, "de": 150, "fr": 120, "ru": 100, "pt-BR": 60, "zh": 60, "it": 40, "uk-UA": 20}


def fetch(out: str) -> None:
    by: "dict[str, list[str]]" = {}
    with urllib.request.urlopen(SOURCE, timeout=300) as r, gzip.open(r, "rt", encoding="utf-8") as lines:
        for line in lines:
            d = json.loads(line)
            if d.get("parent_id") or d.get("role") != "prompter" or d.get("deleted"):
                continue
            marks = {k: v.get("value", 0) for k, v in (d.get("labels") or {}).items()}
            text = d["text"].strip()
            if max(marks.get(k, 0) for k in BAD) <= 0.15 and marks.get("quality", 0) >= 0.5 and 8 <= len(text) <= 400 and "assistant" not in text.lower():
                by.setdefault(d["lang"], []).append(text)
    r_ = random.Random(1)
    picked = [q for lang, n in HOW_MANY.items() for q in r_.sample(sorted(set(by.get(lang, []))), min(n, len(set(by.get(lang, [])))))]
    r_.shuffle(picked)
    Path(out).write_text(json.dumps(picked, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"{len(picked)} questions")


def answered(url: str, model: str, messages: "list[dict]") -> "str | None":
    body = {"model": model, "messages": messages, "stream": False, "temperature": 0.7, "top_p": 0.95, "max_tokens": 900, "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(f"{url.rstrip('/').removesuffix('/v1')}/v1/chat/completions", data=json.dumps(body).encode(), headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            choice = json.load(r)["choices"][0]
    except (OSError, ValueError, KeyError):
        return None
    # One that was cut off would teach it to stop in the middle.
    return (choice["message"].get("content") or "").strip() if choice.get("finish_reason") == "stop" else None


def worth_keeping(reply: "str | None") -> bool:
    """An answer. A call of a tool stays only in the form our instructions ask for: the others are what it is to unlearn."""
    import asking
    if not reply or len(reply) < 2:
        return False
    did, args = asking.first_move(reply)
    return did == "answer" and "<tool" not in reply or did != "answer" and "malformed" not in args and reply == asking.call_block(did, args)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--fetch", default="")
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--model", default="brain")
    ap.add_argument("--questions", default="questions.json")
    ap.add_argument("--out", default="replay.jsonl")
    ap.add_argument("--together", type=int, default=32)
    a = ap.parse_args()
    if a.fetch:
        return fetch(a.fetch)
    import asking
    asking.home()
    questions = json.loads(Path(a.questions).read_text(encoding="utf-8"))
    r = random.Random(2)
    asked = [asking.for_chat([], [q], asking.SMALL if r.random() < 0.7 else asking.FULL) for q in questions]
    with ThreadPoolExecutor(a.together) as pool:
        replies = list(pool.map(lambda m: answered(a.url, a.model, m), asked))
    kept = [{"job": "replay", "scene": "replay", "messages": [*m, {"role": "assistant", "content": t}]} for m, t in zip(asked, replies) if worth_keeping(t)]
    with open(a.out, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in kept)
    print(f"{len(kept)} of {len(questions)} questions answered and kept")


if __name__ == "__main__":
    main()
