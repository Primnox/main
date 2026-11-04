"""E3: derivative-free spectral programming of weight matrices.

For each matrix W (stored [in, out]) in a group, with SVD  W = U diag(s) V^T:

    W' = W + U diag((z - 1) * s) V^T

where z is piecewise-constant over spectral bands (fractions of the singular-value index):
    band 0: top 1 %   band 1: 1-10 %   band 2: 10-50 %   band 3: 50-100 % (tail)
z = 1 everywhere gives a zero update, so W' is *bit-identical* to W (no SVD reconstruction
error, which would exceed the rounding-noise floor measured in README Sec. 8).
z_tail = 0 is LASER-style rank truncation (Sharma et al. 2023).

The SVD factors are computed once per matrix and kept in host RAM; originals are reloaded
from the immutable on-disk files by `E2B.reset_edits()`.
"""
from __future__ import annotations

import jax
import jax.numpy as jnp
import numpy as np

from e2b import model as M

BANDS = (0.01, 0.10, 0.50, 1.00)

# matrix groups: name -> (layers, param key). Keys refer to the [in, out] layouts in model.py.
GROUPS = {
    "ffn_out_early": (range(0, 15), "lin"),
    "ffn_out_mid": (range(15, 25), "lin"),
    "ffn_out_late": (range(25, 35), "lin"),
    "attn_out_shared": (range(15, 35), "o"),
    "attn_out_own": (range(0, 15), "o"),
}


def band_vector(z_bands, r):
    """Expand per-band multipliers to a length-r vector over singular directions."""
    idx = np.arange(r) / r
    z = np.empty(r, np.float32)
    lo = 0.0
    for zb, hi in zip(z_bands, BANDS):
        z[(idx >= lo) & (idx < hi)] = zb
        lo = hi
    z[idx >= BANDS[-2]] = z_bands[-1]
    return z


class Spectral:
    def __init__(self, model: M.E2B, groups: list[str]):
        self.m = model
        self.groups = groups
        self.svd: dict[tuple[int, str], tuple[np.ndarray, np.ndarray, np.ndarray]] = {}

    def prepare(self, log=print):
        for g in self.groups:
            layers, key = GROUPS[g]
            for l in layers:
                W = self.m.params["layers"][l][key]
                U, s, Vt = jnp.linalg.svd(W, full_matrices=False)
                self.svd[(l, key)] = (np.asarray(U), np.asarray(s), np.asarray(Vt))
            log(f"  SVD ready for group {g} ({len(layers)} matrices of shape {tuple(W.shape)})")

    def apply(self, z: dict[str, list[float]]):
        """z: group -> 4 band multipliers. Groups not listed are left untouched."""
        self.m.reset_edits()
        for g, zb in z.items():
            if np.allclose(zb, 1.0):
                continue
            layers, key = GROUPS[g]
            for l in layers:
                U, s, Vt = self.svd[(l, key)]
                d = (band_vector(zb, len(s)) - 1.0) * s
                delta = _lowrank(jnp.asarray(U), jnp.asarray(d), jnp.asarray(Vt))
                p = dict(self.m.params["layers"][l])
                p[key] = p[key] + delta
                self.m.params["layers"][l] = p
                self.m._edited.add(l)


@jax.jit
def _lowrank(U, d, Vt):
    return (U * d[None, :]) @ Vt
