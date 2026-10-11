"""Dry-run the r10 kernel's IDEVAL on local rows with a fake Laya agent (random answers)."""
import ast
import os
import random
import sys
import types
from pathlib import Path

W = Path(__file__).resolve().parent
src = (W / "kaggle" / "primnox-r10a" / "primnox-r10a.py").read_text(encoding="utf-8")
code = next(n.value.value for n in ast.parse(src).body
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "IDEVAL")
out = W / "mock_out"
out.mkdir(exist_ok=True)
code = code.replace('"/kaggle/input/**/*_identity_rows.jsonl"', repr(str(W / "kaggle_identity_ds" / "*_identity_rows.jsonl")))
code = code.replace('OUT = "/kaggle/working"', f"OUT = {str(out)!r}")
code = code.replace('sys.path.insert(0, "/tmp/ms/system_one")', "")


class Agent:
    def __init__(self, d):
        pass

    def predict_batch(self, states, questions):
        name = next(iter(questions))
        keys = list(questions[name]["criteria"])
        res = []
        for _ in states:
            p = {k: random.random() for k in keys}
            s = sum(p.values())
            res.append({"answers": {name: {"probabilities": {k: v / s for k, v in p.items()}}}})
        return res


laya = types.ModuleType("laya")
agent_mod = types.ModuleType("laya.agent")
agent_mod.Agent = Agent
sys.modules["laya"], sys.modules["laya.agent"] = laya, agent_mod
sys.argv = ["ideval", "fake", "mock"]
exec(compile(code, "IDEVAL", "exec"), {"__name__": "__main__"})
print(sorted(os.listdir(out)))
