# Handoff: folder memory / 500M model (2026-10-11)

Private. Everything a fresh session needs. The session scratchpad is temporary; THIS folder is the durable copy.

## Goal and the rules the user set
- Ship a fully local memory: a ~500M model (Laya fine-tune) that **decides what changed AND builds/updates the index**
  (folders + slots + days + cards). LLMs (Gemini via agy, Claude subagents) only TEACH it. User, emphatic: "the index is
  updated by the 500M model only." Also: stop drifting between side threads; focus = this model.
- Target: LongMemEval KU F1 0.69 -> 0.81 locally (Gemini 3.1 Pro judge = 0.80); extractor is the lever for that (local 7B
  extractor 0.67, v2 retrain worse 0.60).
- Do not promote/announce until: fresh blind set, REALTALK fix, head-to-head with Hindsight (user: "we will wait").
- Standing constraints: never Opus subagents (Sonnet, modest fan-out); never link Primnox/main or call the core open source on
  public surfaces; v3 stays private; REALTALK data/filings NEVER committed (no licence); proof sets never trained or tuned on:
  blind v2, LongMemEval, Dialogue NLI, REALTALK; chat people + v3 + writers A-D + multilang are head TRAINING data.
- "Timebleed" (user's word) = a filing that saw later facts; use bleed-free (one fact per call) filing for anything scored.
- Claude never handles credentials: the user logs in to Kaggle (`kaggle auth login --force`, ~3 h sessions) and swaps agy accounts.

## Results so far (all in folders/results/, numbers also in folders/README.md)
Blind v2 (171 q, first/top-3): plain 41.5/85.4; today's app (r7 head + dates) 80.1/94.2; + cloud-LLM folders 87.7/97.7;
+ 3B-LLM folders 84.8/97.1; **500M r9 own changes + own index (+ code-written names/labels) 86.5/97.7** (labels rule was
designed after seeing blind v2; ablation without labels 83.0 — optimistic until a fresh blind set).
Round 9 (kaggle/primnox-r9-filing): change detection 101/112, 0 wrong (r7 104); LME F1 0.78; DNLI 0.57/0.64 (r7 0.61/0.69);
filing vs teacher on 8 unseen people: folder 92%, type 95%, slot 71%. Round 8 (head reads tags) failed -> r7 stays.
Real chats (REALTALK): head retirements hurt (plain 45.7/66.1 -> app 40.0/56.2 -> question decides 42.8/61.2); folder
cards without head 44.8/69.5. 3B clerk left 58% of REALTALK unfiled (trained on first-person single-user people only).

## Next steps, in order
1. **Who-is-who benchmark + data** (specs/IDENTITY_CASES.md = 404 cases, scenarios A-G, labels, rules, coverage plan):
   machine-readable coverage map; generator spec; Gemini pilot via agy (writers invent NEW traps too); 2-of-3 audit
   (writer + 2 auditors); training batch + a blind set from a different writer, plus one written with no category list;
   hold whole sections out of training; measure per section; release bar = share of failures from never-seen categories
   < 10% (Good-Turing). Model decision set (all choices): folder existing/new/ASK; statement kind (fact, plan, hypothetical,
   question, quote, joke, rumour, correction, fiction); who it is about; is it a change; merge/split of two folders.
   Code guarantees: never merge by name alone (identity = name + relationship), reversible merge/split, nothing deleted.
2. **Round 10**: weight the change rows so 104/112 and DNLI come back; add the new decision types; two-person third-person
   training people for the real-chat failure (REALTALK stays eval-only).
3. Run the Kaggle jobs that are READY (below). 4. Speed: export r9 to ONNX, DirectML on this PC's AMD Radeon
   (needs onnxruntime-directml; ort here has CPU only; laya_export_onnx_upstream.py / onnx_dml.py), then distil ~150M.
   5. Ship: backend/primnox2/memory/head.py already runs the head in the background; needs a model download step.

## Jobs ready (Kaggle weekly GPU quota 30 h; resets Sat 05:30 IST)
- `kaggle/primnox-hindsight-bench` — Hindsight (vectorize-io, MIT) on blind v2 with local Qwen 7B via Ollama; fixed
  (model warm-up, HINDSIGHT_API_LLM_TIMEOUT=900, zstd). `python -m kaggle kernels push -p <dir>`; output -> hs_bench_results.json;
  score like Primnox (first/top-3/R@10 over the 171 answerable questions).
- `kaggle/primnox-r8b-realtalk` — fixed (vec table covers both sets); less important now.

## How things connect
`agy/` scripts: folders.py (cloud clerk), clerk_step.py (Claude-subagent clerk), build_clerk_data.py, build_filing_rows.py
(-> kaggle_filing_ds), add_named_folders.py (code names + labels), real_pipeline.py / question_modes.py / folder_eval.py /
folder_index.py (scoring), publish_folders.py (-> public Memory-system folders/; rmtree's the target, so edit the
sources `folders_README.md`, `IDENTITY_CASES.md`, not the output). Datasets on Kaggle (private, anikethpani):
primnox-filing-rows, primnox-clerk-train, primnox-memory-r7-train, primnox-memory-r8i-train, primnox-folders-input,
primnox-head-sweep-input, primnox-lme-extract. Public repo: github.com/Primnox/Memory-system (folders/, round7/).
