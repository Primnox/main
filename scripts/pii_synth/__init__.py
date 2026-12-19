"""Synthetic training data for the Privacy Mirror's PII model.

templates.py  an LLM writes sentences with {SLOT}s, cached in data/pii_synth/
fillers.py    code writes the values, so every span's offsets are exact
noise.py      typos, case, invisible characters, spelled-out digits
build.py      fill, noise, negatives, quotas, dedupe, held-out check, split

Nothing here may come from scripts/pii_redteam.py or data/pii_eval.jsonl:
build.py drops any row that contains one of their values.
"""
