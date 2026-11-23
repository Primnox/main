"""Build the privacy-mirror adapter corpus and its held-out evaluation set.

WHY THIS EXISTS. The shipped detector labels `namaste` FIRSTNAME at 0.999 —
and `shukriya`, `dhanyavaad`, `yaar`, `bhai`, `arigato` with it. It is an
English-first model, and an unfamiliar Latin-script token looks like a name to
it. None of the fixes that do not require training work:

  a word list      does not terminate — the set is every greeting, interjection
                   and loanword in every language a user might type
  a score gate     cannot separate them — the false positives score 0.99+, the
                   same place real names score
  a capital letter cannot either — "my name is aniketh" is lowercase and real

What is left is teaching the model, and the tokenizer already permits it:
measured, Devanagari, Japanese and Chinese all tokenize with ZERO [UNK]. The
vocabulary can represent these words; the weights just have no idea what they
are.

WHAT THE CORPUS IS MADE OF.

  translit       ai4privacy's Hindi and Telugu rows with the context romanised
                 and the PII left byte-for-byte (below)
  edge cases     scripts/pii_edge_cases.py — greetings in ~30 languages,
                 code-mixed chat, dual-use words, names after greetings and
                 honorifics, PII inside romanised sentences
  replay         English, French, German, Spanish, Italian and Dutch rows
                 labelled BY THE BASE MODEL ITSELF. Its job is to hold still
                 everything the model already does: an adapter trained only on
                 romanised text has nothing telling it not to move on English.
                 The base model's own output rather than ai4privacy's gold,
                 because this model was trained on a different ai4privacy
                 release whose span conventions differ — teaching the gold
                 would move English, which is the opposite of the point.

WHY TRANSLITERATION RATHER THAN A HAND-WRITTEN CORPUS. ai4privacy ships Hindi
and Telugu PII data, but in their own scripts — and the failures are
romanised text in LATIN script, which no public dataset declares (there is
`hi`, there is no `hi-Latn`). The rows are unusually well suited to closing
that gap: the PII values are ALREADY Latin ("Nerio Uluçesme", "PL@outlook.com")
while the surrounding sentence is not. So transliterating only the context,
and leaving the PII exactly as it is, produces precisely the shape the model
gets wrong: a real Latin-script name surrounded by romanised words that are
not one.

The spans survive because the substitution is done segment by segment and the
offsets are recomputed from the rebuilt string, never carried over.

THE EVALUATION SET is written to a separate file and shares nothing with the
corpus: different source rows, and edge cases built from held-out words,
names, languages and templates (see pii_edge_cases.py).

THE LABEL AUDIT. Every synthetic row is run through the base model before it
is written, and any entity the model finds in a part of the sentence the row
calls plain text is printed. A synthetic row that labels real PII as O would
teach the model to leak, so those are read, not trusted.

Usage:
    python scripts/pii_adapter_data.py
    python scripts/pii_adapter_data.py --no-model     # skip replay and audit
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random
import re
import sys
from collections import Counter

from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))

import pii_edge_cases  # noqa: E402

SCRIPTS = {
    # language -> (script run, sanscript scheme, drops the final schwa)
    "hi": (re.compile(r"[ऀ-ॿ]+"), sanscript.DEVANAGARI, True),
    "te": (re.compile(r"[ఀ-౿]+"), sanscript.TELUGU, False),
}
REPLAY_LANGUAGES = ("en", "fr", "de", "es", "it", "nl")

# ai4privacy's label names -> the shipped model's. Anything absent from this
# map is a label the model has no head for; a row containing one is DROPPED
# rather than relabelled O, because teaching "this is not PII" about real PII
# is the one mistake this corpus must not make. IDCARDNUM and TAXNUM used to
# be mapped to IDCARD and TAXNUM — neither exists in the model, so those rows
# were built here and then silently dropped by the trainer (796 of 8,260).
LABEL_MAP = {
    "GIVENNAME": "FIRSTNAME", "SURNAME": "LASTNAME", "MIDDLENAME": "MIDDLENAME",
    "TITLE": "PREFIX", "CITY": "CITY", "STREET": "STREET", "STATE": "STATE",
    "COUNTY": "COUNTY", "ZIPCODE": "ZIPCODE", "BUILDINGNUM": "BUILDINGNUMBER",
    "SECONDARYADDRESS": "SECONDARYADDRESS", "EMAIL": "EMAIL",
    "TELEPHONENUM": "PHONENUMBER", "USERNAME": "USERNAME", "PASSWORD": "PASSWORD",
    "DATE": "DATE", "TIME": "TIME", "DOB": "DOB", "AGE": "AGE", "GENDER": "GENDER",
    "SEX": "SEX", "SOCIALNUM": "SSN",
    "ACCOUNTNUM": "ACCOUNTNUMBER", "ACCOUNTNAME": "ACCOUNTNAME",
    "CREDITCARDNUMBER": "CREDITCARDNUMBER", "CREDITCARDCVV": "CREDITCARDCVV",
    "CREDITCARDISSUER": "CREDITCARDISSUER", "IP": "IP", "IPV4": "IPV4",
    "IPV6": "IPV6", "MAC": "MAC", "URL": "URL", "COMPANYNAME": "COMPANYNAME",
    "JOBTITLE": "JOBTITLE", "JOBAREA": "JOBAREA", "JOBTYPE": "JOBTYPE",
    "CURRENCY": "CURRENCY", "AMOUNT": "AMOUNT", "PIN": "PIN", "BIC": "BIC",
    "IBAN": "IBAN", "EYECOLOR": "EYECOLOR", "HEIGHT": "HEIGHT",
    "VEHICLEVIN": "VEHICLEVIN", "VEHICLEVRM": "VEHICLEVRM",
}

# ── romanisation ──────────────────────────────────────────────────────────────
# ITRANS marks long vowels with capitals ("yAra", "bhAI", "dhanyavAda"), which
# is a transliteration convention and not how anybody types. Two variants are
# emitted per sentence rather than one "correct" spelling, because the spread
# is the point: real users write both "yar" and "yaar", and an adapter trained
# on a single spelling learns that spelling instead of the language.
#
# One pass, longest token first. Applied as a chain of str.replace calls this
# table used to cascade — "S" became "sh" before "Sh" was looked at, so वर्ष
# came out "varshh".
_COMMON = {
    "RRi": "ri", "RRI": "ri", "R^i": "ri", "R^I": "ri", "~n": "n", "~N": "n",
    ".N": "n", ".n": "n", ".Dh": "dh", ".D": "d", ".h": "", ".a": "",
    "Sh": "sh", "S": "sh", "Th": "th", "T": "t", "Dh": "dh", "D": "d", "N": "n",
    "M": "n", "H": "h", "L": "l", "K": "kh", "GY": "gy", "G": "gh", "x": "ksh",
    "q": "k", "E": "e", "O": "o", "ò": "o", "è": "e", "||": ".", "|": ".",
}
_LONG = {"doubled": {"A": "aa", "I": "ee", "U": "oo"},
         "single": {"A": "a", "I": "i", "U": "u"}}
_TABLES = {}
for _style, _long in _LONG.items():
    _table = {**_COMMON, **_long}
    _TABLES[_style] = (re.compile("|".join(sorted(map(re.escape, _table), key=len,
                                                  reverse=True))), _table)

_ITRANS_VOWEL = re.compile(r"[aeiouAEIOUò]")
_CONSONANT_THEN_A = re.compile(r"(?<=[bcdfghjklmnpqrstvwxyzBCDFGHJKLNPQRSTVWXYZ])a$")


def _drop_final_schwa(word: str) -> str:
    """यार is "yAra" in ITRANS and nobody writes the trailing a — but न is
    "na", and a word with no other vowel keeps it. Done on the ITRANS, where a
    short a and a long A are still different letters: done after the long
    vowels had been flattened to "a", it turned मेरा into "mer" and का into "k"."""
    core = word.rstrip("|.")
    tail = word[len(core):]
    if _CONSONANT_THEN_A.search(core) and _ITRANS_VOWEL.search(core[:-1]):
        return core[:-1] + tail
    return word


# The vowels Hindi borrowed for English loanwords — ऑनलाइन "online", हॉटस्पॉट
# "hotspot". ITRANS has no letter for them and passes them through untouched,
# which left 854 Devanagari characters in the "romanised" corpus.
_CANDRA = str.maketrans({"ॉ": "ो", "ॅ": "े", "ऑ": "ओ", "ऍ": "ए"})


def _romanise_run(run: str, scheme, *, schwa: bool, doubled: bool) -> str:
    itrans = transliterate(run.translate(_CANDRA), scheme, sanscript.ITRANS)
    if schwa:
        itrans = " ".join(_drop_final_schwa(w) for w in itrans.split(" "))
    else:
        # Telugu: a word-final anusvara is typed "m" (వివాహం -> "vivaham").
        itrans = re.sub(r"M(?=[|.]*$)", "m", itrans)
    pattern, table = _TABLES["doubled" if doubled else "single"]
    text = pattern.sub(lambda m: table[m.group(0)], itrans).lower()
    return re.sub(r"([aeiou])\1{2,}", r"\1\1", text)          # no aaa


def romanise(text: str, *, doubled: bool) -> str:
    """Romanise only the Devanagari and Telugu runs. Latin words in the same
    stretch of text ("Faizabad Road", "API") are left exactly as written —
    run through the table they would lose their case and their M ("nicrosoft").
    Both scripts in every row: some Telugu rows carry stray Devanagari."""
    for run_re, scheme, schwa in SCRIPTS.values():
        text = run_re.sub(lambda m: _romanise_run(m.group(0), scheme, schwa=schwa,
                                                  doubled=doubled), text)
    return text.replace("।", ".").replace("॥", ".")


_ANY_INDIC = re.compile(r"[ऀ-ॿఀ-౿]")


def _mask_spans(record: dict, *, mapped: bool) -> list[dict] | None:
    mask = record.get("privacy_mask") or []
    if isinstance(mask, str):
        try:
            mask = json.loads(mask.replace("'", '"'))
        except Exception:
            return None
    spans = []
    for m in mask:
        label = str(m["label"]).upper()
        if mapped:
            label = LABEL_MAP.get(label)
            if label is None:
                return None  # unmappable label — see LABEL_MAP
        spans.append({"start": int(m["start"]), "end": int(m["end"]), "label": label})
    return sorted(spans, key=lambda s: s["start"])


# Name labels whose value may be lowercased in training. In these rows the
# romanised context is all lowercase and the names arrive capitalised, so with
# nothing else the model learns "capital letter = name" — the first adapter
# run did, and lowercase names leaked (bench_scrubber single_lower 1/30 ->
# 17/30). Lowercasing the names in half the rows takes that cue away.
_CASE_FREE_LABELS = {"FIRSTNAME", "LASTNAME", "MIDDLENAME"}


def transliterated_row(record: dict, lang: str, *, doubled: bool, mapped: bool = True,
                       lower_names: bool = False) -> dict | None:
    """Romanise the context, keep the PII values byte-for-byte (names
    lowercased when `lower_names`, which is the only change ever made to one)."""
    text = record.get("source_text") or ""
    spans = _mask_spans(record, mapped=mapped)
    if not text or not spans:
        return None

    out: list[str] = []
    new_spans: list[dict] = []
    cursor = 0
    for span in spans:
        if span["start"] < cursor:
            return None  # overlapping mask entries
        out.append(romanise(text[cursor:span["start"]], doubled=doubled))
        start = sum(len(p) for p in out)
        value = text[span["start"]:span["end"]]
        if lower_names and span["label"] in _CASE_FREE_LABELS and len(value.lower()) == len(value):
            value = value.lower()
        out.append(value)
        new_spans.append({"start": start, "end": start + len(value),
                          "label": span["label"], "value": value})
        cursor = span["end"]
    out.append(romanise(text[cursor:], doubled=doubled))

    rebuilt = "".join(out)
    # Whatever ITRANS could not map is still in its own script. A row like that
    # is not romanised text, so it is not the shape being taught.
    in_pii = set()
    for span in new_spans:
        in_pii.update(range(span["start"], span["end"]))
    if any(_ANY_INDIC.match(ch) for i, ch in enumerate(rebuilt) if i not in in_pii):
        return None
    # Every recomputed span must still cut out exactly the value it was built
    # from. A corpus whose offsets have slipped is worse than no corpus: it
    # trains the model to redact the character before a name and leave the
    # name, which is the failure this whole exercise is trying to remove.
    for span in new_spans:
        if rebuilt[span["start"]:span["end"]] != span["value"]:
            return None
        del span["value"]
    return {"text": rebuilt, "spans": new_spans, "kind": "translit",
            "group": lang, "uid": record.get("uid")}


def gold_row(record: dict) -> dict | None:
    spans = _mask_spans(record, mapped=False)
    if not record.get("source_text") or spans is None:
        return None
    return {"text": record["source_text"], "spans": spans, "kind": "latin_gold",
            "group": record["language"], "uid": record.get("uid")}


# ── model-backed steps ────────────────────────────────────────────────────────

def _predict(pipe, texts: list[str]) -> list[list[dict]]:
    out = []
    for i in range(0, len(texts), 32):
        for entities in pipe(texts[i:i + 32], batch_size=32):
            spans = []
            for e in entities:
                s, en = int(e["start"]), int(e["end"])
                while s < en and texts[len(out)][s].isspace():
                    s += 1
                while en > s and texts[len(out)][en - 1].isspace():
                    en -= 1
                if s < en:
                    spans.append({"start": s, "end": en,
                                  "label": e["entity_group"].upper(),
                                  "score": float(e["score"])})
            out.append(spans)
    return out


def replay_rows(pipe, texts: list[tuple[str, str]], n_lower: int) -> list[dict]:
    """The base model's own labels, plus case-invariance copies.

    A lowercase copy is labelled with what the base model said about the
    ORIGINAL, properly cased sentence — not with what it says about the
    lowercase one. So it teaches exactly one thing: a name typed in lowercase
    is still the name it was. Offsets carry over because only rows whose
    length lowercasing does not change are copied.
    """
    preds = _predict(pipe, [t for t, _ in texts])
    rows = []
    lowered = 0
    for (text, lang), spans in zip(texts, preds):
        clean = [{k: s[k] for k in ("start", "end", "label")} for s in spans]
        rows.append({"text": text, "spans": clean, "kind": "replay", "group": lang})
        if lang == "en" and lowered < n_lower and spans and len(text.lower()) == len(text):
            rows.append({"text": text.lower(), "spans": clean, "kind": "replay_lower",
                         "group": lang})
            lowered += 1
    return rows


def audit(pipe, rows: list[dict], title: str) -> None:
    """Print every base-model entity that lands where a row says plain text.

    The TARGET word of a negative row is expected to be flagged — that is the
    failure being trained away — so it is counted, not listed. Anything else is
    the base model disagreeing with a label this script made up, and gets read.
    """
    preds = _predict(pipe, [r["text"] for r in rows])
    context_hits: Counter = Counter()
    target_hits = Counter()
    target_total = Counter()
    for row, spans in zip(rows, preds):
        target = row.get("target") or ""
        # Every occurrence: "{G} {G}, finally it compiles" has two.
        occurrences = ([(m.start(), m.end()) for m in
                        re.finditer(re.escape(target), row["text"], re.IGNORECASE)]
                       if target and not row["spans"] else [])
        if occurrences:
            target_total[row["kind"]] += 1
            if any(s["start"] < b and a < s["end"] for s in spans for a, b in occurrences):
                target_hits[row["kind"]] += 1
        for s in spans:
            if any(s["start"] < g["end"] and g["start"] < s["end"] for g in row["spans"]):
                continue
            if any(s["start"] < b and a < s["end"] for a, b in occurrences):
                continue
            context_hits[(row["kind"], s["label"], row["text"][s["start"]:s["end"]])] += 1
    print(f"\nLABEL AUDIT — {title}: {len(rows)} rows")
    for kind, n in target_total.items():
        print(f"   base flags the target in {target_hits[kind]}/{n} {kind} rows (expected: high)")
    print(f"   entities outside every labelled span and target: {sum(context_hits.values())}")
    for (kind, label, text), n in context_hits.most_common(40):
        print(f"      {n:4d}  {kind:<22}{label:<16}{text!r}")


# ── main ──────────────────────────────────────────────────────────────────────

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hi-rows", type=int, default=4000, help="Hindi source rows (x2 spellings)")
    ap.add_argument("--te-rows", type=int, default=1500, help="Telugu source rows (x2 spellings)")
    ap.add_argument("--eval-translit", type=int, default=300, help="held-out source rows per script")
    ap.add_argument("--replay-en", type=int, default=3000)
    ap.add_argument("--replay-other", type=int, default=400, help="per non-English replay language")
    ap.add_argument("--replay-lower", type=int, default=3000,
                    help="lowercased English replay rows, labelled from the cased original")
    ap.add_argument("--eval-en", type=int, default=400)
    ap.add_argument("--eval-other", type=int, default=100)
    ap.add_argument("--out", default="data/pii_adapter.jsonl")
    ap.add_argument("--eval-out", default="data/pii_eval.jsonl")
    ap.add_argument("--seed", type=int, default=17)
    ap.add_argument("--no-model", action="store_true", help="skip replay and the label audit")
    args = ap.parse_args()
    rng = random.Random(args.seed)

    from datasets import load_dataset
    stream = load_dataset("ai4privacy/open-pii-masking-500k-ai4privacy",
                          split="train", streaming=True)

    quota_train = {"hi": args.hi_rows, "te": args.te_rows}
    quota_eval = {lang: args.eval_translit for lang in SCRIPTS}
    quota_replay = {lang: (args.replay_en if lang == "en" else args.replay_other)
                    for lang in REPLAY_LANGUAGES}
    quota_gold = {lang: (args.eval_en if lang == "en" else args.eval_other)
                  for lang in REPLAY_LANGUAGES}
    if args.no_model:
        quota_replay = {lang: 0 for lang in REPLAY_LANGUAGES}
    used = Counter()

    train: list[dict] = []
    held_out: list[dict] = []
    replay_texts: list[tuple[str, str]] = []
    scanned = 0
    for record in stream:
        scanned += 1
        lang = str(record.get("language", "")).lower()
        if lang in SCRIPTS:
            if used[("train", lang)] < quota_train[lang]:
                # The second spelling of every other row gets lowercase names.
                lower = used[("train", lang)] % 2 == 1
                built = [transliterated_row(record, lang, doubled=d, lower_names=d and lower)
                         for d in (False, True)]
                if all(built):
                    train.extend(built)
                    used[("train", lang)] += 1
            elif used[("eval", lang)] < quota_eval[lang]:
                # Unmapped labels are KEPT in the eval: a passport number is PII
                # whether or not the model has a head for it, and the eval asks
                # "was it covered", not "was it labelled the same".
                built = transliterated_row(record, lang, doubled=bool(used[("eval", lang)] % 2),
                                           mapped=False)
                if built:
                    built["kind"] = "translit_eval"
                    held_out.append(built)
                    used[("eval", lang)] += 1
        elif lang in REPLAY_LANGUAGES:
            if used[("replay", lang)] < quota_replay[lang]:
                if record.get("source_text"):
                    replay_texts.append((record["source_text"], lang))
                    used[("replay", lang)] += 1
            elif used[("gold", lang)] < quota_gold[lang]:
                built = gold_row(record)
                if built:
                    held_out.append(built)
                    used[("gold", lang)] += 1
        done = (all(used[("train", l)] >= quota_train[l] for l in SCRIPTS)
                and all(used[("eval", l)] >= quota_eval[l] for l in SCRIPTS)
                and all(used[("replay", l)] >= quota_replay[l] for l in REPLAY_LANGUAGES)
                and all(used[("gold", l)] >= quota_gold[l] for l in REPLAY_LANGUAGES))
        if done or scanned > 600_000:
            break
        if scanned % 25_000 == 0:
            print(f"  scanned {scanned:,} rows", flush=True)
    print(f"scanned {scanned:,} rows: " + ", ".join(f"{k[0]}/{k[1]}={v}" for k, v in sorted(used.items())))

    edge_train = pii_edge_cases.build("train", rng)
    edge_eval = pii_edge_cases.build("eval", random.Random(args.seed + 1))
    train.extend(edge_train)
    held_out.extend(edge_eval)

    if not args.no_model:
        sys.path.insert(0, str(ROOT / "scripts"))
        from pii_model import load_pipeline
        print("\nloading the base model for replay labels and the audit…", flush=True)
        pipe = load_pipeline()
        train.extend(replay_rows(pipe, replay_texts, args.replay_lower))
        audit(pipe, edge_train, "edge cases, train")
        audit(pipe, edge_eval, "edge cases, eval")

    # Nothing in the eval may appear in training, by text.
    train_texts = {r["text"] for r in train}
    leaked = [r for r in held_out if r["text"] in train_texts]
    if leaked:
        print(f"\nremoving {len(leaked)} eval rows whose text also appears in training")
        held_out = [r for r in held_out if r["text"] not in train_texts]

    rng.shuffle(train)
    for path, rows in ((ROOT / args.out, train), (ROOT / args.eval_out, held_out)):
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as fh:
            for row in rows:
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"\nwrote {len(rows)} rows -> {path.relative_to(ROOT)}")
        for (kind, group), n in sorted(Counter((r["kind"], r.get("group", "")) for r in rows).items()):
            print(f"   {kind:<24}{group:<18}{n}")

    print("\nsamples:")
    for r in [r for r in train if r["kind"] == "translit"][:4]:
        print(f"   [{r['group']}] {r['text'][:110]!r}")
        for s in r["spans"][:3]:
            print(f"        {s['label']:<12} {r['text'][s['start']:s['end']]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
