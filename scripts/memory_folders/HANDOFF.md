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

## Session 2026-10-16 night (laptop, not the desktop): round 10b on Kaggle, who-is-who audits, OmniRoute
This PC = Ryzen 5 5500U laptop (Vega iGPU, 7.3 GB RAM): no ROCm, so training runs on KAGGLE.
- **r10b**: Kaggle dataset primnox-identity-rows was MISSING primnox-r10.py (r10b would have crashed in setup);
  versioned it. Added a training deadline (9.5 h after start, then the last epoch checkpoint is tested). Pushed
  00:13 IST (primnox-r10b v1). Collect: `python -m kaggle kernels output anikethpani/primnox-r10b -p out`.
- **agy 1.3.6** (auto-updated): only gemini-3.8-flash-{high,medium,low}, claude-sonnet-4-6, opus-4-6, gpt-oss-120b.
  It prints its `result` event and then often NEVER EXITS: drive.agy now reads the stream and kills agy once the
  result is in (before: every call sat until the 45 min timeout). Sonnet + GPT-OSS credits ran out at 00:58
  ("AI credits balance is too low"); Gemini 3.8 Flash still works. Flash-high runs out of output tokens on long
  timelines -> retry at medium (`IDENTITY_POOL=gemini-3.8-flash-medium`, `IDENTITY_WRITE_AS=...high=...medium`).
- identity.py: GONE map (unwritten train -> 3.8 Flash, blind -> Sonnet, open -> GPT-OSS); auditors(writer, home):
  audits on disk first, then IDENTITY_POOL (default Sonnet, 3.8 Flash, GPT-OSS), one per model family, never the
  writer's family. duo.py uses the same.
- **OmniRoute** (user OK'd it as a source): `omniroute serve` -> 127.0.0.1:20128; drive.agy("...", "omni:<id>").
  Only OpenRouter answers; deepseek-web/qwen-web/huggingchat/lmarena/gemini-web broken. Gate on pilot p01
  (agreement with the writer): Nemotron 3 Ultra free kind 89 / about 71 / speaker 76% vs 3.8 Flash 97/89/92%, and
  7-10 min per audit (504 at 10 min) -> NOT used. Inkling free = 403.
- **Who-is-who state at 02:20**: train 40/40 written. Audited: the 16 Pro-written people (3.8 Flash, 4 also
  Sonnet) + 4 Flash-written (Sonnet/OSS from before the credits ran out); the other 20 Flash-written people need a
  non-Gemini auditor = Sonnet/GPT-OSS credits (swap the agy account). Voted: train 20 people (writer=auditor1 kind
  89.7 / about 70.2 / folder 66.0%, below the pilot's 92/83/77; replaces kept 171/240); blind 9 people, writer 3.7
  Flash + auditor 3.8 Flash (same family; replaces kept only 55/105). Blind p10-18 unwritten (Sonnet), open 0/6
  (GPT-OSS). Rows (work copy -> private/kaggle_identity_ds): fit = 3,352 rows from 24 people (r10b had 593 from
  4); blind 1,198 rows (147 held-out-section).
- Work folder: session scratchpad work/ (agy/ = scripts + identity/ + duo/; sync_back.sh copies people, audits,
  votes into private/who_is_who_data). Kill chains by command line (TaskStop does NOT kill Git Bash trees).
- **r10c** drafted (private/primnox-r10c): r10b recipe, full who-is-who rows, two seeds (r10c / r10c2) for noise.
  Push after: (1) r10b results confirm the recipe, (2) the 20 Flash-written people are audited, (3) dataset
  versioned (`kaggle datasets version -p kaggle_identity_ds -m ...`, relative path), (4) Kaggle quota (resets Sat
  05:30 IST).
- Speed: r9 -> ONNX (+ .dml.onnx) in the scratchpad. Laptop: DirectML iGPU 474 ms vs CPU 970 ms per comparison,
  identical probabilities on 48 pairs; batch 120 runs out of iGPU memory (head.py's small batches are fine).
  Desktop RX 9060 XT: 50 ms. Next speed step stays: distil ~150M.
- Rows copied back into private/kaggle_identity_ds (02:35; NOT yet uploaded to Kaggle). The blind rows changed from
  1,399 provisional (writer only, what r10b scores on) to 1,198 voted (writer + 3.8 Flash): r10b's who-is-who
  numbers are not comparable with r10c's; r10c re-scores r9 on the new rows for a fair pair. Duo: 14 pairs voted
  (p14, p16 need a non-Gemini auditor).

## Round 10b results (finished 2026-10-16 06:37 IST, 6 h 20 min; files in private/results_r10b/)
| test | r9 | r10w (weighting only) | r10f (+ who-is-who pilot, 4 people + 11 duo) |
|---|---|---|---|
| blind v2 changes | 101/112, 0 wrong | 100/112, 0 wrong | 99/112, 2 wrong |
| LongMemEval KU F1 | 0.78 | 0.76 | 0.77 |
| DNLI test / verified F1 | 0.57 / 0.64 | 0.54 / 0.61 | 0.56 / 0.64 |
| filing folder / type / slot | 92 / 95 / 71 | 93 / 100 / 70 | 93 / 90 / 74 |
| blind v2 search, own changes + own filing + code names/links (top-1 / top-3) | 86.5 / 97.7 | 86.0 / 97.1 | 87.7 / 97.1 |
| who-is-who blind (PROVISIONAL writer labels) folder / kind / about | 20.3 / 63.1 / 53.5 | 20.5 / 31.3 / 50.6 | 54.3 / 83.4 / 65.5 |
| who-is-who held-out sections, folder | 15.4 | 19.2 | 51.9 |
| confidently wrong (p >= 0.8) | 31 | 10 | 63 |
- Weighting the change rows: OPEN, not refuted. Kaggle r10w 100/112, but the desktop run of the same recipe
  got 103 (see the desktop note below); needs repeated runs.
  Halving the filing rows cost nothing measurable and halves the run.
- Who-is-who training works even from 4 people (folder 20 -> 54%, held-out sections too), but r10f is confidently
  wrong twice as often. Code-only baseline on the same rows: folder 30.1 / kind 80.7 (always "fact" 81.9).
- REALTALK sweep ran on Kaggle (r10w 569, r10f 440 retirements) but could NOT be scored: the REALTALK question
  file (realtalk/e2e_llm_common.json) was in the old scratchpad, which has been cleaned up. Rebuild it with
  realtalk_e2e.py (needs the REALTALK repo + an extractor) before the real-chat fix can be judged.
- **Round 10c pushed 2026-10-17 10:45 IST** (dataset version with 3,352 fit rows from 24 people, 14 duo pairs,
  voted blind rows): r10c + r10c2 (second seed). Collect with
  `python -m kaggle kernels output anikethpani/primnox-r10c -p out`; score blind v2 search like round 10b
  (add_named_folders.py filed_<tag> named_<tag>; FOLDERS_OUT=named_<tag> real_pipeline.py blind retired_<tag>_blind.json).
- Still blocked on agy Claude / GPT-OSS credits (checked 10:41 Saturday): 20 Flash-written training people + duo
  p14/p16 need a non-Gemini auditor; blind p10-18 (Sonnet writer) and open (GPT-OSS writer) unwritten. When
  credits return: run work/chain.sh (or rebuild the work folder from scratch_scripts + private/who_is_who_data).

## Round 10c results (pushed 2026-10-17 10:45 IST, about 7.5 h; files in private/results_r10c/) and the public update
| test | r9 | r10c | r10c2 (other seed) |
|---|---|---|---|
| blind v2 changes | 101/112 | 98, 0 wrong | 101, 0 wrong |
| LongMemEval KU F1 | 0.78 | 0.76 | 0.76 |
| DNLI test / verified | 0.57 / 0.64 | 0.52 / 0.59 | 0.50 / 0.57 |
| filing folder / type / slot | 92 / 95 / 71 | 92 / 90 / 71 | 92 / 90 / 70 |
| blind v2 search own changes + own filing | 86.5 / 97.7 | 87.1 / 97.7 | 87.7 / 97.7 |
| who-is-who VOTED blind (1,198): folder / held-out folder | 16.9 / 11.6 | 55.2 / 55.8 | 64.1 / 51.2 |
| kind / about / new-folder type | 68.1 / 58.8 / 55.2 | 89.1 / 83.5 / 98.3 | 89.9 / 81.5 / 94.8 |
| ask right / asked (10 gold) ; confidently wrong | 0/24 ; 24 | 3/9 ; 10 | 3/9 ; 24 |
Code-only baseline on the voted blind rows: folder 29.7 (held-out 9.3), kind 84.7 (always fact 86.1), about 39.5,
type 79.3 (always person), asks 71 times, 3 right. Voted blind labels have NO positive merges/splits.
- Seed noise: 98 vs 101 changes, folder 55 vs 64 -> r9 101 vs r7 104 is noise. DNLI falls on both seeds as
  who-is-who data grows: the open problem for the next round (look at the soft cap / DNLI row share).
- Public repo Primnox/Memory-system updated 2026-10-18 (commit a9158bd): top README (who-is-who bullet, Hindsight
  numbers, Latest = round 10, roadmap), folders/README.md (= scratch_scripts/folders_README.md = public_copy),
  folders/results/round10b + round10c, kaggle r10b/r10c jobs, who-is-who scripts + specs; docs/HANDOFF.md no
  longer links the private app repo. Published by syncing public_copy/ into the clone (publish_folders.py's
  inputs are gone) and scanning with the same private-string / REALTALK-id checks. The who-is-who people and
  labels themselves are NOT published.
- **Round 10b had ALSO been run on the desktop** (RX 9060 XT, commit 61fce86, 2026-10-12, files in
  scripts/memory_folders/results_r10b/; this laptop had not fetched it). Same data and recipe, different
  hardware: r10f who-is-who folder 33.5% (Kaggle 54.3%), confidently wrong 1 (Kaggle 63), DNLI test F1 0.46
  (Kaggle 0.56); r10w DNLI 0.59 (Kaggle 0.54). Run-to-run variance is larger than the two Kaggle seeds showed:
  repeat a round before calling any single difference a finding. Always `git fetch` before starting a round.

## 2026-10-19: who-is-who sets completed with Claude Code subagents; round 10d
- agy still had no Claude/GPT-OSS credits, so the user said "use your stuff": Sonnet subagents (Agent tool,
  model sonnet, 4-5 at a time; two 5-hour usage limits were hit and the stopped agents resumed with SendMessage).
  `scratch_scripts/subagent_tasks.py make` writes one prompt file per missing task (subagent/tasks.json);
  a subagent reads it, writes ONE JSON file by hand (no code), writers run `subagent_tasks.py check <id> <file>`
  until OK; `take <id>` validates and files it (audits as audit_claude-sonnet-5-5.json, writes with writer
  claude-sonnet-5-5). Prompts list: private/subagent_prompts_used/tasks.json.
- Done: 48 Claude audits (32 training, 9 blind, 7 duo); blind p10-p18 and open p01-p06 written by Sonnet;
  Gemini 3.8 Flash (agy) audited the Sonnet-written people. Votes: train 40 people (writer=auditor1 kind 90.9 /
  about 75.4 / folder 70.3; replaces kept 372/475); blind 18 (91.0 / 86.5 / 80.8; 151/207); open 6 (93.7 / 85.7 /
  85.3; 61/68); duo 16 (228/233). Rows: fit 6,362 from 44 people; blind 2,763 (350 held-out); open 942. Code-only
  on blind: folder 27.4, kind 76.6 (always fact 80.3), about 37.3; open: 23.2 / 79.7 (78.6) / 35.8.
  Voted merges: 0 in blind and open; splits 1 / 2 -> merge/split still unmeasured.
- Caveat: Sonnet wrote blind p10-18 + open AND audited every training person.
- Round 10d (private/primnox-r10d): r10c recipe + seeds, all 44 people -> paired with r10c per seed.

## Round 10d results (pushed 2026-10-19 09:43 IST, finished ~18:45; private/results_r10d/)
| test | r9 | r10c / r10c2 | r10d / r10d2 |
|---|---|---|---|
| blind v2 changes | 101, 0 wrong | 98, 0 / 101, 0 | 101, 3 wrong / 100, 2 wrong |
| LME KU F1 | 0.78 | 0.76 / 0.76 | 0.75 / 0.77 |
| DNLI test / verified | 0.57 / 0.64 | 0.52/0.59, 0.50/0.57 | 0.49/0.56, 0.50/0.57 |
| filing folder/type/slot | 92/95/71 | 92/90/71, 92/90/70 | 92/90/72, 92/86/71 |
| blind v2 search own filing (top-1/top-3) | 86.5/97.7 | 87.1/97.7, 87.7/97.7 | 88.3/97.7, 88.9/96.5 |
| who-is-who FULL blind (2,763): folder / held-out | 19.7 / 12.0 | pending | 66.7/59.8, 66.7/62.0 |
| about / kind / type | 60.1 / 58.6 / 58.3 | pending | 82.3/86.8/89.7, 83.2/88.0/90.4 |
| open set (942): folder / about / kind | 24.0 / 61.9 / 56.6 | pending | 65.0/84.4/90.4, 66.5/83.7/92.2 |
| ask right/asked (31 gold blind) ; conf. wrong blind/open | 0/35 ; 59/18 | — | 11/31, 18/47 ; 73/24, 52/18 |
- Code-only: blind folder 27.4 / about 37.3 / kind 76.6 (always fact 80.3); open 23.2 / 35.8 / 79.7 (78.6).
- r10c re-score on the complete sets: kaggle job primnox-r10c-rescore pushed 18:17 IST, still QUEUED at 21:05;
  Kaggle output downloads also failing (IncompleteRead, then HTTP 502 from kaggleusercontent) -> could not run
  it locally either. When it runs: `python -m kaggle kernels output anikethpani/primnox-r10c-rescore -p out`,
  then add the r10c columns to folders_README (public_copy) + top README. Local fallback ready:
  scratchpad make_local_ideval.py (needs the r10c models; direct links via ListKernelSessionOutput + curl -C -).
- Public Memory-system updated: 8dad5b7 (round 10d).
- Open questions: DNLI falls with who-is-who data on every run; r10d makes 2-3 wrong retirements (r10c 0).
- **r10c re-score done 2026-10-20 00:17** (it sat ~6 h in Kaggle's queue; private/results_r10c_rescore/). Same rows,
  per seed r10c -> r10d: blind folder 50.7 -> 66.7, 61.5 -> 66.7; held-out 48.9 -> 59.8, 56.5 -> 62.0; open folder
  42.9 -> 65.0, 59.8 -> 66.5; about/kind/type flat (82-92); asks right 6 -> 11, 6 -> 18; confidently wrong blind
  22 -> 73, 57 -> 52. More people = better folder choice AND the seeds converge. Public: cc9e480.
