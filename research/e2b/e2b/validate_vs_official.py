"""Validate e2b.model against Google's official Flax Gemma4_E2B module.

Two processes (RAM is too small for both models at once):
  python validate_vs_official.py official <weights_dir> <out.npz>
  python validate_vs_official.py mine     <weights_dir> <out.npz> <official.npz>

The official model runs on a *reduced vocabulary*: the embedding and PLE tables
are sliced to the token ids that appear in the test inputs (ids remapped).
Embedding lookups are unaffected and the tied output projection then yields
exactly the subset of full-vocab logits for those ids, so the comparison is exact
up to floating-point reassociation.
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def test_sequences():
    import sentencepiece as spm
    tok = spm.SentencePieceProcessor(model_file=os.environ["GEMMA4_TOKENIZER"])
    a = ("<|turn>user\nA farmer has 17 sheep. All but 9 run away. How many are left? "
         "Think step by step.<turn|>\n<|turn>model\n")
    b = ("<|turn>user\nExplain why the sum of two odd numbers is even.<turn|>\n<|turn>model\n"
         "Let the numbers be 2a+1 and 2b+1. Their sum is 2a+2b+2 = 2(a+b+1), which is even.")
    # long sequence (> sliding window 512) to exercise local-attention masking
    c = " ".join(f"Item {i}: the value of key k{i} is {(i * 37) % 101}." for i in range(70))
    c = "<|turn>user\n" + c + " What is the value of key k3?<turn|>\n<|turn>model\n"
    seqs = [[2] + tok.encode(s) for s in (a, b, c)]
    return seqs


def run_official(wdir, out):
    import jax.numpy as jnp
    from gemma import gm
    seqs = test_sequences()
    ids = sorted({t for s in seqs for t in s} | {0})  # keep PAD=0 at index 0
    remap = {t: i for i, t in enumerate(ids)}
    T = max(len(s) for s in seqs)
    toks = np.zeros((len(seqs), T), np.int32)
    for i, s in enumerate(seqs):
        toks[i, :len(s)] = [remap[t] for t in s]
    ld = lambda n: np.load(os.path.join(wdir, n + ".npy"), mmap_mode="r")
    params = {"embedder": {
        "input_embedding": jnp.asarray(ld("embedder.input_embedding")[ids]),
        "per_layer_embeddings": jnp.asarray(ld("embedder.per_layer_embeddings")[ids]),
        "per_layer_model_projection": {"w": jnp.asarray(ld("embedder.per_layer_model_projection.w"))},
        "per_layer_projection_norm": {"scale": jnp.asarray(ld("embedder.per_layer_projection_norm.scale"))},
    }, "final_norm": {"scale": jnp.asarray(ld("final_norm.scale"))}}
    for f in sorted(os.listdir(wdir)):
        if not f.startswith("layer_"):
            continue
        keys = f[:-4].split(".")
        d = params
        for k in keys[:-1]:
            d = d.setdefault(k, {})
        d[keys[-1]] = jnp.asarray(ld(f[:-4]))
    import dataclasses
    # Only the vocabulary size changes (Flax checks param shapes against the config);
    # every other part of the official computation is untouched.
    cfg = dataclasses.replace(gm.nn.Gemma4_E2B.config, num_embed=len(ids))
    model = gm.nn.Gemma4_E2B(config=cfg)  # text_only=True by default
    o = model.apply({"params": params}, toks, return_last_only=False)
    np.savez(out, logits=np.asarray(o.logits), ids=np.array(ids), lens=np.array([len(s) for s in seqs]),
             toks=toks)
    print("official logits", o.logits.shape)


def run_mine(wdir, out, official_npz):
    import jax.numpy as jnp
    from e2b import model as M
    ref = np.load(official_npz)
    ids, lens = ref["ids"], ref["lens"]
    seqs = test_sequences()
    m = M.E2B(wdir)
    B, T = len(seqs), m._bucket(max(lens))
    toks = np.zeros((B, T), np.int32)
    valid = np.zeros((B, T), bool)
    for i, s in enumerate(seqs):
        toks[i, :len(s)] = s
        valid[i, :len(s)] = True
    pos = np.maximum(np.cumsum(valid, 1) - 1, 0).astype(np.int32)
    h, _ = m._run(toks, pos, m._new_cache(B, T), valid, pos, 0)
    # logits are column-wise dot products, so computing only the subset columns is exact
    sub = {"emb": m.params["emb"][jnp.asarray(ids)]}
    mine = np.asarray(M.logits_from_hidden(sub, h))
    worst, all_pos, agree_all = 0.0, [], True
    for i, L in enumerate(lens):
        d = np.abs(mine[i, :L] - ref["logits"][i, :L])
        worst = max(worst, float(d.max()))
        all_pos.append(d.max(-1))
        agree = np.mean(np.argmax(mine[i, :L], -1) == np.argmax(ref["logits"][i, :L], -1))
        agree_all &= bool(agree == 1.0)
        print(f"seq {i} len {L}: max|dlogit| = {d.max():.2e}, mean = {d.mean():.2e}, "
              f"subset-argmax agreement = {agree:.4f}")
    p99 = float(np.percentile(np.concatenate(all_pos), 99))
    print(f"99th percentile of per-position max|dlogit| = {p99:.2e}")
    # cached decoding must reproduce the no-cache forward pass (sequence 2, last 8 tokens)
    s = seqs[2]
    L = len(s)
    S = m._bucket(L)
    cache = m._new_cache(1, S)
    v = np.zeros((1, S), bool)
    v[0, :L - 8] = True
    kp = np.zeros((1, S), np.int32)
    kp[0, :L] = np.arange(L)
    hp, cache = m._run(np.array([s[:L - 8]], np.int32), kp[:, :L - 8], cache, v, kp, 0)
    dec = []
    for j in range(L - 8, L):
        v[0, j] = True
        hj, cache = m._run(np.array([[s[j]]], np.int32), kp[:, j:j + 1], cache, v, kp, j)
        dec.append(np.asarray(hj[0, 0]))
    dh = np.abs(np.stack(dec) - np.asarray(h[2, L - 8:L])).max()
    print(f"cached-decode vs full-forward hidden max|d| = {dh:.2e}")
    np.savez(out, mine=mine, worst=worst, cache_diff=dh, p99=p99)
    # Criterion justified by the rounding-noise test (README Sec. 8): a 1e-7 relative
    # perturbation of the model's own weights moves the same few ill-conditioned positions by
    # up to ~5e-2, so the max alone is not a meaningful bug detector.
    ok = agree_all and p99 < 1e-3 and dh < 1e-3
    print("VALIDATION", "PASSED" if ok else "FAILED",
          f"(argmax agreement {agree_all}, p99 {p99:.2e}, worst {worst:.2e}, cache {dh:.2e})")


if __name__ == "__main__":
    mode = sys.argv[1]
    if mode == "official":
        run_official(sys.argv[2], sys.argv[3])
    else:
        run_mine(sys.argv[2], sys.argv[3], sys.argv[4])
