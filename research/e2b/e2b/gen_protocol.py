"""Generation-based benchmark protocol: prompts, answer parsing, families.

Shared by bench.py (the in-process JAX model) and h2h.py (any Ollama / OpenAI-compatible server),
so every model is asked the same questions in the same words and scored by the same parser.
No JAX import, so it runs anywhere.
"""
import re

NUM_RE = re.compile(r"-?\d[\d,]*\.?\d*")
FAMILIES = ("BBH", "TQA", "GSM8K", "MMLU", "ARC")
GEN_LETTER = "\nReason step by step, then end with a final line of the form 'Answer: <letter>'."
GEN_YESNO = "\nReason step by step, then end with a final line of the form 'Answer: Yes' or 'Answer: No'."
SUFFIXES = ("\nAnswer with only the option letter.", "\nAnswer with only Yes or No.", "\nAnswer with only the letter.")


def extract_answer(text):
    text = re.sub(r"[*$\\]|\\boxed|\{|\}", "", text)  # strip Markdown/LaTeX the model likes to emit
    m = re.findall(r"Answer:\s*(-?[\d,]*\.?\d+)", text)
    if m:
        return m[-1].replace(",", "").rstrip(".")
    nums = NUM_RE.findall(text)
    return nums[-1].replace(",", "").rstrip(".") if nums else None


def num_eq(a, b):
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return False


def family(suite):
    if suite.startswith("BBH_"):
        return "BBH"
    if "truthfulqa" in suite:
        return "TQA"
    if suite.startswith("MMLU"):
        return "MMLU"
    if suite.startswith("ARC"):
        return "ARC"
    return "GSM8K"


def gen_items(items_mc, items_gsm):
    out = []
    for it in items_mc:
        q = it["prompt"]
        for s_ in SUFFIXES:
            if q.endswith(s_):
                q = q[: -len(s_)]
        yesno = [o.strip() for o in it["options"]] == ["Yes", "No"]
        gold = it["options"][it["answer"]].strip()
        out.append({"id": it["id"], "suite": it["suite"], "prompt": q + (GEN_YESNO if yesno else GEN_LETTER),
                    "kind": "yesno" if yesno else "letter", "gold": gold,
                    "letters": [o.strip() for o in it["options"]]})
    for it in items_gsm:
        out.append({"id": it["id"], "suite": it["suite"], "prompt": it["prompt"], "kind": "number", "gold": it["answer"]})
    return out


def parse(it, text):
    t = re.sub(r"[*_`]", "", text)
    if it["kind"] == "number":
        p = extract_answer(text)
        return p, num_eq(p, it["gold"])
    if it["kind"] == "yesno":
        mm = re.findall(r"Answer:\s*(Yes|No)\b", t, re.I)
        p = mm[-1].capitalize() if mm else None
        return p, p == it["gold"]
    mm = re.findall(r"Answer:\s*\(?([A-P])\b", t)
    p = mm[-1] if mm else None
    return p, p == it["gold"]
