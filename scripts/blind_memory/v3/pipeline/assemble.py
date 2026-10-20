"""Put the finished sets into the repo, v2-style.   python assemble.py

scripts/blind_memory/v3/
  test.json        short tier: test A + B, labels settled by majority of three
  test_long.json   long tier: the 24 long people, labels settled by majority of three
  dev.json         3 short people, writer's labels (for reading misses)
  parts/           every writer's original output, labels as written
  audits/          every auditor's labels
  FROZEN.sha256    hashes of test.json and test_long.json
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEST = Path(r"C:\Users\aniketh\Projects\Primnox\scripts\blind_memory\v3")


def dump(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    test = load(HERE / "test_a" / "adjudicated.json") + load(HERE / "test_b" / "adjudicated.json")
    long_ = load(HERE / "long" / "adjudicated.json")
    dump(test, DEST / "test.json")
    dump(long_, DEST / "test_long.json")
    dump(load(HERE / "dev" / "final.json"), DEST / "dev.json")
    dump(load(HERE / "test_a" / "final.json"), DEST / "parts" / "test_a_gemini-3.1-pro.json")
    dump(load(HERE / "test_b" / "final.json"), DEST / "parts" / "test_b_gemini-3.8-flash.json")
    dump(load(HERE / "long" / "test_long.json"), DEST / "parts" / "long_as_written.json")
    (DEST / "audits").mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "audit_test_a" / "labels.json", DEST / "audits" / "test_a_by_gemini-3.8-flash.json")
    shutil.copy(HERE / "audit_test_a_claude" / "labels.json", DEST / "audits" / "test_a_by_claude-opus-4.6.json")
    shutil.copy(HERE / "audit_test_b" / "labels.json", DEST / "audits" / "test_b_by_gemini-3.1-pro.json")
    shutil.copy(HERE / "audit_test_b_claude" / "labels.json", DEST / "audits" / "test_b_by_claude-opus-4.6.json")
    for p in sorted((HERE / "long").glob("p*")):
        for lab in p.glob("labels_*.json"):
            shutil.copy(lab, DEST / "audits" / f"long_{p.name}_by_{lab.stem[len('labels_'):]}.json")
    shutil.copy(HERE / "SPEC.md", DEST / "SPEC_short.md")
    shutil.copy(HERE / "SPEC_LONG.md", DEST / "SPEC_long.md")
    shutil.copy(HERE / "AUDIT.md", DEST / "AUDIT.md")
    lines = []
    for name in ("test.json", "test_long.json"):
        lines.append(f"{hashlib.sha256((DEST / name).read_bytes()).hexdigest()}  {name}")
    (DEST / "FROZEN.sha256").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for name, data in (("test", test), ("test_long", long_), ("dev", load(DEST / "dev.json"))):
        qs = [q for sc in data for q in sc["questions"]]
        print(f"{name}: {len(data)} people, {sum(len(sc['statements']) for sc in data)} statements, "
              f"{sum(len(s['replaces']) for sc in data for s in sc['statements'])} updates, {len(qs)} questions")


if __name__ == "__main__":
    main()
