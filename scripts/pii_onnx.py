"""Export a token-classification model folder to ONNX and quantize it.

    python scripts/pii_onnx.py backend/models/pii-nym --out backend/models/pii-nym-onnx

Writes, in --out: model.onnx (fp32), model_int8.onnx (encoder weights 8-bit,
weight-only; head and classifier fp32; the embedding table 4-bit, or fp16 with
--emb fp16; quantize() has the measurements), the tokenizer and config. The mirror loads model_int8.onnx through
primnox2.privacy.onnx_ner, which needs onnxruntime and the tokenizer, not torch.

WHY THE EMBEDDINGS MATTER. nym is mmBERT: a 256k-token vocabulary, so the
embedding table is 256,000 x 768 = 197M of its 307M parameters (64%). Int8 on
the encoder alone barely changes the file; the table has to be quantized too,
and it is the place to go further (4-bit) because a row is only looked up,
never multiplied, so its error does not compound through the layers.

Then score it again (the red team through PII_MODEL=<out>): if leaks go up,
the quantization went too far.
"""
from __future__ import annotations

import argparse
import pathlib
import shutil


def export(src: pathlib.Path, out: pathlib.Path, opset: int = 17) -> pathlib.Path:
    import torch
    from transformers import AutoModelForTokenClassification, AutoTokenizer

    tok = AutoTokenizer.from_pretrained(src)
    model = AutoModelForTokenClassification.from_pretrained(src, dtype=torch.float32,
                                                            attn_implementation="eager")
    model.eval()
    enc = tok(["call Srikanth on 98765 43210", "hi"], padding=True, return_tensors="pt")
    path = out / "model.onnx"

    class Wrap(torch.nn.Module):
        def __init__(self, m):
            super().__init__()
            self.m = m

        def forward(self, input_ids, attention_mask):
            return self.m(input_ids=input_ids, attention_mask=attention_mask).logits

    with torch.no_grad():
        torch.onnx.export(Wrap(model), (enc["input_ids"], enc["attention_mask"]), str(path),
                          input_names=["input_ids", "attention_mask"], output_names=["logits"],
                          dynamic_axes={"input_ids": {0: "batch", 1: "seq"},
                                        "attention_mask": {0: "batch", 1: "seq"},
                                        "logits": {0: "batch", 1: "seq"}},
                          opset_version=opset, dynamo=False)
    tok.save_pretrained(out)
    model.config.save_pretrained(out)
    return path


def _head_nodes(model) -> list[str]:
    """MatMuls after the last encoder layer (ModernBERT's prediction head and the
    classifier) stay fp32: the decision is made there, and they are tiny."""
    names = [n.name for n in model.graph.node if n.op_type in ("MatMul", "Gemm")]
    return [n for n in names if "/head/" in n or "classifier" in n]


def _embeddings_fp16(model) -> None:
    """Store the embedding table fp16 and cast each looked-up row back to fp32."""
    import numpy as np
    import onnx
    from onnx import helper, numpy_helper

    inits = {i.name: i for i in model.graph.initializer}
    casts = []
    for node in model.graph.node:
        if node.op_type == "Gather" and node.input[0] in inits:
            arr = numpy_helper.to_array(inits[node.input[0]])
            if arr.dtype == np.float32 and arr.ndim == 2 and arr.shape[0] > 10000:
                inits[node.input[0]].CopyFrom(numpy_helper.from_array(arr.astype(np.float16), node.input[0]))
                out = node.output[0]
                node.output[0] = out + "_fp16"
                casts.append((node, helper.make_node("Cast", [out + "_fp16"], [out],
                                                     to=onnx.TensorProto.FLOAT, name=node.name + "_to_fp32")))
    for node, cast in casts:
        model.graph.node.insert(list(model.graph.node).index(node) + 1, cast)


def quantize(fp32: pathlib.Path, out: pathlib.Path, emb: str = "int4") -> pathlib.Path:
    """WEIGHT-ONLY quantization: weights stored 8-bit in blocks of 32, activations
    stay fp32 (MatMulNBits). Measured on the round-1 model, red team, 633 values:

        fp32                                   66 leaked   1231 MB
        dynamic int8, embeddings int8          76          309 MB
        dynamic int8, head fp32, emb fp16      72          508 MB
        weight-only 8-bit, emb fp16            66 (identical)  521 MB
        weight-only 8-bit, emb 4-bit           66 (4 fixed, 4 new)  250 MB

    Dynamic int8 also quantizes every activation per tensor at run time, and
    that, not the weights, is what cost the leaks."""
    import onnx
    from onnxruntime.quantization.matmul_nbits_quantizer import MatMulNBitsQuantizer

    model = onnx.load(str(fp32))
    q = MatMulNBitsQuantizer(model, bits=8, block_size=32, is_symmetric=True,
                             nodes_to_exclude=_head_nodes(model), op_types_to_quantize=("MatMul",))
    q.process()
    model = q.model.model
    if emb == "int4":     # ORT quantizes a Gather (the embedding lookup) only to 4 bits
        q = MatMulNBitsQuantizer(model, bits=4, block_size=32, is_symmetric=True,
                                 op_types_to_quantize=("Gather",), quant_axes=(("Gather", 1),))
        q.process()
        model = q.model.model
    elif emb == "fp16":
        _embeddings_fp16(model)
    target = out / "model_int8.onnx"
    onnx.save(model, str(target))
    return target


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out", required=True)
    ap.add_argument("--emb", choices=["int4", "fp16", "fp32"], default="int4",
                    help="embedding table precision (see quantize())")
    ap.add_argument("--skip-export", action="store_true", help="reuse --out/model.onnx")
    args = ap.parse_args()
    src, out = pathlib.Path(args.src), pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    fp32 = out / "model.onnx" if args.skip_export else export(src, out)
    q = quantize(fp32, out, args.emb)
    for f in (fp32, q):
        print(f"{f.name}: {f.stat().st_size / 1e6:.0f} MB")
    if (src / "training.json").exists():
        shutil.copy2(src / "training.json", out / "training.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
