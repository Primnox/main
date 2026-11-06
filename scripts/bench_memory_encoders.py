"""Which sentence encoder finds the memory a question is about? DEV data only.

Search matches a question to memories by words and by meaning. When they share no
word ("what creative hobbies do I do" / "in the evenings I knit"), meaning is all
there is, and all-MiniLM-L6-v2 gave the right memory 0.14-0.28 on the dev misses,
under the 0.30 floor, so search came back empty.

For every dev question this ranks, by cosine alone, the memories that were live
at the question's moment (said by then and not yet replaced, from the labels), and
reports top-1 / top-3, plus how well a similarity floor separates real answers
from questions about things never said:
  keep@floor   share of answerable questions whose best answer clears the floor
  absent@floor share of never-said questions that something still clears

    python scripts/bench_memory_encoders.py               # every encoder below
    python scripts/bench_memory_encoders.py bge-small gte-small

Test splits are never read.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEV = [ROOT / "scripts/blind_memory/dev.json", ROOT / "scripts/blind_memory/change.json"]

# name: (Hugging Face id, pooling, query prefix, passage prefix), each as its model card says
ENCODERS = {
    "minilm": ("sentence-transformers/all-MiniLM-L6-v2", "mean", "", ""),
    "bge-small": ("BAAI/bge-small-en-v1.5", "cls", "Represent this sentence for searching relevant passages: ", ""),
    "gte-small": ("thenlper/gte-small", "mean", "", ""),
    "e5-small": ("intfloat/e5-small-v2", "mean", "query: ", "passage: "),
    "arctic-s": ("Snowflake/snowflake-arctic-embed-s", "cls",
                 "Represent this sentence for searching relevant passages: ", ""),
    "bge-base": ("BAAI/bge-base-en-v1.5", "cls", "Represent this sentence for searching relevant passages: ", ""),
    "mpnet": ("sentence-transformers/all-mpnet-base-v2", "mean", "", ""),
}
FLOORS = (0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85)


def encoder(name: str):
    import torch
    from transformers import AutoModel, AutoTokenizer
    hf, pooling, q_prefix, p_prefix = ENCODERS[name]
    tok, model = AutoTokenizer.from_pretrained(hf), AutoModel.from_pretrained(hf).eval()

    def embed(texts: list[str], query: bool):
        prefix = q_prefix if query else p_prefix
        out = []
        for i in range(0, len(texts), 64):
            batch = tok([prefix + t for t in texts[i:i + 64]], padding=True, truncation=True,
                        max_length=256, return_tensors="pt")
            with torch.no_grad():
                h = model(**batch).last_hidden_state
            if pooling == "cls":
                v = h[:, 0]
            else:
                m = batch["attention_mask"].unsqueeze(-1).float()
                v = (h * m).sum(1) / m.sum(1).clamp(min=1e-9)
            out.append(torch.nn.functional.normalize(v, dim=-1))
        return torch.cat(out)
    return embed


def cases() -> list[dict]:
    """(question, live memories at its moment, answer ids) from the dev sets, plus the
    embeddings bench's paraphrase questions over its fixed store."""
    out = []
    for f in DEV:
        for sc in json.loads(f.read_text(encoding="utf-8")):
            sts = sorted(sc["statements"], key=lambda s: (s["date"], s["id"]))
            for q in sc.get("questions") or []:
                moment = q.get("as_of") or sc["today"]
                said = [s for s in sts if s["date"] <= moment]
                gone = {r for s in said for r in s.get("replaces") or []}
                live = [s for s in said if s["id"] not in gone]
                out.append({"q": q["text"], "pool": {s["id"]: s["text"] for s in live},
                            "want": set(q.get("answer_ids") or []), "source": f.stem})
    sys.path.insert(0, str(ROOT / "scripts"))
    import bench_memory_embeddings as b
    for item in b.QUESTIONS:
        text, want = item[0], item[1]
        out.append({"q": text, "pool": dict(b.STORE), "want": set(want), "source": "paraphrase"})
    for item in b.ABSENT:
        text = item if isinstance(item, str) else item[0]
        out.append({"q": text, "pool": dict(b.STORE), "want": set(), "source": "paraphrase"})
    return out


def score(name: str, items: list[dict]) -> dict:
    embed = encoder(name)
    texts = sorted({t for c in items for t in c["pool"].values()})
    vec = dict(zip(texts, embed(texts, query=False)))
    qv = embed([c["q"] for c in items], query=True)
    top1 = top3 = answerable = 0
    best_answer, best_absent = [], []
    for c, v in zip(items, qv):
        ranked = sorted(((float(v @ vec[t]), sid) for sid, t in c["pool"].items()), reverse=True)
        if not c["want"]:
            best_absent.append(ranked[0][0] if ranked else 0.0)
            continue
        answerable += 1
        ids = [sid for _, sid in ranked]
        top1 += bool(ids) and ids[0] in c["want"]
        top3 += bool(set(ids[:3]) & c["want"])
        best_answer.append(max(s for s, sid in ranked if sid in c["want"]))
    floors = {f: (sum(s >= f for s in best_answer) / len(best_answer),
                  sum(s >= f for s in best_absent) / max(1, len(best_absent))) for f in FLOORS}
    return {"top1": top1, "top3": top3, "answerable": answerable, "absent": len(best_absent), "floors": floors}


def main() -> None:
    names = sys.argv[1:] or list(ENCODERS)
    items = cases()
    print(f"{len(items)} dev questions ({sum(1 for c in items if not c['want'])} about things never said)")
    for name in names:
        r = score(name, items)
        n = r["answerable"]
        good = [f"{f}: keep {k:.0%} absent {a:.0%}" for f, (k, a) in r["floors"].items() if k >= 0.9]
        print(f"{name:10s} top-1 {r['top1']}/{n} = {r['top1'] / n:.1%}   top-3 {r['top3'] / n:.1%}   "
              f"floors keeping >=90% of answers: {'; '.join(good[-3:]) or 'none'}")


if __name__ == "__main__":
    main()
