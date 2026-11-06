"""Functional JAX implementation of the Gemma 4 E2B text decoder.

Mirrors google-deepmind/gemma `gemma/gm/nn/gemma4` (class `Gemma4_E2B`) for
text-only inference, operation by operation, so that it can be validated
against the official Flax module (see `validate_vs_official.py`).

Edit hooks (all identity by default, so the default model == original model):
  * `tau[l]`        multiplies layer l's query-norm scale  -> attention temperature (E1)
  * `skip_mult[l]`  multiplies layer l's skip_scale
  * `tau_len[l]`    length-adaptive temperature c: query scaled by 1 + c*log(max(1, n/512))
  * `loop`          static (start, end, extra_iters, beta) damped recurrence over
                    KV-shared layers start..end (both >= 15)                (E2)
Weight edits (E3) are applied by replacing arrays in the in-memory param tree;
the original files on disk are read-only and never written.
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
from dataclasses import dataclass

import jax
import jax.numpy as jnp
import numpy as np

if os.environ.get("E2B_JAX_CACHE"):
    jax.config.update("jax_compilation_cache_dir", os.environ["E2B_JAX_CACHE"])
    jax.config.update("jax_persistent_cache_min_compile_time_secs", 1.0)

NUM_LAYERS = 35
D_MODEL = 1536
N_HEADS = 8
PLE_DIM = 256
VOCAB = 262144
WINDOW = 512
SOFTCAP = 30.0
K_MASK = -2.3819763e38
FIRST_SHARED = 15  # layers >= 15 reuse KV from layer 13 (local) / 14 (global)
Q_CHUNK = 1024  # attention query chunk for long sequences (memory only; same math)
LOGPROB_ROWS = 256  # rows per full-vocab logit block when scoring many target tokens
BOS, EOS, START_TURN, END_TURN = 2, 1, 105, 106


def is_global(layer: int) -> bool:
    return layer % 5 == 4


KV_SRC = [l if l < FIRST_SHARED else (14 if is_global(l) else 13) for l in range(NUM_LAYERS)]


@dataclass(frozen=True)
class Loop:
    """Damped recurrence: after layer `end`, re-apply layers start..end `iters`
    more times with x <- x + beta * (block(x) - x). beta=0 == original model."""
    start: int
    end: int
    iters: int
    beta: float
    scale_comp: bool = False  # divide extra passes by prod(skip_scale) of the block

    def __post_init__(self):
        assert FIRST_SHARED <= self.start <= self.end < NUM_LAYERS


# ----------------------------------------------------------------------------- ops
def rms(x, scale=None):
    var = jnp.mean(jnp.square(x), axis=-1, keepdims=True)
    y = x * jax.lax.rsqrt(var + 1e-06)
    if scale is not None:
        y = y * jnp.expand_dims(scale, axis=tuple(range(x.ndim - 1)))
    return y


def rope(x, positions, base, proportion):
    """x: [B,T,N,H]; positions: [B,T]. Identical to gemma.gm.math.apply_rope."""
    head_dim = x.shape[-1]
    rope_angles = int(proportion * head_dim // 2)
    nope_angles = head_dim // 2 - rope_angles
    freq_exponents = (2.0 / head_dim) * jnp.arange(0, rope_angles, dtype=jnp.float32)
    timescale = jnp.pad(base ** freq_exponents, (0, nope_angles), mode="constant",
                        constant_values=(0, jnp.inf))
    sinusoid = positions[..., jnp.newaxis] / timescale[jnp.newaxis, jnp.newaxis, :]
    sinusoid = sinusoid[..., jnp.newaxis, :]
    sin, cos = jnp.sin(sinusoid), jnp.cos(sinusoid)
    a, b = jnp.split(x, 2, axis=-1)
    return jnp.concatenate([a * cos - b * sin, b * cos + a * sin], axis=-1).astype(x.dtype)


def gelu(x):
    return jax.nn.gelu(x, approximate=True)  # flax.linen.gelu default


# ----------------------------------------------------------------------------- model
def embed(params, tokens, ple_rows):
    """tokens [B,T] int32, ple_rows [B,T,35,256] (host-gathered PLE table rows)."""
    x = params["emb"][tokens] * jnp.sqrt(jnp.float32(D_MODEL))
    w = params["plmp"] * (float(D_MODEL) ** -0.5)  # [D, 35*256]
    xp = (x @ w).reshape(x.shape[:-1] + (NUM_LAYERS, PLE_DIM))
    xp = rms(xp, params["plpn"])
    y = ple_rows * jnp.sqrt(jnp.float32(PLE_DIM))
    ple = (xp + y) * jax.lax.rsqrt(jnp.float32(2.0))
    return x, ple


def block(p, l, x, positions, ple_l, mask, cache, write_idx, tau_l, skip_mult_l, tau_len_l=0.0, kv_override=None,
          probe_w=None, probes=None):
    """One decoder layer. Weights are pre-laid-out as [in, out] matrices (see
    `layout_layer`) so every projection is a plain matmul and XLA inserts no weight
    transposes. cache: dict layer->(k,v) [B,S,H] for layers < 15.
    mask: [B,T,S] bool (already includes sliding window for local layers)."""
    B, T, _ = x.shape
    H = 512 if is_global(l) else 256
    xn = rms(x, p["pre_attention_norm"])
    base, prop = (1_000_000, 0.25) if is_global(l) else (10_000, 1.0)
    q = (xn @ p["q"]).reshape(B, T, N_HEADS, H)
    q = rms(q, p["query_norm"] * tau_l)
    # length-adaptive temperature (E1c): 1 + c*log(max(1, n/512)), n = #keys a query can see.
    # c = 0 gives a factor of exactly 1.0, i.e. the original model.
    n_keys = (positions + 1).astype(jnp.float32)
    lenfac = 1.0 + tau_len_l * jnp.log(jnp.maximum(1.0, n_keys / WINDOW))
    q = q * lenfac[:, :, None, None]
    q = rope(q, positions, base, prop)
    if l < FIRST_SHARED:
        kv = xn @ p["kv"]  # [B,T,2H]
        k = rms(kv[..., :H], p["key_norm"])
        v = rms(kv[..., H:])
        k = rope(k[:, :, None, :], positions, base, prop)[:, :, 0]  # single KV head
        ck, cv = cache[l]
        ck = jax.lax.dynamic_update_slice_in_dim(ck, k, write_idx, axis=1)
        cv = jax.lax.dynamic_update_slice_in_dim(cv, v, write_idx, axis=1)
        cache = {**cache, l: (ck, cv)}
        kk, vv = ck, cv
    else:
        kk, vv = cache[KV_SRC[l]] if kv_override is None else kv_override
    def attend(qc, mc):
        lg = jnp.einsum("btnh,bsh->btns", qc, kk)
        lg = jnp.where(mc[:, :, None, :], lg, K_MASK)
        return jnp.einsum("btns,bsh->btnh", jax.nn.softmax(lg, axis=-1), vv)

    if T > 2 * Q_CHUNK:  # row-wise softmax => query chunking is mathematically identical
        enc = jnp.concatenate([attend(q[:, c:c + Q_CHUNK], mask[:, c:c + Q_CHUNK])
                               for c in range(0, T, Q_CHUNK)], axis=1)
    else:
        enc = attend(q, mask)
    enc = enc.reshape(B, T, N_HEADS * H)
    attn = rms(enc @ p["o"], p["post_attention_norm"])
    h = attn + x
    f = rms(h, p["pre_ffw_norm"])
    g = f @ p["gate"]  # [B,T,2F]
    F = g.shape[-1] // 2
    f = gelu(g[..., :F]) * g[..., F:]  # FFN hidden activations ("neurons") [B,T,F]
    if probe_w is not None:  # per-region sums of activation and squared activation
        probes[l] = (jnp.einsum("btr,btf->rf", probe_w, f), jnp.einsum("btr,btf->rf", probe_w, f * f))
    f = rms(f @ p["lin"], p["post_ffw_norm"])
    h = f + h
    m = gelu(h @ p["plg"]) * ple_l
    m = rms(m @ p["plp"], p["post_per_layer_input_norm"])
    h = h + m
    return h * (p["skip_scale"] * skip_mult_l), cache


def layout_layer(raw):
    """Official checkpoint layouts -> [in, out] matmul layouts (pure re-arrangement,
    no arithmetic): q [N,D,H]->[D,N*H]; kv [2,1,D,H]->[D,2H]; o [N,H,D]->[N*H,D];
    gate [2,F,D]->[D,2F]; lin [F,D], plg [D,P], plp [P,D] unchanged."""
    xp = np if isinstance(raw["q"], np.ndarray) else jnp
    p = dict(raw)
    N, Dm, H = raw["q"].shape
    p["q"] = xp.ascontiguousarray(raw["q"].transpose(1, 0, 2).reshape(Dm, N * H)) if xp is np else raw["q"].transpose(1, 0, 2).reshape(Dm, N * H)
    p["o"] = raw["o"].reshape(N * H, Dm)
    two, F, _ = raw["gate"].shape
    g = raw["gate"].transpose(2, 0, 1).reshape(Dm, two * F)
    p["gate"] = xp.ascontiguousarray(g) if xp is np else g
    if "kv" in raw:
        kv = raw["kv"][:, 0].transpose(1, 0, 2).reshape(Dm, 2 * H)
        p["kv"] = xp.ascontiguousarray(kv) if xp is np else kv
    return p


def make_masks(q_slots, positions, kv_valid, kv_positions):
    """q_slots [T] cache slot index of each query, positions [B,T], kv_valid [B,S],
    kv_positions [B,S] -> (global_mask, local_mask) [B,T,S]."""
    S = kv_valid.shape[1]
    causal = jnp.arange(S)[None, None, :] <= q_slots[None, :, None]
    full = causal & kv_valid[:, None, :]
    kp = kv_positions[:, None, :]
    qp = positions[:, :, None]
    sliding = (kp > qp - WINDOW) & (kp < qp + WINDOW)
    return full, full & sliding


@functools.partial(jax.jit, static_argnames=("loop",), donate_argnames=("cache",))
def forward(params, tokens, positions, ple_rows, cache, kv_valid, kv_positions, write_idx,
            tau, skip_mult, tau_len, loop: Loop | None = None, probe_w=None):
    """Runs all 35 layers on `tokens` [B,T] written at cache slots write_idx..write_idx+T-1.
    Returns final-normed hidden states [B,T,D] and the updated cache."""
    T = tokens.shape[1]
    q_slots = write_idx + jnp.arange(T)
    gmask, lmask = make_masks(q_slots, positions, kv_valid, kv_positions)
    x, ple = embed(params, tokens, ple_rows)
    layers = params["layers"]
    probes = {}
    for l in range(NUM_LAYERS):
        mask = gmask if is_global(l) else lmask
        x, cache = block(layers[l], l, x, positions, ple[:, :, l], mask, cache, write_idx,
                         tau[l], skip_mult[l], tau_len[l], probe_w=probe_w, probes=probes)
        if loop is not None and l == loop.end:
            comp = 1.0
            if loop.scale_comp:
                for j in range(loop.start, loop.end + 1):
                    comp = comp * layers[j]["skip_scale"] * skip_mult[j]
            for _ in range(loop.iters):
                x_in = x
                y = x
                for j in range(loop.start, loop.end + 1):
                    m = gmask if is_global(j) else lmask
                    y, cache = block(layers[j], j, y, positions, ple[:, :, j], m, cache, write_idx,
                                     tau[j], skip_mult[j], tau_len[j])
                if loop.scale_comp:
                    y = y / comp
                x = x_in + loop.beta * (y - x_in)
    if probe_w is not None:
        return rms(x, params["final_norm"]), cache, probes
    return rms(x, params["final_norm"]), cache


VOCAB_CHUNK = 32768  # project onto the 262k vocabulary in slices: keeps each GEMM (and XLA's autotuning copies) small


@jax.jit
def logits_from_hidden(params, h):
    emb = params["emb"]
    lg = jnp.concatenate([jnp.einsum("...d,vd->...v", h, emb[i:i + VOCAB_CHUNK])
                          for i in range(0, emb.shape[0], VOCAB_CHUNK)], axis=-1)
    return jnp.tanh(lg / SOFTCAP) * SOFTCAP


# ----------------------------------------------------------------------------- weights
def sha256_file(path, chunk=1 << 24):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(chunk), b""):
            h.update(b)
    return h.hexdigest()


class E2B:
    """Holds the original weights (read-only on disk) and runs the model."""

    def __init__(self, weight_dir: str, verify: bool = False):
        self.dir = weight_dir
        self.manifest = json.load(open(os.path.join(weight_dir, "MANIFEST.json")))
        if verify:
            self.verify_originals()
        ld = self._load
        self.ple = ld("embedder.per_layer_embeddings")  # stays a host memmap [V,35,256]
        params = {
            "emb": jnp.asarray(ld("embedder.input_embedding")),
            "plmp": jnp.asarray(np.ascontiguousarray(ld("embedder.per_layer_model_projection.w")).reshape(D_MODEL, -1)),
            "plpn": jnp.asarray(ld("embedder.per_layer_projection_norm.scale")),
            "final_norm": jnp.asarray(ld("final_norm.scale")),
            "layers": [self._load_layer(l) for l in range(NUM_LAYERS)],
        }
        self.params = params
        self.tau = jnp.ones((NUM_LAYERS,), jnp.float32)
        self.skip_mult = jnp.ones((NUM_LAYERS,), jnp.float32)
        self.tau_len = jnp.zeros((NUM_LAYERS,), jnp.float32)
        self.loop: Loop | None = None
        self._edited: set[int] = set()  # layers whose weight arrays were replaced in memory

    def _load(self, name):
        return np.load(os.path.join(self.dir, name + ".npy"), mmap_mode="r", allow_pickle=False)

    def _load_layer(self, l):
        g = lambda k: np.asarray(self._load(f"layer_{l}.{k}"))
        p = {
            "q": g("attn.q_einsum.w"), "query_norm": g("attn.query_norm.scale"),
            "o": g("attn.attn_vec_einsum.w"),
            "gate": g("mlp.gating_einsum.w"), "lin": g("mlp.linear.w"),
            "plg": g("per_layer_input_gate.w"), "plp": g("per_layer_projection.w"),
            "pre_attention_norm": g("pre_attention_norm.scale"),
            "post_attention_norm": g("post_attention_norm.scale"),
            "pre_ffw_norm": g("pre_ffw_norm.scale"), "post_ffw_norm": g("post_ffw_norm.scale"),
            "post_per_layer_input_norm": g("post_per_layer_input_norm.scale"),
            "skip_scale": g("skip_scale"),
        }
        if l < FIRST_SHARED:  # kv_einsum of layers 15-34 is never used by the official model
            p["kv"] = g("attn.kv_einsum.w")
            p["key_norm"] = g("attn.key_norm.scale")
        return {k: jnp.asarray(v) for k, v in layout_layer(p).items()}

    def verify_originals(self):
        """Originals must be immutable (chattr +i: even root cannot open them for
        writing) and bit-identical to the SHA-256 manifest written at download time."""
        bad = []
        require_immutable = os.environ.get("E2B_REQUIRE_IMMUTABLE", "1") == "1"
        for n, m in self.manifest["arrays"].items():
            p = os.path.join(self.dir, n + ".npy")
            if require_immutable:
                try:
                    os.close(os.open(p, os.O_WRONLY))
                    bad.append(f"{n}: not immutable")
                except PermissionError:
                    pass
            if sha256_file(p) != m["sha256"]:
                bad.append(f"{n}: hash mismatch")
        if bad:
            raise RuntimeError("original weights compromised: " + "; ".join(bad[:5]))
        return True

    def reset_edits(self):
        """Restore every in-memory edit to the original model."""
        self.tau = jnp.ones((NUM_LAYERS,), jnp.float32)
        self.skip_mult = jnp.ones((NUM_LAYERS,), jnp.float32)
        self.tau_len = jnp.zeros((NUM_LAYERS,), jnp.float32)
        self.loop = None
        for l in sorted(self._edited):  # reload originals from the immutable files
            self.params["layers"][l] = self._load_layer(l)
        self._edited = set()

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _new_cache(B, S):
        return {l: (jnp.zeros((B, S, 512 if is_global(l) else 256), jnp.float32),
                    jnp.zeros((B, S, 512 if is_global(l) else 256), jnp.float32))
                for l in range(FIRST_SHARED)}

    def _ple_rows(self, tokens_np):
        return np.asarray(self.ple[tokens_np.reshape(-1)], dtype=np.float32).reshape(
            tokens_np.shape + (NUM_LAYERS, PLE_DIM))

    @staticmethod
    def _bucket(n, m=64):
        return max(m, ((n + m - 1) // m) * m)

    def _run(self, tokens, positions, cache, kv_valid, kv_positions, write_idx):
        return forward(self.params, jnp.asarray(tokens), jnp.asarray(positions),
                       jnp.asarray(self._ple_rows(tokens)), cache, jnp.asarray(kv_valid),
                       jnp.asarray(kv_positions), jnp.int32(write_idx), self.tau, self.skip_mult,
                       self.tau_len, loop=self.loop)

    # ------------------------------------------------------------------ scoring
    def score(self, seqs: list[list[int]], targets: list[list[int]], pad_batch=None, pad_len=None) -> np.ndarray:
        """seqs[i]: full token list; targets[i]: indices t such that log p(seq[t] | seq[:t])
        is summed. Right-padded, causal => padding never affects real tokens.
        Returns array [len(seqs)] of summed log-probs."""
        B0 = len(seqs)
        B = max(pad_batch or B0, B0)
        T = max(pad_len or self._bucket(max(len(s) for s in seqs)), max(len(s) for s in seqs))
        seqs = list(seqs) + [[BOS]] * (B - B0)
        targets = list(targets) + [[]] * (B - B0)
        toks = np.zeros((B, T), np.int32)
        valid = np.zeros((B, T), bool)
        for i, s in enumerate(seqs):
            toks[i, :len(s)] = s
            valid[i, :len(s)] = True
        pos = np.maximum(np.cumsum(valid, axis=1) - 1, 0).astype(np.int32)
        cache = self._new_cache(B, T)
        h, _ = self._run(toks, pos, cache, valid, pos, 0)
        # gather hidden states at positions t-1 predicting token t
        maxk = max(max(len(t) for t in targets), 1)
        idx = np.zeros((B, maxk), np.int32)
        tgt = np.zeros((B, maxk), np.int32)
        msk = np.zeros((B, maxk), np.float32)
        for i, ts in enumerate(targets):
            for j, t in enumerate(ts):
                idx[i, j] = t - 1
                tgt[i, j] = seqs[i][t]
                msk[i, j] = 1.0
        hs = jnp.take_along_axis(h, jnp.asarray(idx)[..., None], axis=1).reshape(B * maxk, D_MODEL)
        tg = jnp.asarray(tgt).reshape(-1)
        n = hs.shape[0]
        pad = (-n) % LOGPROB_ROWS
        hs = jnp.pad(hs, ((0, pad), (0, 0)))
        tg = jnp.pad(tg, (0, pad))
        lp = jnp.concatenate([_logprob(self.params, hs[i:i + LOGPROB_ROWS], tg[i:i + LOGPROB_ROWS])
                              for i in range(0, n + pad, LOGPROB_ROWS)])[:n].reshape(B, maxk)
        return np.asarray(jnp.sum(lp * jnp.asarray(msk), axis=1))[:B0]

    def probe_ffn(self, seq, region_w):
        """Teacher-forced pass over one sequence; region_w [T, R] weights. Returns per layer
        (sum f, sum f^2) over each region, as numpy arrays [R, F_l]."""
        T = self._bucket(len(seq))
        toks = np.zeros((1, T), np.int32)
        toks[0, :len(seq)] = seq
        valid = np.zeros((1, T), bool)
        valid[0, :len(seq)] = True
        pos = np.maximum(np.cumsum(valid, 1) - 1, 0).astype(np.int32)
        w = np.zeros((1, T, region_w.shape[1]), np.float32)
        w[0, :len(seq)] = region_w
        _, _, pr = forward(self.params, jnp.asarray(toks), jnp.asarray(pos), jnp.asarray(self._ple_rows(toks)),
                           self._new_cache(1, T), jnp.asarray(valid), jnp.asarray(pos), jnp.int32(0), self.tau,
                           self.skip_mult, self.tau_len, loop=self.loop, probe_w=jnp.asarray(w))
        return {l: (np.asarray(a), np.asarray(b)) for l, (a, b) in pr.items()}

    def edit_neurons(self, edits):
        """edits: list of {"layer": l, "neuron": n, "factor": f}. Multiplies neuron n's output
        weights (row n of the [F, D] FFN output matrix) by f: 0 = ablate, -1 = invert sign.
        In memory only; reset_edits() reloads the originals."""
        by = {}
        for e in edits:
            by.setdefault(int(e["layer"]), []).append(e)
        for l, es in by.items():
            p = dict(self.params["layers"][l])
            lin = p["lin"]
            for e in es:
                lin = lin.at[int(e["neuron"])].multiply(float(e["factor"]))
            p["lin"] = lin
            self.params["layers"][l] = p
            self._edited.add(l)

    def last_logprobs(self, seqs, option_ids, pad_batch=None, pad_len=None):
        """Full-vocab log-probs of the next token after each sequence, gathered at
        option_ids[i]. Batch/length are padded to fixed buckets to limit recompiles."""
        B0 = len(seqs)
        B = max(pad_batch or B0, B0)
        T = max(pad_len or self._bucket(max(len(s) for s in seqs)), max(len(s) for s in seqs))
        toks = np.zeros((B, T), np.int32)
        valid = np.zeros((B, T), bool)
        for i in range(B):
            s = seqs[i] if i < B0 else [BOS]
            toks[i, :len(s)] = s
            valid[i, :len(s)] = True
        pos = np.maximum(np.cumsum(valid, axis=1) - 1, 0).astype(np.int32)
        h, _ = self._run(toks, pos, self._new_cache(B, T), valid, pos, 0)
        last = np.array([len(s) - 1 for s in seqs] + [0] * (B - B0), np.int32)
        # Gather the last positions OUTSIDE jit: inside one jit XLA moved the gather after the
        # vocab matmul and computed [B, T, 262144] logits (4.6 GB at T=4.6k) before selecting.
        hl = h[jnp.arange(B), jnp.asarray(last)]
        lp = np.asarray(_vocab_logprobs(self.params, hl))
        return [lp[i, option_ids[i]] for i in range(B0)]

    # ------------------------------------------------------------------ generation
    def generate(self, prompts: list[list[int]], max_new: int = 256,
                 stop_ids=(EOS, END_TURN)) -> list[list[int]]:
        """Greedy decoding, batched, left-padded prompts."""
        B = len(prompts)
        Lp = self._bucket(max(len(p) for p in prompts))
        S = self._bucket(Lp + max_new)
        toks = np.zeros((B, Lp), np.int32)
        valid = np.zeros((B, S), bool)
        for i, p in enumerate(prompts):
            toks[i, Lp - len(p):] = p
            valid[i, Lp - len(p):Lp] = True
        kv_pos = np.zeros((B, S), np.int32)
        kv_pos[:, :Lp] = np.maximum(np.cumsum(valid[:, :Lp], axis=1) - 1, 0)
        cache = self._new_cache(B, S)
        h, cache = self._run(toks, kv_pos[:, :Lp], cache, valid, kv_pos, 0)
        nxt = np.asarray(_argmax_next(self.params, h[:, -1]))
        last_pos = kv_pos[:, Lp - 1].copy()
        out = [[] for _ in range(B)]
        done = np.zeros(B, bool)
        for step in range(max_new):
            for i in range(B):
                if not done[i]:
                    out[i].append(int(nxt[i]))
                    if nxt[i] in stop_ids:
                        done[i] = True
            if done.all() or step == max_new - 1:
                break
            slot = Lp + step
            last_pos = last_pos + 1
            valid[:, slot] = True
            kv_pos[:, slot] = last_pos
            h, cache = self._run(nxt[:, None].astype(np.int32), last_pos[:, None].astype(np.int32),
                                 cache, valid, kv_pos, slot)
            nxt = np.asarray(_argmax_next(self.params, h[:, -1]))
        return out


@jax.jit
def _vocab_logprobs(params, hl):
    """hl: [B, D] final hidden states -> [B, V] log-probabilities."""
    return jax.nn.log_softmax(logits_from_hidden(params, hl), axis=-1)


@jax.jit
def _logprob(params, hs, tgt):
    lg = logits_from_hidden(params, hs)
    return jnp.take_along_axis(jax.nn.log_softmax(lg, axis=-1), tgt[..., None], axis=-1)[..., 0]


@jax.jit
def _argmax_next(params, h_last):
    return jnp.argmax(logits_from_hidden(params, h_last), axis=-1)
