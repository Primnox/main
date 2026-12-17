"""A test run's keys never reach the computer's own keyring (2026-12-17: one replaced the owner's)."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
SCRIPT = """
import keyring
from primnox2.settings import models
from primnox2.account import tokens
assert type(keyring.get_keyring()).__name__ == "MemoryKeyring"
assert models.keyring_available()
assert models.get_key("OpenRouter") == ""            # not whatever this computer has
assert models.set_key("OpenRouter", "pretend") and models.get_key("OpenRouter") == "pretend"
assert models.set_key("OpenRouter", "") and models.get_key("OpenRouter") == ""
assert models.set_key("OpenRouter", "")              # nothing there to delete is no error
assert type(tokens._keyring().get_keyring()).__name__ == "MemoryKeyring"
print("ok")
"""


def test_memory_keyring_is_used_by_everything_that_keeps_a_secret(tmp_path):
    env = {**os.environ, "PRIMNOX2_KEYRING": "memory", "PRIMNOX2_HOME": str(tmp_path), "PYTHONPATH": str(BACKEND)}
    out = subprocess.run([sys.executable, "-c", SCRIPT], env=env, capture_output=True, text=True, cwd=tmp_path)
    assert out.stdout.strip().endswith("ok"), out.stderr


def test_saving_a_new_key_ends_the_pause_for_the_old_one(monkeypatch):
    from primnox2.models import health
    from primnox2.settings import models
    monkeypatch.setattr(models, "set_key", lambda *_: True)
    health.circuit("https://api.example.com/v1|m")
    assert health.snapshot()
    models.save({"name": "Key test", "base_url": "https://api.example.com/v1", "api_type": "openai", "model": "m", "kind": "cloud", "api_key": "new"})
    try:
        assert not health.snapshot()
    finally:
        models.delete("Key test")
