# Privacy Mirror adapter: bigger edge cases, trained and measured

The Privacy Mirror's PII model (`Isotonic/deberta-v3-base_finetuned_ai4privacy_v2`)
is English-first. On romanised text it fails both ways: it redacts greetings
(`namaste` → FIRSTNAME at 0.999) and it leaks real PII. A LoRA adapter for it
had a corpus and a training script, but had never been trained.

This is that adapter: a wider set of edge cases, trained on CPU and measured
through `mirror._detect_spans`, the path text actually takes to the cloud.

**The adapter is not wired into `mirror.py`, and no adapter weights are
committed.** Three rounds were trained. The best one does what it was trained
to do and passes every check on the held-out set below, but on the separate
red team ([PII_REDTEAM.md](PII_REDTEAM.md)) it leaks slightly more than the
base model, so it is not shipped. Most of what it leaks there the model did
find, and the mirror then threw away, so the next step is the mirror, not more
training.

## Results

Round 3, held-out set (`data/pii_eval.jsonl`, 2,463 rows), through the mirror:

| held-out slice | base model | round 3, epoch 1 | round 3, epoch 2 |
|---|---|---|---|
| greetings, `known_failure` (namaste etc.), redacted | 78/111 (70%) | 34/111 (31%) | 31/111 (28%) |
| greetings, `unseen_word`, redacted | 134/171 (78%) | 73/171 (43%) | 66/171 (39%) |
| greetings, `unseen_language`, redacted | 151/180 (84%) | 98/180 (54%) | 89/180 (49%) |
| code-mixed lines with no PII, any redaction | 62/80 (78%) | 12/80 (15%) | 8/80 (10%) |
| romanised Hindi, all PII leaked | 355/725 (49%) | 148/725 (20%) | 157/725 (22%) |
| romanised Hindi, **names** leaked | 137/297 (46%) | **15/297 (5%)** | 21/297 (7%) |
| romanised Telugu, all PII leaked | 428/973 (44%) | 199/973 (20%) | 188/973 (19%) |
| romanised Telugu, **names** leaked | 167/422 (40%) | **33/422 (8%)** | 28/422 (7%) |
| PII in romanised sentences (`romanised_pii`), leaked | 17/126 | 0/126 | 0/126 |
| English names leaked | 39/488 (8.0%) | 18/488 (3.7%) | 17/488 (3.5%) |
| German / Spanish / French names leaked | 20 / 5 / 6 | 19 / 5 / 4 | 19 / 4 / 5 |
| Italian / Dutch names leaked | 8 / 15 | 6 / 9 | **10** / 14 |
| synthetic names: plain / short (`Li`, `Bo`) / lowercase | 12 / 10 / 14 | 5 / 6 / 12 | 6 / 4 / 8 |
| `bench_scrubber` leaks by shape | 7/840 | 4/840 | 4/840 |
| `bench_scrubber` V1 corpus leaks | 0 | 0 | 0 |
| `bench_scrubber` spans on clean technical text | 18 | 25 | 25 |
| paired: leaks fixed / new leaks | — | 704 / 161 | 695 / 148 |

Epoch 2 fails one check (Italian names, 10 against the base model's 8), so
epoch 1 is the candidate. On this set it passes every one: no name slice
worse than the base model, fewer bench leaks overall, no V1 leaks. Two costs
are real even here. On the bench's lowercase single-name shape it leaks 3/30
against the base model's 1/30 (fewer elsewhere, so 4/840 in total), and it
puts seven more placeholders into clean technical text, mostly
`TIMESTAMPTZ` read as a date.

Then the red team, which it was not trained for and which no round has seen:

| red team (633 PII values, 99 words that must survive) | base model | round 3, epoch 1 | round 3, epoch 2 |
|---|---|---|---|
| PII leaked | 130/633 (20.5%) | 140/633 (22.1%) | 137/633 (21.6%) |
| plain words redacted | 47/99 | 34/99 | 34/99 |
| paired: leaks fixed / new leaks | — | 47 / 57 | 42 / 49 |

It fixes greetings, glued suffixes (`Rahulko`), repetition and romanised
sentences, and loses obfuscated emails (0 → 10), names in paths and handles
(4 → 8), two UPI IDs, a Slack token, a private-key line, a PIN and one
password (typed in two places). It also catches credentials the base model
missed, so that family stays at 7/24 either way.
Traced case by case, most of those new leaks are values the adapter **did**
tag, with a ragged edge (`meghana do` / `t rao`), that the mirror's
word-fragment check then discarded whole, or a certain regex city swallowed
by a weaker STATE guess that then failed its own gate. Both are mirror bugs
the base model hits too; see [PII_REDTEAM.md](PII_REDTEAM.md).

### Earlier rounds

- **Round 1** learned "lowercase means not a name": bench single-name
  lowercase 17/30 leaked, English names 9.4%, short names 8/40, and a new IBAN
  leak. Rejected.
- **Round 2** added lowercase names, case-invariance replay and more replay.
  Every name slice came in at or under the base model, but the bench leaked
  10/840 against 7 (`wei`, `mei`, `ingrid`, `kwame` lowercase and case-mixed).
  Not shipped.
- **Round 3** added lowercase-name templates and more names of the kinds that
  still leaked (the table above).

## What the edge cases are

`scripts/pii_edge_cases.py` has five families. (It and the other scripts named here aren't in the tree any more:
`git show 5da924e5:scripts/pii_edge_cases.py`, with the rest beside it.)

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
python scripts/pii_redteam.py --name base --out rt_base.json
python scripts/pii_redteam.py --adapter backend/models/pii-adapter --name adapter --out rt_adapter.json
python scripts/pii_redteam.py --compare rt_base.json rt_adapter.json
```

Training is seeded (`--seed 17`): two epochs at batch 16 is about 100
minutes on 4 CPU cores. That is why no weights are committed for an adapter
that did not pass: the data and the scripts are, and they rebuild it.

## Wiring it in, when that is decided

`mirror._load_model()` builds the pipeline from `mdl`. The adapter attaches
before that: `PeftModel.from_pretrained(mdl, <adapter dir>).merge_and_unload()`,
which is exactly what `scripts/pii_model.load_model` does. That needs `peft`
in the backend's requirements, and the adapter directory added to
`primnox2_backend.spec`'s datas next to `models/pii`.
