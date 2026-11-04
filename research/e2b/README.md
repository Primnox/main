# Project E2B — Phase 0: Environment, Architecture, Experiment Proposals

**Status (2026-11-04):** Phase 0 inspection is complete. No weights have been modified and no benchmarks have been run. **No improvement is claimed.**

Model under study: **Gemma 4 E2B, instruction-tuned (`gemma4-e2b-it`)**. Its pretrained base (`gemma4-e2b-pt`) is read only as a reference point (Section 3.5). No other Gemma 4 size is used.

---

## 1. Compute environment (measured)

| Resource | Measured |
|---|---|
| CPU | 4 physical cores, Intel Xeon @ 2.8 GHz, 1 thread/core; AVX-512 + VNNI (no AVX512-BF16, no AMX) |
| RAM | 15 GiB, no swap |
| GPU | none |
| Disk | ~30 GB free at session start |
| f32 GEMM (NumPy/OpenBLAS) | ~290 GFLOP/s at M ≥ 256 · ~115 at M = 32 · ~17 at M = 1 |
| Memory read | ~11 GB/s |
| Download from Google Cloud Storage | ~19 MB/s per stream; ~60 MB/s with 8 parallel streams (7 GB of decoder arrays in 112 s) |

**Network policy.** Allowed: `storage.googleapis.com`, `github.com`, `raw.githubusercontent.com`, `pypi.org`. Denied: `huggingface.co`, `kaggle.com`, `ollama.com`, `modelscope.cn`, `download.pytorch.org`, `ai.google.dev`, `arxiv.org`.

- **Where the weights come from:** Google's own bucket, as documented in `google-deepmind/gemma` (`gemma/gm/ckpts/_paths.py` → `gs://gemma-data/checkpoints/gemma4-e2b-it`). It is read anonymously over HTTPS.
- **Software stack:** PyTorch CPU wheels are unreachable, so the stack is the official JAX/Flax Gemma reference implementation (`pip install gemma`) plus NumPy.

**Throughput budget.** One forward pass costs about 4.6 GFLOP/token in the decoder plus 0.8 GFLOP/token for full-vocabulary logits, about 5.4 GFLOP in total. That gives:

- at most ~50 tok/s for batched scoring;
- ~20 tok/s for batched generation;
- ~1–3 tok/s for single-stream f32 decoding.

**Consequences:**

- Each variant is evaluated on hundreds of items, not thousands.
- A full suite takes about 0.5–1 h per variant.
- A CMA-ES search with hundreds of fitness evaluations is an overnight job on this machine.

## 2. Gemma 4 E2B architecture (official source + checkpoint)

Sources:
- the `Gemma4_E2B` class in `google-deepmind/gemma`, file `gemma/gm/nn/gemma4/_gemma4.py`, plus `_modules.py`, `_transformer.py` and `_config.py`;
- array shapes and dtypes read directly from the OCDBT checkpoint (`tools/ts_inspect.py`).

| Property | Value |
|---|---|
| Decoder layers | 35 |
| d_model / vocab | 1536 / 262,144 (input and output embeddings tied) |
| Attention | 8 query heads, **1 KV head** (MQA); head dim 256 (local) / **512 (global)** |
| Layer pattern | 4 sliding-window (512) : 1 global → global layers 4, 9, 14, 19, 24, 29, 34 |
| RoPE | local: base 1e4, full rotary · global: base 1e6, 25 % partial rotary |
| Attention scaling | QK-RMSNorm with learned scale; V RMS-normalised (no scale); **no 1/√d factor**; no attention softcap |
| Output | final logit softcap 30 |
| FFN | GeGLU; hidden 6144 (layers 0–14), **12288 (layers 15–34)** |
| KV sharing | layers 0–14 compute KV; **layers 15–34 own no KV**: local layers read layer 13's KV, global layers read layer 14's |
| Per-Layer Embeddings (PLE) | table [262144, 35, 256], one 256-d vector per token per layer |
| `skip_scale` | one learned scalar per layer, multiplying the whole block output (residual included) |

Block computation (from `_modules.Block.__call__`):

```
h  = x + N_post_attn( Attn( N_pre_attn(x) ) )
h  = h + N_post_ffw ( FFN ( N_pre_ffw(h)  ) )
h  = h + N_post_ple ( W_proj( gelu(W_gate h) ⊙ p_l ) )      # p_l: per-layer embedding input
x' = s_l · h                                                # s_l = skip_scale
attention logits = (γ_q · q̂) · (γ_k · k̂)                    # q̂, k̂ RMS-normalised
```

Parameter inventory (text decoder only; audio and vision towers excluded):

| Group | Params |
|---|---|
| Token embedding + PLE projections | 420.2 M |
| Layers 0–14 | 564.0 M |
| Layers 15–34 | 1318.2 M |
| PLE table (lookup only, no FLOPs) | 2348.8 M |
| **Total / compute (non-PLE)** | **4.651 B / 2.302 B** |

## 3. Phase-0 measurements that shape the experiments

Raw data: `results/phase0_probe_it_vs_pt.json` and `results/phase0_text_param_shapes_it.json`.

### 3.1 The weights are true float32

They are not bf16 values stored in f32 containers: low mantissa bits are non-zero in every tensor tested. Casting to bf16 is therefore lossy. Two rules follow:

- The baseline and all variants run with identical numerics.
- The originals are kept bit-exact: read-only `.npy` files with a SHA-256 manifest.

### 3.2 Attention temperature is one scalar per layer

`query_norm.scale` and `key_norm.scale` are constant across dimensions (std < 5e-4) and identical between PT and IT. The effective logit scale γ_q·γ_k is:

- ≈ 0.125 in local layers (= 2/√256);
- ≈ 0.062 in global layers.

Multiplying γ_q by τ is therefore an **exact, one-number-per-layer attention-temperature control**.

### 3.3 `skip_scale` is a per-layer "history weight"

It ranges from 0.018 to 0.87, with sharp dips at:

- layer 0 (0.018);
- layers 13 and 14 (0.088 and 0.029), just before the KV-shared section;
- layer 34 (0.167).

Every pre-norm is scale-invariant. So `s_l` does not change what layer l+1 sees; it sets the weight of the accumulated residual stream relative to each later post-normed contribution.

### 3.4 Layers 15–34 own no KV cache

This is confirmed by the official `create_kv_cache_sharing_patterns`. The `kv_einsum` weights of these layers are present in the checkpoint but never used (an official TODO comment notes this). Two consequences:

1. Editing `kv_einsum` or `key_norm` in layers 15–34 is a no-op, which makes it a free **negative control**.
2. Applying any of layers 15–34 again is well defined with **no extra KV cache**, because they read a fixed memory written by layers 13 and 14. This makes E2B unusually well suited to recurrent-depth experiments.

### 3.5 The IT − PT "task vector" is large and full-rank

| Matrix (sample of layers 0, 7, 14, 15, 24, 34) | cos(IT, PT) | ‖Δ‖/‖PT‖ | Directions for 90 % of Δ energy (of 1536) |
|---|---|---|---|
| `attn.q_einsum` | 0.63 – 0.84 | 0.78 – 1.06 | 720 – 887 |
| `mlp.linear` | 0.58 – 0.79 | 1.46 – 2.15 | 1062 – 1180 |

These matrices feed RMSNorms, so the norm ratios exaggerate the gap. The cosine is the scale-free measure: at cos ≈ 0.7, even the best rescaling leaves a ~70 % relative residual.

Task arithmetic and ExPO-style extrapolation assume the fine-tuned model is a *small* perturbation of its base. **This assumption does not hold for E2B.** Post-training moved it far from the base, so extrapolating along IT − PT is deprioritised.

## 4. Feasibility: what this programme can and cannot show

- **What it can show:** whether well-defined, reversible weight-space edits produce statistically measurable gains on held-out tasks, using paired comparisons against the untouched model.
- **Expected effect size:** data-free edits can only re-weight capabilities the weights already contain (sharper attention, removing spectral noise, reusing computation). They cannot add knowledge or skills. Published effects of comparable methods (LASER, layer duplication, activation steering) are small, task-dependent and often negative on other tasks.
- **"No training dataset" is not "no data":** any search over Δθ needs a fitness signal, and optimising against a dev set is learning from data, just without gradients. Disjoint held-out test sets and multiple-comparison correction are mandatory. Without them, dev-set overfitting will look like discovery.
- **Learning unfamiliar algorithms:** for a model with ~2 B compute parameters, the dominant lever is the Primnox loop (research → implement → execute tests → fix), not the weights. A weight edit should ultimately be judged by whether it improves the model *inside* that loop.
- **Hardware:** this machine is enough for Phase 0–1 and small experiments. Large searches belong on the RX 9060 XT (16 GB) desktop once a working backend is verified there; that has not been verified here.
- **Phone deployment:** edits must survive int8/int4 quantization. Scalar edits (E1, E2) survive trivially; small dense deltas may be erased by quantization noise, so every final candidate must also be tested quantized.

## 5. Three proposed experiments

All three are applied in memory at load time as `(base SHA-256, edit spec JSON)`, so the original weights are never written.

### E1 — Attention-temperature programming (focus / objective retention)

**Edit.** Set γ_q^(l) ← τ_l · γ_q^(l). Families:
- (a) global layers only, one shared τ_G;
- (b) local layers only, τ_L;
- (c) length-adaptive τ(n) = 1 + c · log(n / n₀) on global layers, where n is the number of attended keys.

**Justification.** Take one relevant key competing with n − 1 distractors, with logit gap Δ. Its attention weight is p = e^Δ / (e^Δ + n − 1), which decays like 1/n unless Δ grows like log n (Chiang & Cholak 2022; Scalable-Softmax, Nakanishi 2025). Scaling the logits by τ scales the gap, so retention is restored when τ·Δ ≳ log n. The risk is that tasks needing broad aggregation degrade; this is checked by the regression guards.

**H1.** Some τ_G ∈ (1, 1.3] improves objective retention under ≥ 2k tokens of distractors by at least the MDE on the held-out test set, without regressing guards by more than 1 point.
**Falsified if** no τ clears the MDE, or every τ that clears it regresses elsewhere.

**Cost.** Low: scalar edits and scoring-only evaluation, about 8 settings.

### E2 — Damped recurrent depth over the KV-shared layers (recurrent reasoning)

**Edit.** This is architectural and adds no parameters. Choose a block B = layers [a..b] ⊂ [15..34]. After the normal pass, apply B k more times with damping:

```
x ← x + β (B(x) − x)
```

- β = 0 is exactly the original model, so there is a continuous path from the baseline.
- β = 1 is plain repetition.
- A scale-compensated variant divides the extra iterations by ∏ s_l.

**Justification.** By §3.4 this is well defined at no KV cost. Each layer in 15–34 holds ~66 M parameters (~2.9 % of compute), so a loop over m layers adds about 2.9·m % FLOPs per token. It tests whether extra test-time depth helps multi-step problems *without training*. Prior evidence is mixed:
- recurrent depth works when the model is trained for it (Geiping et al. 2025);
- untrained repetition of middle layers mostly hurts math (Sun et al. 2024, "Transformer Layers as Painters").

**Prior:** likely ≤ 0. A clean negative result is still decisive, because it tells us whether "recurrent reasoning" requires training (and is out of scope for data-free edits).

**H2.** Some (B, k, β) improves held-out accuracy on multi-step tasks of depth ≥ 4 by at least the MDE.

**Cost.** Medium: generation-based evaluation, about 12 configurations on dev, then the best 2 on test.

### E3 — Derivative-free spectral search (low-rank / singular-value programming)

**Edit.** For selected matrix groups (FFN `linear` and `gating` in layers 15–34; `attn_vec_einsum`), decompose W = U diag(σ) Vᵀ and set W′ = U diag(σ ⊙ z(φ)) Vᵀ.

- z(φ) is a low-dimensional band schedule: multipliers for the top 1 %, 1–10 %, 10–50 % and the tail of the spectrum.
- z = 1 is the baseline; z_tail = 0 is LASER-style rank truncation.
- Per-layer `skip_scale` multipliers are added to the search space.
- Total: 16–48 search dimensions.

**Search.**
1. A LASER-style one-matrix-at-a-time truncation sweep (Sharma et al. 2023).
2. CMA-ES over φ, with fitness = dev-set log-likelihood score.
3. The final φ is evaluated once on the held-out test set.

**Justification.** LASER improved some tasks with neither data nor gradients. Transformer² (2025) showed that singular-value scaling is an expressive, low-dimensional adaptation space; it trained the scales with RL, and E3 tests whether derivative-free search over a few dimensions is enough. The measured spectra are high-rank (90 % of energy at 424–1158 of 1536 directions), so hard truncation is likely to damage the model; band scaling is the safer parameterisation.

**H3.** CMA-ES finds a φ that improves held-out accuracy by at least the MDE without regressing the guards.

**Cost.** High: about 150–300 fitness evaluations, i.e. an overnight run here. It would be faster on the GPU desktop.

### Deprioritised, with reasons

- **IT − PT extrapolation (task arithmetic / ExPO):** the evidence in §3.5 says the linear regime does not apply.
- **Hand-compiled algorithmic circuits (Tracr/RASP style):** Primnox tool execution serves exact algorithms better, and wiring compiled circuits into learned representations without training is unsolved.
- **Widening layers or adding new parameters:** a function-preserving expansion (Net2Net, zero-initialised weights) is inert until trained, and any other initialisation breaks the model. Without training, "expansion" is only useful as *reuse*, which E2 already covers.
- **Activation steering folded into the weights:** viable, but it needs small contrastive prompt sets. Candidate E4.

## 6. Evaluation protocol (to build next)

Suites are procedurally generated and seeded. Dev and test splits are disjoint by seed, and each suite has a difficulty knob for out-of-distribution generalisation.

| Suite | Measures | Scoring |
|---|---|---|
| S1 Multi-step | chained arithmetic / symbolic state tracking at depth 1–8 | exact match |
| S2 Objective retention | objective, then 0.5k / 2k / 8k tokens of distractors (conflicting pseudo-instructions, tool-output noise), then a query that needs the objective | log-likelihood of correct answer vs. lures |
| S3 Unfamiliar algorithm | rule systems defined only in the prompt (invented ciphers, rewrite systems, custom orders); short-to-long length split | exact match |
| S4 Planning | shortest path or constrained ordering on small random graphs | programmatic verifier |
| S5 Self-correction | worked solution with one planted error; identify the faulty step | multiple-choice log-likelihood |
| Anchor | GSM8K test subset (github.com/openai/grade-school-math), flagged as possibly contaminated | exact match |
| Guards | held-out text perplexity; knowledge multiple-choice sample | regression only |

**Statistics:**
- per-item paired comparisons with McNemar's exact test;
- bootstrap 95 % confidence intervals;
- Holm correction across variants;
- the MDE is estimated from baseline discordance before any variant runs;
- dev is used for selection; test is used once per final variant.

**Reversibility:**
- the original f32 arrays are read-only and covered by a SHA-256 manifest;
- every variant is an edit spec applied in memory;
- hashes are re-verified after each run.

## 7. Next steps (awaiting go-ahead)

1. Finish downloading the official E2B-it text weights (in progress) and verify the manifest.
2. Implement a functional JAX forward pass and validate it against the official Flax model. To fit in RAM, compare on a reduced vocabulary, with the target max-abs logit difference < 1e-3 in f32.
3. Build S1–S5 and the GSM8K anchor, then run the baseline (about 2–4 CPU-hours).
4. Run E1 (cheap), then E2, then E3. Report every result, including the negative ones.

## Files

- `tools/ts_inspect.py`: reads array shapes and dtypes from the remote OCDBT checkpoint.
- `tools/bf16_check.py`: checks bf16 exactness and download throughput.
- `tools/probe_scalars_delta.py`: per-layer scalar knobs and IT-vs-PT delta statistics.
- `tools/download_text_weights.py`: downloads the unmodified f32 text weights to read-only `.npy` files with a SHA-256 manifest.
- `results/`: raw Phase-0 measurements (JSON).
