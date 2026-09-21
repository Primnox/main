"""account.json — the local record of who signed in, readable before primnox.db
opens (the sign-in gate renders before the vault is unlocked)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from primnox2.account import state  # noqa: E402


def test_first_load_creates_a_device_id_and_saves_it(tmp_path):
    first = state.load(tmp_path)
    assert first["version"] == state.VERSION
    assert first["device_id"]
    assert first["account"] is None
    assert (tmp_path / state.FILE).exists()
    # Stable across loads — the backup branch is named after it.
    assert state.load(tmp_path)["device_id"] == first["device_id"]


def test_update_round_trips(tmp_path):
    def sign_in(data):
        data["account"] = {"github_id": 7, "login": "octo"}
        data["last_owner_id"] = 7

    state.update(sign_in, tmp_path)
    saved = json.loads((tmp_path / state.FILE).read_text(encoding="utf-8"))
    assert saved["account"]["login"] == "octo"
    assert saved["last_owner_id"] == 7


def test_sign_out_keeps_device_and_owner(tmp_path):
    device = state.load(tmp_path)["device_id"]
    state.update(lambda d: d.update(account={"github_id": 7}, last_owner_id=7), tmp_path)
    state.update(state.clear_account, tmp_path)
    after = state.load(tmp_path)
    assert after["account"] is None
    assert after["device_id"] == device
    assert after["last_owner_id"] == 7


def test_failed_write_leaves_the_previous_file_intact(tmp_path, monkeypatch):
    state.update(lambda d: d.update(last_owner_id=1), tmp_path)
    before = (tmp_path / state.FILE).read_text(encoding="utf-8")

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(state.os, "replace", boom)
    with pytest.raises(OSError):
        state.update(lambda d: d.update(last_owner_id=2), tmp_path)
    assert (tmp_path / state.FILE).read_text(encoding="utf-8") == before
    assert not list(tmp_path.glob("*.tmp"))


def test_a_newer_file_is_refused_not_overwritten(tmp_path):
    newer = {"version": state.VERSION + 1, "device_id": "x", "future": True}
    (tmp_path / state.FILE).write_text(json.dumps(newer), encoding="utf-8")
    with pytest.raises(state.StateError):
        state.load(tmp_path)
    assert json.loads((tmp_path / state.FILE).read_text(encoding="utf-8")) == newer


def test_a_corrupt_file_is_set_aside_and_replaced(tmp_path):
    (tmp_path / state.FILE).write_text("{not json", encoding="utf-8")
    fresh = state.load(tmp_path)
    assert fresh["account"] is None
    assert list(tmp_path.glob(f"{state.FILE}.corrupt-*"))
