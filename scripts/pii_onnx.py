"""Export a token-classification model folder to ONNX and quantize it.

    python scripts/pii_onnx.py backend/models/pii-nym --out backend/models/pii-nym-onnx

Writes, in --out: model.onnx (fp32), model_int8.onnx (every MatMul int8,
per channel; the embedding table int8 or, with --emb4, 4-bit blocks), the
tokenizer and config. The mirror loads model_int8.onnx through
primnox2.privacy.onnx_ner, which needs onnxruntime and the tokenizer, not torch.

WHY THE EMBEDDINGS MATTER. nym is mmBERT: a 256k-token vocabulary, so the
embedding table is 256,000 x 768 = 197M of its 307M parameters (64%). Int8 on
the encoder alone barely changes the file; the table has to be quantized too,
and it is the place to go further (--emb4) because a row is only looked up,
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


def quantize(fp32: pathlib.Path, out: pathlib.Path, emb4: bool) -> pathlib.Path:
    from onnxruntime.quantization import QuantType, quantize_dynamic

    target = out / "model_int8.onnx"
    ops = ["MatMul"] if emb4 else ["MatMul", "Gather"]
    quantize_dynamic(str(fp32), str(target), op_types_to_quantize=ops,
                     per_channel=True, weight_type=QuantType.QInt8)
    if emb4:
        import onnx
        from onnxruntime.quantization.matmul_nbits_quantizer import MatMulNBitsQuantizer
        q = MatMulNBitsQuantizer(onnx.load(str(target)), block_size=32, is_symmetric=True,
                                 op_types_to_quantize=("Gather",))
        q.process()
        q.model.save_model_to_file(str(target), use_external_data_format=False)
    return target


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out", required=True)
    ap.add_argument("--emb4", action="store_true", help="4-bit blocks for the embedding table")
    args = ap.parse_args()
    src, out = pathlib.Path(args.src), pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    fp32 = export(src, out)
    q = quantize(fp32, out, args.emb4)
    for f in (fp32, q):
        print(f"{f.name}: {f.stat().st_size / 1e6:.0f} MB")
    if (src / "training.json").exists():
        shutil.copy2(src / "training.json", out / "training.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
