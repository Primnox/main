"""Fill the cached templates into a labelled corpus.

    python scripts/pii_synth/build.py --rows 40000
    python scripts/pii_synth/build.py --sample 100      # print rows to read by eye

Writes data/pii_synth/train.jsonl and val.jsonl in the same row format as
data/pii_adapter.jsonl ({"text", "spans": [{"start", "end", "label"}], ...}).

What keeps the numbers honest:

- HELD OUT. Every value, safe word and public figure in the red team
  (pii_redteam.build()) and every span value and target word in
  data/pii_eval.jsonl is collected, and a row that contains one as a whole
  word is dropped. Short words (one or two letters) are left out of that
  check: `do`, `ek` and `Li` would otherwise drop half of Hinglish.
- SPLIT BY TEMPLATE. Train and val never share a template, so val measures
  sentences the model has not seen, not new values in a seen sentence.
- QUOTAS. No language above --max-lang of the rows; negatives (no PII) are
  --neg of the rows.
- NEAR-DUPLICATES. Templates are deduplicated by MinHash over character
  5-grams before filling, so one sentence the LLM wrote five times with a
  word changed does not count five times.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import random
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "backend"))

import fillers  # noqa: E402
import noise  # noqa: E402
import edge_cases  # noqa: E402
from templates import SLOTS, load as load_templates  # noqa: E402

OUT = ROOT / "data" / "pii_synth"
_SLOT_RE = re.compile(r"\{([A-Z0-9_]+)(?::([a-z_]+))?\}")


def held_out_terms() -> set[str]:
    terms: set[str] = set()
    import pii_redteam
    for case in pii_redteam.build():
        for m in case["marks"]:
            terms.add(m["value"])
    for line in (ROOT / "data" / "pii_eval.jsonl").read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        for s in row["spans"]:
            terms.add(row["text"][s["start"]:s["end"]])
        if row.get("target"):
            terms.add(row["target"])
    terms = {t.strip().lower() for t in terms if len(t.strip()) >= 3}
    # Everyday words the earlier corpus (data/pii_adapter.jsonl, trained on in
    # every adapter round) already holds many times over: `email`, `kya`,
    # `nahi`, `users`. Dropping every row with one of them protects nothing
    # the red team measures and leaves the model never having seen them.
    seen = collections.Counter()
    legacy = ROOT / "data" / "pii_adapter.jsonl"
    if legacy.exists():
        for line in legacy.read_text(encoding="utf-8").splitlines():
            for w in set(re.findall(r"\w+", json.loads(line)["text"].lower())):
                seen[w] += 1
    common = {t for t in terms if re.fullmatch(r"\w+", t) and seen[t] >= 5}
    print(f"held-out terms exempt as common words already trained on: {len(common)} "
          f"(e.g. {sorted(common)[:15]})")
    return terms - common


class HeldOut:
    """Whole-word, case-insensitive search for any held-out term."""

    def __init__(self, terms: set[str]):
        self.single = {t for t in terms if re.fullmatch(r"\w+", t)}
        self.multi = [t for t in terms if t not in self.single]

    def hit(self, text: str) -> str | None:
        low = text.lower()
        for word in re.findall(r"\w+", low):
            if word in self.single:
                return word
        for t in self.multi:
            if t in low:
                return t
        return None


def segments(template: str, rng: random.Random, lang: str,
             same_person: bool = False) -> list[tuple[str, str | None]]:
    """same_person: every name slot is the same person (the repetition family:
    "I met {FULLNAME} today. {FIRSTNAME} is great"), and a repeated slot
    repeats its value, so the model sees one person named three times."""
    segs: list[tuple[str, str | None]] = []
    last = 0
    person: dict[str, str] = {}
    seen: dict[str, list] = {}
    for m in _SLOT_RE.finditer(template):
        if m.start() > last:
            segs.append((template[last:m.start()], None))
        slot, mod = m.group(1), m.group(2)
        if same_person and slot in ("FULLNAME", "FIRSTNAME", "LASTNAME"):
            if not person:
                for t, l in fillers.fill("FULLNAME", rng, lang):
                    if l:
                        person.setdefault(l, t)
            parts = ([(person.get("FIRSTNAME", ""), "FIRSTNAME"), (" ", None), (person.get("LASTNAME", ""), "LASTNAME")]
                     if slot == "FULLNAME" else [(person.get(slot, ""), slot)])
            segs.extend((fillers.modify(t, mod, lang, rng) if (l and mod) else t, l) for t, l in parts)
        elif same_person and slot in seen:
            segs.extend((fillers.modify(t, mod, lang, rng) if (l and mod) else t, l) for t, l in seen[slot])
        else:
            pieces = fillers.fill_mod(slot, mod, rng, lang)
            seen.setdefault(slot, fillers.fill_mod(slot, None, rng, lang) if mod else pieces)
            segs.extend(pieces)
        last = m.end()
    if last < len(template):
        segs.append((template[last:], None))
    return segs


def join(segs) -> tuple[str, list[dict]]:
    text, spans, pos = [], [], 0
    for t, label in segs:
        if label and t:
            # A span never starts or ends on whitespace (the encoder's B- rule
            # reads the first run of letters, and the mirror trims anyway).
            lead = len(t) - len(t.lstrip())
            trail = len(t) - len(t.rstrip())
            if len(t.strip()):
                spans.append({"start": pos + lead, "end": pos + len(t) - trail, "label": label})
        text.append(t)
        pos += len(t)
    return "".join(text), spans


def _shingles(s: str, k: int = 5) -> set[str]:
    s = re.sub(r"\s+", " ", s.lower())
    return {s[i:i + k] for i in range(max(1, len(s) - k + 1))}


def dedupe(templates: list[dict], threshold: float = 0.8) -> list[dict]:
    from datasketch import MinHash, MinHashLSH
    lsh = MinHashLSH(threshold=threshold, num_perm=64)
    kept = []
    seen_exact = set()
    for i, row in enumerate(templates):
        key = re.sub(r"\s+", " ", row["template"].strip().lower())
        if key in seen_exact:
            continue
        seen_exact.add(key)
        mh = MinHash(num_perm=64)
        for sh in _shingles(row["template"]):
            mh.update(sh.encode("utf-8"))
        if lsh.query(mh):
            continue
        lsh.insert(str(i), mh)
        kept.append(row)
    return kept


def _bucket(template: str, val_frac: float) -> str:
    h = int(hashlib.sha256(template.encode("utf-8")).hexdigest()[:8], 16)
    return "val" if (h % 10000) / 10000 < val_frac else "train"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=40000)
    ap.add_argument("--neg", type=float, default=0.20)
    ap.add_argument("--edge", type=float, default=0.35,
                    help="share of rows from the hand-written edge cases (edge_cases.py)")
    ap.add_argument("--max-lang", type=float, default=0.25)
    ap.add_argument("--val", type=float, default=0.10)
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--sample", type=int, default=0, help="print N random rows and exit")
    args = ap.parse_args()
    rng = random.Random(args.seed)

    raw = load_templates()
    templates = dedupe(raw)
    print(f"templates: {len(raw)} cached, {len(templates)} after near-duplicate removal")
    edges = edge_cases.templates()
    for e in edges:
        e["key"] = "edge"
    print(f"edge-case templates: {len(edges)}")
    held = HeldOut(held_out_terms())
    print(f"held-out terms: {len(held.single) + len(held.multi)}")

    # Templates that themselves hold a held-out word go before filling.
    dropped_t = collections.Counter()
    clean, edge_clean = [], []
    for t in edges:
        hit = held.hit(_SLOT_RE.sub(" ", t["template"]))
        if hit:
            dropped_t[hit] += 1
        else:
            edge_clean.append(t)
    for t in templates:
        hit = held.hit(_SLOT_RE.sub(" ", t["template"]))
        if hit:
            dropped_t[hit] += 1
        else:
            clean.append(t)
    print(f"templates dropped for a held-out word: {sum(dropped_t.values())} "
          f"(top: {dropped_t.most_common(12)})")

    pos = [t for t in clean if not t["negative"]]
    neg = [t for t in clean if t["negative"]]
    n_edge = int(args.rows * args.edge)
    n_llm = args.rows - n_edge
    n_neg = int(n_llm * args.neg)
    n_pos = n_llm - n_neg
    edge_neg = [t for t in edge_clean if t["negative"]]
    edge_pos = [t for t in edge_clean if not t["negative"]]
    n_edge_neg = int(n_edge * args.neg)

    def plan(pool: list[dict], n: int, key: str = "lang") -> list[dict]:
        """n draws from pool, evenly across languages (or families), none above the cap."""
        by_lang = collections.defaultdict(list)
        for t in pool:
            by_lang[t.get(key) or t["lang"]].append(t)
        cap = int(n * args.max_lang)
        share = min(cap, -(-n // max(1, len(by_lang))))
        draws = []
        for lang, items in by_lang.items():
            draws += [rng.choice(items) for _ in range(share)]
        rng.shuffle(draws)
        return draws[:n]

    rows = {"train": [], "val": []}
    dropped_rows = 0
    seen_text = set()
    noise_counts = collections.Counter()
    draws = (plan(pos, n_pos) + plan(neg, n_neg)
             + plan(edge_pos, n_edge - n_edge_neg, "family") + plan(edge_neg, n_edge_neg, "family"))
    for t in draws:
        lang = t["lang"]
        if lang == "mixed":      # edge negatives written in several languages at once
            lang = "hi-Latn"
        if t["negative"]:
            segs = [(t["template"], None)]
        else:
            segs = segments(t["template"], rng, lang, same_person=t.get("family") in ("repetition", "long_context"))
        segs, applied = noise.apply(segs, lang, rng)
        noise_counts.update(applied)
        text, spans = join(segs)
        if text in seen_text:
            continue
        if held.hit(text):
            dropped_rows += 1
            continue
        seen_text.add(text)
        rows[_bucket(t["template"], args.val)].append({
            "text": text, "spans": spans, "kind": "synth_neg" if t["negative"] else "synth",
            "group": t["lang"], "register": t["register"], "noise": applied})
    print(f"rows dropped for a held-out value: {dropped_rows}")

    if args.sample:
        for r in rng.sample(rows["train"], min(args.sample, len(rows["train"]))):
            marked, last = [], 0
            for s in r["spans"]:
                marked.append(r["text"][last:s["start"]] + "⟦" + r["text"][s["start"]:s["end"]] + "|" + s["label"] + "⟧")
                last = s["end"]
            marked.append(r["text"][last:])
            print(f"[{r['group']}/{r['register']}] {''.join(marked)!r}")
        return 0

    OUT.mkdir(parents=True, exist_ok=True)
    for split, items in rows.items():
        with (OUT / f"{split}.jsonl").open("w", encoding="utf-8") as fh:
            for r in items:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    stats = {
        "train": len(rows["train"]), "val": len(rows["val"]),
        "languages": collections.Counter(r["group"] for r in rows["train"]).most_common(),
        "negatives": sum(r["kind"] == "synth_neg" for r in rows["train"]),
        "labels": collections.Counter(s["label"] for r in rows["train"] for s in r["spans"]).most_common(),
        "noise": noise_counts.most_common(),
    }
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"train {stats['train']} | val {stats['val']} | negatives {stats['negatives']}")
    top = stats["languages"][0]
    print(f"largest language: {top[0]} {top[1] / max(1, stats['train']):.1%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
