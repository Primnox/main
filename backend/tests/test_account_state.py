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
    state.update(lambda d: d.update(account={"user_id": "u-7"}, last_owner_id="u-7"), tmp_path)
    state.update(state.clear_account, tmp_path)
    after = state.load(tmp_path)
    assert after["account"] is None
    assert after["device_id"] == device
    assert after["last_owner_id"] == "u-7"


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


def test_version_1_moves_the_github_user_to_the_github_connection(tmp_path):
    v1 = {"version": 1, "device_id": "dev-1", "last_owner_id": 7,
          "account": {"github_id": 7, "login": "octo", "name": "Octo", "avatar_url": None,
                      "signed_in_at": "2026-09-21T13:00:00Z", "reauth_needed": False, "credentials_saved": True},
          "backup": {"enabled": True, "owner_mismatch": True, "repo_full_name": "octo/primnox-data"}}
    (tmp_path / state.FILE).write_text(json.dumps(v1), encoding="utf-8")
    data = state.load(tmp_path)
    assert data["version"] == state.VERSION == 2
    assert data["device_id"] == "dev-1"                       # the backup branch name survives
    assert data["account"] is None                            # a Primnox sign-in is needed
    assert data["github"]["login"] == "octo" and data["github"]["connected_at"] == "2026-09-21T13:00:00Z"
    assert data["last_owner_id"] is None                      # GitHub ids and Supabase ids never mix
    assert data["backup"]["owner_mismatch"] is False
    assert data["backup"]["repo_full_name"] == "octo/primnox-data"
    # Migrated on disk, not just in memory.
    assert json.loads((tmp_path / state.FILE).read_text(encoding="utf-8"))["version"] == 2


def test_sign_out_clears_the_github_connection_too(tmp_path):
    state.update(lambda d: d.update(account={"user_id": "u"}, github={"login": "octo"}), tmp_path)
    state.update(lambda d: d["backup"].update(enabled=True), tmp_path)
    state.update(state.clear_account, tmp_path)
    data = state.load(tmp_path)
    assert data["account"] is None and data["github"] is None and data["backup"]["enabled"] is False
