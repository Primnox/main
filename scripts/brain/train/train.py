"""Teaches the small model its lessons. Runs on the training machine (run.sh), and with --tiny on any PC, to try the code.

  python train.py --base google/gemma-4-E2B-it --lessons lessons.jsonl --out /opt/ml/checkpoints/round1

Only a small set of added weights is trained (LoRA), on the language layers alone: what the model sees and hears stays as it
was made. A lesson's price is its question, which is long and mostly the same each time; only the answer is marked. The
model is asked in its own chat form with thinking off, as Primnox asks it."""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import time
from pathlib import Path

import torch


def read(paths: "list[str]") -> "list[dict]":
    return [json.loads(line) for p in paths for line in open(p, encoding="utf-8") if line.strip()]


def tokens(tok, lesson: dict) -> "tuple[list[int], list[int]]":
    """The question as the model gets it, and the answer with the mark that ends its turn."""
    *asked, answer = lesson["messages"]
    kw = {"tools": lesson["tools"]} if lesson.get("tools") else {}
    question = tok.apply_chat_template(asked, add_generation_prompt=True, tokenize=False, enable_thinking=False, **kw)
    whole = tok.apply_chat_template(lesson["messages"], tokenize=False, enable_thinking=False, **kw)
    if answer.get("tool_calls"):
        cut = whole.rindex(whole[len(tok.apply_chat_template(asked, tokenize=False, enable_thinking=False, **kw)):])
        said = whole[cut:]
    else:
        text = answer["content"].strip()
        ends = re.match(r"\s*(<[^<>\s]+>|\[/?[A-Z_]+\])", whole[whole.rindex(text) + len(text):])
        if ends is None:
            raise ValueError("no mark at the end of the answer")
        said = text + ends[1]
    enc = lambda t: tok(t, add_special_tokens=False)["input_ids"]                             # noqa: E731
    return enc(question), enc(said)


def batches(lessons: "list[tuple[list[int], list[int]]]", room: int, r: random.Random) -> "list[list[int]]":
    """Lessons of about the same length together, as many as fit; then in any order."""
    order = sorted(range(len(lessons)), key=lambda i: len(lessons[i][0]) + len(lessons[i][1]) + r.random() * 60)
    out, one = [], []
    for i in order:
        longest = len(lessons[i][0]) + len(lessons[i][1])
        if one and longest * (len(one) + 1) > room:
            out.append(one)
            one = []
        one.append(i)
    out.append(one)
    r.shuffle(out)
    return out


def _marked(head, cap: "float | None", hidden: torch.Tensor, wanted: torch.Tensor) -> torch.Tensor:
    logits = head(hidden).float()
    if cap:                                     # Gemma keeps its scores within these bounds
        logits = torch.tanh(logits / cap) * cap
    return torch.nn.functional.cross_entropy(logits, wanted, reduction="sum")


def loss_of(model, group: "list[tuple[list[int], list[int]]]", pad: int, device) -> "tuple[torch.Tensor, int]":
    """The marks on the answers. The scores over all 262,144 words are worked out only where an answer stands, 256 places at
    a time: for whole lessons at once they would take more memory than the model."""
    from torch.utils.checkpoint import checkpoint
    width = max(len(q) + len(a) for q, a in group)
    ids, seen = torch.full((len(group), width), pad), torch.zeros((len(group), width), dtype=torch.long)
    rows, places, wanted = [], [], []
    for i, (q, a) in enumerate(group):
        ids[i, :len(q) + len(a)], seen[i, :len(q) + len(a)] = torch.tensor(q + a), 1
        rows += [i] * len(a)
        places += range(len(q) - 1, len(q) + len(a) - 1)        # each word is foretold by the place before it
        wanted += a
    whole = model.get_base_model() if hasattr(model, "get_base_model") else model
    hidden = whole.model(input_ids=ids.to(device), attention_mask=seen.to(device), use_cache=False).last_hidden_state
    hidden, wanted = hidden[torch.tensor(rows, device=device), torch.tensor(places, device=device)], torch.tensor(wanted, device=device)
    cap = getattr(whole.config.get_text_config(), "final_logit_softcapping", None)
    total = sum(checkpoint(_marked, whole.lm_head, cap, h, w, use_reentrant=False) for h, w in zip(hidden.split(256), wanted.split(256)))
    return total, len(wanted)


def load(base: str, tiny: bool):
    from transformers import AutoConfig, AutoModelForImageTextToText, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(base)
    if tiny:                                    # the same build with next to nothing in it
        import tempfile
        with open(Path(base) / "config.json", encoding="utf-8") as f:
            whole = json.load(f)
        t = whole["text_config"]
        t.update(num_hidden_layers=4, hidden_size=64, intermediate_size=128, num_attention_heads=2, head_dim=32)
        if whole["model_type"].startswith("gemma"):
            t.update(layer_types=["sliding_attention", "full_attention"] * 2, num_kv_shared_layers=2, hidden_size_per_layer_input=8, global_head_dim=64)
            whole.update(vision_config=None, audio_config=None)
        else:
            t.update(layer_types=t["layer_types"][:4], num_key_value_heads=1, linear_num_key_heads=2, linear_num_value_heads=2, linear_key_head_dim=32, linear_value_head_dim=32)
            t["rope_parameters"]["mrope_section"] = [2, 1, 1]
            whole["vision_config"].update(depth=1, hidden_size=32, intermediate_size=64, num_heads=2, out_hidden_size=64)
        small = tempfile.mkdtemp()
        (Path(small) / "config.json").write_text(json.dumps(whole), encoding="utf-8")
        torch.manual_seed(0)
        return tok, AutoModelForImageTextToText.from_config(AutoConfig.from_pretrained(small)), whole
    from huggingface_hub import hf_hub_download
    with open(Path(base) / "config.json" if Path(base).is_dir() else hf_hub_download(base, "config.json"), encoding="utf-8") as f:
        whole = json.load(f)
    return tok, AutoModelForImageTextToText.from_pretrained(base, dtype=torch.bfloat16, device_map="cuda", attn_implementation="sdpa"), whole


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default="google/gemma-4-E2B-it")
    ap.add_argument("--lessons", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--rounds", type=float, default=2.0, help="how often each lesson is gone through")
    ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--rate", type=float, default=2e-4)
    ap.add_argument("--room", type=int, default=16_000, help="tokens in one go on the card")
    ap.add_argument("--steps-together", type=int, default=2, help="goes before the weights move")
    ap.add_argument("--longest", type=int, default=8_000)
    ap.add_argument("--hours", type=float, default=0.0, help="stop learning after this long, and save")
    ap.add_argument("--tiny", action="store_true")
    a = ap.parse_args()
    from peft import LoraConfig, get_peft_model
    r, device = random.Random(0), "cpu" if a.tiny else "cuda"
    tok, model, described = load(a.base, a.tiny)
    parts = sorted({n.split(".")[-1] for n, m in model.named_modules() if isinstance(m, torch.nn.Linear) and "language_model" in n and not re.search(r"lm_head|embed|per_layer|altup|laurel|router", n)})
    where = "|".join(map(re.escape, parts))
    model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=a.rank, lora_dropout=0.0, target_modules=rf".*language_model.*\.(?:{where})(?<!per_layer_gate)$"))
    model.enable_input_require_grads()
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    learning = [p for p in model.parameters() if p.requires_grad]
    for p in learning:
        p.data = p.data.float()
    done = [t for x in read(a.lessons) if len((t := tokens(tok, x))[0]) + len(t[1]) <= a.longest]
    r.shuffle(done)
    held, done = done[:max(4, min(300, len(done) // 30))], done[max(4, min(300, len(done) // 30)):]
    size = sum(len(q) + len(s) for q, s in done)
    print(f"{len(done)} lessons, {size / 1e6:.2f} M tokens a round, {sum(p.numel() for p in learning) / 1e6:.1f} M weights learn: {parts}", flush=True)
    plan = [b for n in range(math.ceil(a.rounds)) for b in batches(done, a.room, r)]
    plan = plan[:max(1, int(len(plan) * a.rounds / math.ceil(a.rounds)))]
    steps = max(1, len(plan) // a.steps_together)
    opt = torch.optim.AdamW(learning, lr=a.rate, weight_decay=0.0, betas=(0.9, 0.99), fused=not a.tiny)
    speed = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / max(1, steps * 0.03)) * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * min(1.0, s / steps)))))
    pad = tok.pad_token_id if tok.pad_token_id is not None else 0

    def marks() -> float:
        model.eval()
        with torch.no_grad(), torch.autocast(device, dtype=torch.bfloat16):
            got = [loss_of(model, [held[i] for i in b], pad, device) for b in batches(held, a.room, random.Random(1))]
        model.train()
        return float(sum(t for t, _ in got) / sum(n for _, n in got))
    print(f"before: {marks():.4f}", flush=True)
    model.train()
    start, seen, sums = time.monotonic(), 0, [0.0, 0]
    out = Path(a.out)
    for i, b in enumerate(plan):
        with torch.autocast(device, dtype=torch.bfloat16):
            total, n = loss_of(model, [done[k] for k in b], pad, device)
        (total / n / a.steps_together).backward()
        sums[0], sums[1], seen = sums[0] + float(total.detach()), sums[1] + n, seen + sum(len(done[k][0]) + len(done[k][1]) for k in b)
        if (i + 1) % a.steps_together == 0 or i == len(plan) - 1:
            torch.nn.utils.clip_grad_norm_(learning, 1.0)
            opt.step()
            speed.step()
            opt.zero_grad(set_to_none=True)
        took = time.monotonic() - start
        if (i + 1) % (max(1, len(plan) // 60)) == 0:
            print(f"{i + 1}/{len(plan)}  {sums[0] / max(1, sums[1]):.4f}  {seen / took:.0f} tokens/s  {took / 60:.1f} min, about {took / (i + 1) * (len(plan) - i - 1) / 60:.0f} to go", flush=True)
            sums = [0.0, 0]
        if (i + 1) % (max(1, len(plan) // 5)) == 0:
            print(f"held out: {marks():.4f}", flush=True)
            model.save_pretrained(out / "learnt")
        if a.hours and took > a.hours * 3600:
            print("out of time: what was learnt so far is kept", flush=True)
            break
    print(f"held out at the end: {marks():.4f}", flush=True)
    model.save_pretrained(out / "learnt")
    whole = model.merge_and_unload()
    whole.save_pretrained(out / "whole", max_shard_size="4GB")
    tok.save_pretrained(out / "whole")
    # The build hasn't changed, so it is described as its makers did: transformers 5.27 writes Gemma 4 down layer by layer,
    # and the server that holds the exam brings an older one.
    (out / "whole" / "config.json").write_text(json.dumps(described, indent=1), encoding="utf-8")
    print("saved", flush=True)


if __name__ == "__main__":
    main()
