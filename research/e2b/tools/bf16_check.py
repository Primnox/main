import sys, time, numpy as np
sys.path.insert(0, sys.argv[1])
from ts_inspect import open_arr
for name in ["layer_0.attn.q_einsum.w", "layer_15.mlp.gating_einsum.w", "layer_0.skip_scale", "layer_0.attn.query_norm.scale", "embedder.per_layer_projection_norm.scale"]:
    t = time.time()
    a = open_arr(name).read().result()
    dt = time.time() - t
    u = a.view(np.uint32)
    lossless = bool(np.all((u & 0xFFFF) == 0))
    print(f"{name:45s} {str(a.shape):22s} {a.nbytes/1e6:8.1f}MB {dt:6.1f}s {a.nbytes/1e6/max(dt,1e-9):7.1f}MB/s bf16-exact={lossless} mean={a.mean():+.4f} std={a.std():.4f} absmax={np.abs(a).max():.3f}" + (f" vals={a.ravel()[:4]}" if a.size < 600 else ""))
