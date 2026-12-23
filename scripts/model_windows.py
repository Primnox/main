"""Rewrite backend/primnox2/models/windows.json, how much each known model holds.

    python scripts/model_windows.py

From OpenRouter's public list (no key). Run it now and then: a model that came
out since is judged by its closest relatives in the file (models/windows.py).
"""
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
from primnox2.models.windows import FILE, plain  # noqa: E402

URL = "https://openrouter.ai/api/v1/models"


def table(rows: list) -> dict[str, int]:
    out: dict[str, int] = {}
    for row in rows:
        size = row.get("context_length")
        made = (row.get("architecture") or {}).get("output_modalities") or ["text"]
        # Not the picture and sound makers, nor "openrouter/auto", which is no one model.
        if not size or made != ["text"] or row["id"].startswith("openrouter/"):
            continue
        name = plain(row["id"])
        if name.endswith("latest"):  # "gemini-helium-latest" is whatever is newest today
            continue
        out[name] = min(int(size), out.get(name, int(size)))
    return dict(sorted(out.items()))


if __name__ == "__main__":
    with urllib.request.urlopen(URL, timeout=60) as resp:  # noqa: S310 - a fixed https URL
        found = table(json.load(resp)["data"])
    if len(found) < 100:
        sys.exit(f"Only {len(found)} models in the list, so nothing was written.")
    FILE.write_text(json.dumps(found, indent=0) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(found)} models written to {FILE.relative_to(ROOT)}")
