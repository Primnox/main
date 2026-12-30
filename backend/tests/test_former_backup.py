"""The backup to GitHub is gone (account/former_backup.py): what an install that had one does with what is left of it."""
from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from account_fakes import FakeKeyring
from primnox2.account import former_backup, state, tokens
from primnox2.storage import vault

BACKEND = Path(__file__).resolve().parents[1]
ACCOUNT = {"user_id": "u-1", "email": "ada@example.com"}
HAD = {"version": 2, "device_id": "dev-1", "last_owner_id": "u-1", "account": ACCOUNT, "github": {"github_id": 7, "login": "octo"},
       "backup": {"enabled": True, "installation_id": 9, "repo_full_name": "octo/primnox-data", "repo_id": 5,
                  "last_pushed_at": "2026-12-29T08:00:00Z", "last_error": None}}
WHERE = {"repo_full_name": "octo/primnox-data", "last_pushed_at": "2026-12-29T08:00:00Z"}


@pytest.fixture
def keys(monkeypatch):
    kr = FakeKeyring()
    monkeypatch.setattr(tokens, "_keyring", lambda: kr)
    tokens.forget_memory()
    yield kr
    tokens.forget_memory()


def _file(home, was) -> Path:
    path = home / state.FILE
    path.write_text(json.dumps(was), encoding="utf-8")
    return path


def test_the_key_to_the_repository_goes_and_where_the_copy_is_stays(tmp_path, keys):
    path = _file(tmp_path, HAD)
    keys.set_password(tokens.SERVICE, tokens.GITHUB, "the key to their repository")
    keys.set_password(tokens.SERVICE, tokens.SUPABASE, "their session")
    former_backup.clear_out(tmp_path)
    assert list(keys.store) == [(tokens.SERVICE, tokens.SUPABASE)]
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["former_backup"] == WHERE and saved["account"] == ACCOUNT and saved["device_id"] == "dev-1"
    assert not {"github", "backup", "last_owner_id"} & set(saved)
    former_backup.dismiss(tmp_path)
    former_backup.clear_out(tmp_path)
    assert former_backup.view(state.load(tmp_path)) is None          # told once


def test_one_that_never_ran_leaves_nothing_to_tell(tmp_path, keys):
    _file(tmp_path, {**HAD, "backup": {**HAD["backup"], "last_pushed_at": None}})
    former_backup.clear_out(tmp_path)
    assert state.load(tmp_path)["former_backup"] is None


def test_it_is_told_to_whoever_signed_in_and_nobody_else(tmp_path):
    _file(tmp_path, {**HAD, "account": None})
    assert former_backup.view(state.load(tmp_path)) is None


def test_the_keychain_is_asked_once(tmp_path, monkeypatch):
    cleared = []
    monkeypatch.setattr(tokens, "clear", lambda slot: cleared.append(slot))
    former_backup.clear_out(tmp_path)                                # nobody has signed in yet
    _file(tmp_path, HAD)
    for _ in range(3):
        former_backup.clear_out(tmp_path)
    assert cleared == [tokens.GITHUB]


def test_a_file_from_the_first_version_says_where_it_went_too(tmp_path):
    path = _file(tmp_path, {"version": 1, "device_id": "dev-1", "last_owner_id": 7, "account": {"github_id": 7, "login": "octo"},
                            "backup": HAD["backup"]})
    data = state.load(tmp_path)
    assert data["version"] == 2 and data["device_id"] == "dev-1" and data["account"] is None and data["former_backup"] == WHERE
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == 2


def test_an_unencrypted_copy_left_by_a_crash_is_cleaned_up(tmp_path, keys):
    for name in (".primnox-backup-deadbeef.db", ".primnox-backup-deadbeef.db-wal"):
        (tmp_path / name).write_bytes(b"SQLite format 3\x00 chats from before the crash")
    former_backup.clear_out(tmp_path)
    assert not list(tmp_path.iterdir()), "an unencrypted copy of the encrypted database survives the crash"


def test_a_copy_somebody_still_has_opens_with_their_12_words(tmp_path):
    """scripts/decrypt_backup.py, as somebody runs it."""
    words = vault.generate_mnemonic()
    db = sqlite3.connect(tmp_path / "was.db")
    db.execute("CREATE TABLE memories (text TEXT)")
    db.execute("INSERT INTO memories VALUES ('Lives in Pune')")
    db.commit()
    db.close()
    sealed = tmp_path / "primnox.db.vault"
    sealed.write_bytes(vault._encrypt_bytes((tmp_path / "was.db").read_bytes(), vault.derive_key(words)))
    run = ("import sys; sys.path[:0] = ['scripts', '.']; import decrypt_backup; "
           "sys.exit(decrypt_backup.main(sys.argv[1:3], sys.argv[3]))")
    out = tmp_path / "restored.db"
    done = subprocess.run([sys.executable, "-c", run, str(sealed), str(out), words], cwd=BACKEND, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    db = sqlite3.connect(out)
    assert db.execute("SELECT text FROM memories").fetchall() == [("Lives in Pune",)]
    db.close()
    other = subprocess.run([sys.executable, "-c", run, str(sealed), str(tmp_path / "no.db"), vault.generate_mnemonic()],
                           cwd=BACKEND, capture_output=True, text=True)
    assert other.returncode != 0 and "Could not decrypt" in other.stderr
