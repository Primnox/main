# Privacy Mirror adapter: bigger edge cases, trained and measured

The Privacy Mirror's PII model (`Isotonic/deberta-v3-base_finetuned_ai4privacy_v2`)
is English-first. On romanised text it fails both ways: it redacts greetings
(`namaste` → FIRSTNAME at 0.999) and it leaks real PII. A LoRA adapter for it
had a corpus and a training script, but had never been trained.

This is that adapter: a wider set of edge cases, trained on CPU and measured
through `mirror._detect_spans`, the path text actually takes to the cloud.

**The adapter is not wired into `mirror.py`.** Shipping it changes what the
app redacts, so wiring it in is a separate decision.

## Results

Pending: the training run is in progress. Baseline (base model, through the
mirror, held-out set):

| held-out slice | base model |
|---|---|
| greetings, `known_failure` (namaste etc.) | 70.3% redacted |
| greetings, `unseen_word` | 78.4% redacted |
| greetings, `unseen_language` | 83.9% redacted |
| code-mixed lines with no PII, any redaction | 77.5% |
| PII in romanised Hindi, leaked | 49.0% |
| PII in romanised Telugu, leaked | 44.0% |
| English gold names, leaked | 7.2% |
| `bench_scrubber` leaks by shape / V1 leaks / clean-text spans | 7/840 · 0 · 18 |

## What the edge cases are

`scripts/pii_edge_cases.py` has five families:

| family | what it is | why it exists |
|---|---|---|
| `multilingual_negative` | greetings, thanks and interjections in ~30 languages, romanised | the measured failure: `namaste`, `shukriya`, `arigato` and others redacted as names |
| `codemixed_negative` | whole Hinglish / Tanglish / Tenglish / Banglish chat lines with no PII | the words in their own sentences, not only in English templates |
| `dual_use` | words that are a name only in context, both sides: "Will you check?" / "Will pushed the fix", "bahut sundar hai" / "Sundar ne PR merge kiya" | a model taught that greetings are safe must still read context |
| `name_positive` | names right after a greeting, before an honorific (`ji`, `bhai`, `didi`), lowercase, inside romanised Hindi, short ones (`Li`, `Bo`, `Om`) | the places the negatives teach the model to relax |
| `romanised_pii` | phones, emails and cities inside romanised sentences, with suffixes glued on (`Chennaila`, `Punelo`) | real PII in the shape the model fails on |

Romanised **Telugu** joins romanised Hindi in the transliterated corpus. It
comes from ai4privacy's Telugu rows, built the same way: context romanised,
PII left as it is.

## Why the numbers mean something

- **The split is by word, name and language, not by sentence.** Every word,
  name and city goes to train or eval by a stable hash of the word itself.
  Nine languages are held out entirely (Swahili, Korean, Turkish, Filipino,
  Zulu, Greek, Polish, Kannada, Vietnamese). Eval sentences use their own
  templates. So `unseen_word` and `unseen_language` measure generalisation.
  `known_failure` (the words measured before training, which are trained on)
  measures only whether the fix was learned.
- **`bench_scrubber.py` stays held out.** Every name it uses and every
  dual-use word in its clean text (Will, May, Mark, Hope, Grace, Bill) is kept
  out of training, so its numbers are still a held-out measurement.
- **The mirror is scored, not the raw model.** The model is installed as
  `mirror._pipeline`, so the regex backstop, score gates, never-scrub list,
  sentence-isolation pass and repeat propagation all run, as in the app.
- **A replay slice holds English still.** 2,200 English, French, German,
  Spanish, Italian and Dutch rows are labelled by the base model itself, not
  by ai4privacy's gold. The gold comes from a different ai4privacy release
  with different span conventions, and teaching it would move English.
- **A label audit runs over every synthetic row.** Each one goes through the
  base model before it is written, and any entity the model finds where the
  row says plain text is printed and read. All 639 distinct hits (2,869
  total) across the train and eval edge cases were fragments of the
  sentence's own words: `'kar diya'` as CURRENCY, `'kken'` from "irukken" as a
  surname, `'emma'` from "semma", `'allah'` from "mashallah". None was real PII
  labelled as plain text.

## Bugs fixed on the way

| bug | effect | fix |
|---|---|---|
| `LABEL_MAP` mapped `IDCARDNUM`→`IDCARD` and `TAXNUM`→`TAXNUM`; the model has neither | 796 of 8,260 rows built, then silently dropped by the trainer | rows with labels the model has no head for are dropped at build time, as the docstring always said |
| The trainer required an `I-` tag for every label; `SEX` and `ORDINALDIRECTION` have only `B-` | 530 rows dropped, including every Hindi "mera ling M hai" | a continuation piece takes the `B-` tag |
| The trainer labelled word pieces `B I I`; the base model emits `B B B` (measured, 43/44 tags agree now) | training would have quietly changed the tagging scheme, and with it the scores the mirror's gates read | encoder follows the base model's scheme (see `encode`) |
| Final-schwa deletion ran after long vowels were flattened | मेरा → `mer`, का → `k` | done on the ITRANS, where ā and a are still different letters |
| Romanisation replacements ran as a chain | वर्ष → `varshh` | one pass, longest token first |
| Romanisation ran over the Latin words in a Devanagari stretch | "Microsoft" would become "nicrosoft"; "API" → "aapi" | only Devanagari/Telugu runs are romanised |
| ITRANS has no letter for ऑ / ॉ (English loanwords) | 854 Devanagari characters left in the "romanised" corpus | mapped to ओ / ो first; any row still holding script outside its PII is dropped |
| "70 s per step, needs a GPU" | the adapter was never trained | that was fp16 weights on CPU. Loaded fp32 it is ~1.9 s per step on 4 cores |

## Reproduce

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
pip install transformers peft datasets indic-transliteration sentencepiece protobuf

python scripts/pii_adapter_data.py      # corpus + held-out eval (both committed)
python scripts/pii_adapter_train.py --epochs 2 --batch 16
python scripts/pii_adapter_eval.py --name base --out base.json
python scripts/pii_adapter_eval.py --adapter backend/models/pii-adapter --name adapter --out adapter.json
python scripts/pii_adapter_eval.py --compare base.json adapter.json
```

## Wiring it in, when that is decided

`mirror._load_model()` builds the pipeline from `mdl`. The adapter attaches
before that: `PeftModel.from_pretrained(mdl, <adapter dir>).merge_and_unload()`,
which is exactly what `scripts/pii_model.load_model` does. That needs `peft`
in the backend's requirements, and the adapter directory added to
`primnox2_backend.spec`'s datas next to `models/pii`.
