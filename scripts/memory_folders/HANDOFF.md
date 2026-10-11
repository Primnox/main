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

## Session 2026-10-11 night (not committed; files on disk)
Work folder: the session scratchpad `.../13e87ac5-.../scratchpad/work` (agy/, ms/, kaggle/, kaggle_*_ds). Durable copies:
scratch_scripts/ (scripts), private/primnox-r10, primnox-r10a, primnox-hindsight-bench (jobs), private/kaggle_identity_ds,
private/who_is_who_data (people, audits, votes). The OLD work folder with chat/, folders/, realtalk/, kaggle_ds (v3)
is still on this PC: `%TEMP%/claude/C--Users-aniketh-Projects-Primnox/4a0f56c8-.../scratchpad`.
- Hindsight DONE (version 4; run 3 had failed: embedded Postgres refuses root, fixed by running as user `hs`):
  blind v2 171 q: first 39.8%, top 3 73.7%, share in top 10 87.4% (current 34.4/74.2, past 38.9/61.1, multi
  62.5/100); 12/12 people, 3-4 min per person on a T4. Written into scratch_scripts/folders_README.md and
  public_copy/README.md (+ results/hs_bench_results.json); NOT yet published to the public repo (needs the user's OK).
- Kaggle login came back at 02:25: dataset anikethpani/primnox-identity-rows created (the CLI needs a RELATIVE -p path
  on Windows), r10a version 2 pushed at ~02:35 (version 1 had no dataset attached). Output -> work/r10a_out.
- Who-is-who: `identity_map.py` -> identity_map.json (404 cases: 224 model [184 train, 40 held out], 140 code,
  30 test, 10 answer; held-out sections drawn with seed 20261011: 33, 40, 42, 43). `SPEC_IDENTITY.md` + `identity.py`
  (write / audit / vote; writers Gemini 3.1 Pro + 3.8 Flash; third annotator Gemini 3.7 Flash; blind writer 3.7 Flash,
  open-set writer 3.6 Flash, because Claude and GPT-OSS in agy had no credits; same-family caveat).
  Decisions labelled per statement: kind (9), about (4), folder (speaker / existing / new / ask), new_folders, updates,
  mentions, replaces, merge, split, cases. `build_identity_rows.py` -> choice rows (folder incl. ASK, type, kind,
  about, merge, split; 2 statements of context). `identity_baseline.py` = code-only baseline.
- Pilot (4 people, 2 audits each): writer vs auditor agreement kind 92/91%, about 83/81%, folder 77/76% (after
  matching folders by content), 2-of-3 majority exists for 98-99% of decisions; replaces pairs kept 17/24.
  Folder disagreements were mostly "speaker vs a new folder for a thing" -> spec rule added (user is the subject ->
  speaker). Spec also now requires 8-14 real changes and, via the validator, >= 1 merge and >= 1 split.
- Code-only baseline (name match -> folder; several -> ask; keyword kinds): pilot folder 45.9%, kind 71.0% (always
  "fact" = 77%); blind (PROVISIONAL writer-only labels, 9 people, 1,399 rows) folder 30.1% (held-out sections 17.3%),
  kind 80.7% (always fact 81.9%), about 38.6%; it asks 89 times where 14 were right.
- Duo (`SPEC_DUO.md`, `duo.py`): 16 two-person third-person pairs written; 11 voted (9 with 2 audits, 2 with 1:
  writer+auditor must agree); auditors kept 157 of the writers' 163 change pairs.
- STOPPED at 01:39-01:47: agy credits ran out for EVERY model (Gemini too) and the Kaggle login expired. State: identity
  train 15/40 written, 0 audited; blind 9/18 written (provisional labels, few merges/splits), open 0/6.
- r10a is packaged (not pushed): change rows x2 + filing + 4 audited pilot people + 11 duo pairs; evaluates r10a and
  r9 on the provisional blind rows, sweeps blind v2 + REALTALK retirements, files blind v2 (r9 filer). Dataset
  `private/kaggle_identity_ds` -> anikethpani/primnox-identity-rows (new); kernel `private/primnox-r10a`.
  r10 (full) waits for the 40 audited training people (`assemble_r10.py`, then push `primnox-r10`).
- State at 10:35: agy had a short quota window at 06:10 (17 more training people written: train 32/40, still 0
  audited), then out again ("individual quota reached", then credits). r10a version 2 still RUNNING (~8 h; Kaggle's
  limit is 12 h). Next: swap agy account -> audits (auto_resume.sh agy mode does audits first) -> vote train ->
  build_identity_rows.py pilot train blind -> assemble_r10.py -> `kaggle datasets version -p kaggle_identity_ds -m ...`
  (relative path) -> push primnox-r10. Compare r10a vs r9 on blind v2 changes (104/101), DNLI, LME, who-is-who.
- r10a ENDED at Kaggle's 12 h limit 85 steps short of finishing epoch 3 (step 7500 of 7585 at 43,128 s; 60,677
  items); nothing saved (the model is written only at the end, and its per-epoch checkpoint was outside
  /kaggle/working). Not a freeze: the live log view was stale. Cost 12 GPU hours.
- r10b (fix): change rows once, filing rows halved (seed 20261012), ~30k items; variants r10w (weighting only) and
  r10f (+ who-is-who pilot + duo); per-epoch checkpoints in the kept folder. Kaggle job `private/primnox-r10b`
  (two T4s side by side). LOCAL version for the desktop (RX 9060 XT 16 GB, PyTorch ROCm on Windows):
  `desktop/run_r10b_local.py` (--smoke first; data from private/kaggle_r7_ds, kaggle_filing_ds, kaggle_lme_ds,
  kaggle_identity_ds; REALTALK sweep skipped, no data in git; results -> results_r10b/, commit them back).
  PyTorch: `pip install --index-url https://repo.amd.com/rocm/whl/gfx120X-all/ torch` (ROCm 7.2.1, PyTorch 2.9);
  install laya AFTER and check `torch.version.hip` is still set.
- `auto_resume.sh <hours> kaggle|agy` (running in background this session): when Kaggle works it creates the dataset
  and pushes r10a and fetches Hindsight; when agy works it finishes writes, audits and votes.
  Manually: `python -m kaggle datasets create -p kaggle_identity_ds`, wait ~3 min, `python -m kaggle kernels push -p
  kaggle/primnox-r10a`.

## How things connect
`agy/` scripts: folders.py (cloud clerk), clerk_step.py (Claude-subagent clerk), build_clerk_data.py, build_filing_rows.py
(-> kaggle_filing_ds), add_named_folders.py (code names + labels), real_pipeline.py / question_modes.py / folder_eval.py /
folder_index.py (scoring), publish_folders.py (-> public Memory-system folders/; rmtree's the target, so edit the
sources `folders_README.md`, `IDENTITY_CASES.md`, not the output). Datasets on Kaggle (private, anikethpani):
primnox-filing-rows, primnox-clerk-train, primnox-memory-r7-train, primnox-memory-r8i-train, primnox-folders-input,
primnox-head-sweep-input, primnox-lme-extract. Public repo: github.com/Primnox/Memory-system (folders/, round7/).
