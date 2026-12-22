"""Backup to the user's own `primnox-data` repo: setup, push, schedule, and
the promise that nothing unencrypted ever leaves the machine."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeGitHub, FakeKeyring, signed_in_tokens  # noqa: E402
from primnox2.account import backup, github, state, tokens  # noqa: E402
from primnox2.storage import vault  # noqa: E402

KEY = bytes(range(32))
REPO = "octo/primnox-data"


@pytest.fixture
def env(monkeypatch, tmp_path):
    tokens.forget_memory()
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring())
    tokens.save(signed_in_tokens())

    db = tmp_path / "primnox.db"
    conn = sqlite3.connect(db)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("CREATE TABLE notes (body TEXT)")
    conn.execute("INSERT INTO notes VALUES ('hello')")
    conn.commit()
    (tmp_path / "primnox.db.vault").write_bytes(b"PRN2")          # vault is on
    monkeypatch.setattr(vault, "current_key", lambda: KEY)

    state.update(lambda d: d.update(account={"user_id": "u-7", "email": "octo@example.com"},
                                    github={"github_id": 7, "login": "octo"}, last_owner_id="u-7"), tmp_path)
    device = state.load(tmp_path)["device_id"]

    # An earlier test's TestClient, closing, told backups to stop as the app's shutdown does, and
    # every push here was then quietly refused (2026-12-22: eight failures, only in the full run).
    backup.resume()

    gh = FakeGitHub().install(monkeypatch)
    blobs: list[bytes] = []
    commits: list[dict] = []

    def blob(request):
        body = json.loads(request.content)
        import base64
        blobs.append(base64.b64decode(body["content"]))
        return 201, {"sha": f"blob{len(blobs)}"}

    def commit(request):
        commits.append(json.loads(request.content))
        return 201, {"sha": f"commit{len(commits)}"}

    ref = f"/repos/{REPO}/git/ref/heads/backup/{device}"
    gh.on("GET", "/user/installations", (200, {"installations": [{"id": 11, "app_id": github.APP_ID}]}))
    gh.on("GET", f"/repos/{REPO}", (404, {"message": "Not Found"}),
          (200, {"id": 5, "full_name": REPO, "private": True}))
    gh.on("POST", "/user/repos", (201, {"id": 5, "full_name": REPO, "private": True}))
    gh.on("PUT", "/user/installations/11/repositories/5", (204, {}))
    gh.on("GET", "/user/installations/11/repositories", (200, {"repositories": [{"id": 5}]}))
    gh.on("POST", f"/repos/{REPO}/git/blobs", blob)
    gh.on("POST", f"/repos/{REPO}/git/trees", (201, {"sha": "tree1"}))
    gh.on("POST", f"/repos/{REPO}/git/commits", commit)
    gh.on("GET", ref, (404, {"message": "Not Found"}), (200, {"object": {"sha": "commit1"}}))
    gh.on("POST", f"/repos/{REPO}/git/refs", (201, {}))
    gh.on("PATCH", f"/repos/{REPO}/git/refs/heads/backup/{device}", (200, {}))

    yield {"home": tmp_path, "gh": gh, "blobs": blobs, "commits": commits, "conn": conn,
           "device": device, "db": db}
    conn.close()
    tokens.forget_memory()


def _git_writes(gh: FakeGitHub) -> list[str]:
    return [p for p in gh.paths() if "/git/" in p or "/contents/" in p]


# ── setup ────────────────────────────────────────────────────────────────────
def test_enable_creates_a_private_repo_attaches_it_and_pushes(env):
    view = backup.enable(env["home"])
    assert view["state"] == "ready"
    assert view["repo_full_name"] == REPO
    create = env["gh"].calls("POST", "/user/repos")[0]
    assert json.loads(create.content)["private"] is True
    assert env["gh"].calls("PUT", "/user/installations/11/repositories/5")
    assert env["gh"].calls("POST", f"/repos/{REPO}/git/refs")        # branch created
    data = state.load(env["home"])["backup"]
    assert data["enabled"] and data["last_pushed_at"] and data["last_snapshot_sha256"]


def test_vault_off_refuses_and_sends_nothing_to_git(env):
    (env["home"] / "primnox.db.vault").unlink()
    with pytest.raises(backup.BackupError) as err:
        backup.enable(env["home"])
    assert err.value.code == "vault_off" and err.value.status == 409
    assert _git_writes(env["gh"]) == []
    assert env["gh"].calls("POST", "/user/repos") == []


def test_a_vault_key_that_cannot_be_read_stops_everything_but_is_not_called_off(env, monkeypatch):
    """Nothing reaches GitHub without a key — but encryption is on, so the
    answer is "can't read the key right now", not "turn encryption on"."""
    monkeypatch.setattr(vault, "current_key", lambda: None)
    with pytest.raises(backup.BackupError) as err:
        backup.enable(env["home"])
    assert err.value.code == "key_unreadable"
    assert env["gh"].requests == []


def test_no_vault_at_all_is_vault_off(env, monkeypatch):
    monkeypatch.setattr(vault, "is_enabled", lambda _p: False)
    with pytest.raises(backup.BackupError) as err:
        backup.enable(env["home"])
    assert err.value.code == "vault_off"
    assert env["gh"].requests == []


def test_app_not_installed_asks_for_the_install(env):
    env["gh"].on("GET", "/user/installations", (200, {"installations": [{"id": 3, "app_id": 1}]}))
    view = backup.enable(env["home"])
    assert view["state"] == "needs_install"
    assert view["install_url"] == github.INSTALL_URL
    assert env["gh"].calls("POST", "/user/repos") == []


def test_a_public_repo_is_refused(env):
    env["gh"].on("GET", f"/repos/{REPO}", (200, {"id": 5, "full_name": REPO, "private": False}))
    with pytest.raises(backup.BackupError) as err:
        backup.enable(env["home"])
    assert err.value.code == "repo_public"
    assert "octo/primnox-data" in err.value.message
    assert _git_writes(env["gh"]) == []


def test_an_existing_private_repo_is_reused(env):
    env["gh"].on("GET", f"/repos/{REPO}", (200, {"id": 5, "full_name": REPO, "private": True}))
    backup.enable(env["home"])
    assert env["gh"].calls("POST", "/user/repos") == []


def test_attach_is_ignored_when_the_install_covers_all_repos(env):
    env["gh"].on("PUT", "/user/installations/11/repositories/5", (422, {"message": "all repositories"}))
    assert backup.enable(env["home"])["state"] == "ready"


def test_a_different_owner_is_blocked_until_confirmed(env):
    state.update(lambda d: d["backup"].update(owner_mismatch=True), env["home"])
    assert backup.view(state.load(env["home"]))["state"] == "blocked_account_mismatch"
    with pytest.raises(backup.BackupError) as err:
        backup.enable(env["home"])
    assert err.value.code == "account_mismatch"
    assert env["gh"].requests == []
    backup.confirm_owner(env["home"])
    data = state.load(env["home"])
    assert data["backup"]["owner_mismatch"] is False and data["last_owner_id"] == "u-7"
    assert backup.enable(env["home"])["state"] == "ready"


def test_reauth_needed_marks_the_account_and_does_not_crash(env):
    tokens.clear()
    with pytest.raises(backup.BackupError) as err:
        backup.enable(env["home"])
    assert err.value.code == "reauth_needed" and err.value.status == 401
    assert state.load(env["home"])["github"]["reauth_needed"] is True


def test_backup_needs_github_connected(env):
    state.update(state.clear_github, env["home"])
    with pytest.raises(backup.BackupError) as err:
        backup.enable(env["home"])
    assert err.value.code == "github_not_connected" and err.value.status == 409
    assert env["gh"].requests == []


def test_the_repo_belongs_to_the_connected_github_login_not_the_email(env):
    backup.enable(env["home"])
    assert env["gh"].calls("GET", f"/repos/{REPO}")                   # octo/primnox-data


def test_signed_out_cannot_enable(env):
    state.update(state.clear_account, env["home"])
    with pytest.raises(backup.BackupError) as err:
        backup.enable(env["home"])
    assert err.value.code == "signed_out"


# ── push ─────────────────────────────────────────────────────────────────────
def test_every_push_is_one_parentless_commit_force_moved(env):
    backup.enable(env["home"])
    env["conn"].execute("INSERT INTO notes VALUES ('more')")
    env["conn"].commit()
    backup.push(env["home"])
    assert [c["parents"] for c in env["commits"]] == [[], []]
    patch = env["gh"].calls("PATCH", f"/repos/{REPO}/git/refs/heads/backup/{env['device']}")[0]
    assert json.loads(patch.content) == {"sha": "commit2", "force": True}


def test_the_pushed_blob_opens_with_the_vault_key(env):
    backup.enable(env["home"])
    sealed, meta_raw = env["blobs"][0], env["blobs"][1]
    restored = env["home"] / "restored.db"
    restored.write_bytes(vault.open_sealed(sealed, KEY))
    conn = sqlite3.connect(restored)
    assert conn.execute("SELECT body FROM notes").fetchall() == [("hello",)]
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    conn.close()
    meta = json.loads(meta_raw)
    assert set(meta) == {"format", "schema_version", "created_at", "bytes", "sha256"}
    assert meta["bytes"] == len(sealed)
    tree = json.loads(env["gh"].calls("POST", f"/repos/{REPO}/git/trees")[0].content)
    assert {e["path"] for e in tree["tree"]} == {backup.VAULT_PATH, backup.META_PATH}
    assert "base_tree" not in tree


def test_nothing_plaintext_reaches_github(env):
    env["conn"].execute("INSERT INTO notes VALUES ('my bank password is hunter2')")
    env["conn"].commit()
    backup.enable(env["home"])
    assert "hunter2" not in env["gh"].all_text()
    assert all(b"hunter2" not in blob for blob in env["blobs"])


def test_unchanged_data_is_not_pushed_again(env):
    backup.enable(env["home"])
    before = len(env["commits"])
    backup.push(env["home"])
    assert len(env["commits"]) == before


def test_back_up_now_pushes_even_when_unchanged(env):
    backup.enable(env["home"])
    before = len(env["commits"])
    backup.push(env["home"], force=True)
    assert len(env["commits"]) == before + 1


def test_a_snapshot_too_big_for_github_uploads_nothing(env, monkeypatch):
    backup.enable(env["home"])
    monkeypatch.setattr(backup, "MAX_CIPHERTEXT_BYTES", 10)
    blobs_before = len(env["blobs"])
    with pytest.raises(backup.BackupError) as err:
        backup.push(env["home"], force=True)
    assert err.value.code == "snapshot_too_large" and err.value.status == 413
    assert len(env["blobs"]) == blobs_before
    assert "MB" in state.load(env["home"])["backup"]["last_error"]


def test_a_failed_ref_write_leaves_the_previous_snapshot(env):
    backup.enable(env["home"])
    pushed_at = state.load(env["home"])["backup"]["last_pushed_at"]
    env["gh"].on("PATCH", f"/repos/{REPO}/git/refs/heads/backup/{env['device']}", (500, {"message": "boom"}))
    with pytest.raises(backup.BackupError):
        backup.push(env["home"], force=True)
    data = state.load(env["home"])["backup"]
    assert data["last_pushed_at"] == pushed_at
    assert backup.view(state.load(env["home"]))["state"] == "error"


def test_turning_the_vault_off_turns_backup_off(env):
    backup.enable(env["home"])
    (env["home"] / "primnox.db.vault").unlink()
    writes_before = len(_git_writes(env["gh"]))
    with pytest.raises(backup.BackupError) as err:
        backup.push(env["home"], force=True)
    assert err.value.code == "vault_off"
    data = state.load(env["home"])["backup"]
    assert data["enabled"] is False and "Encryption" in data["last_error"]
    assert len(_git_writes(env["gh"])) == writes_before


def test_push_while_backup_is_off_is_refused(env):
    with pytest.raises(backup.BackupError) as err:
        backup.push(env["home"])
    assert err.value.code == "backup_off"


def test_disable_keeps_the_repo_and_stops_pushes(env):
    backup.enable(env["home"])
    backup.disable(env["home"])
    data = state.load(env["home"])["backup"]
    assert data["enabled"] is False and data["repo_full_name"] == REPO
    assert backup.seconds_until_due(data, now=0.0, interval_s=1.0, retry_s=1.0) is None


def test_a_deliberate_off_shows_no_stale_error(env):
    backup.enable(env["home"])
    _record_error = lambda d: d["backup"].update(last_error="old failure")  # noqa: E731
    state.update(_record_error, env["home"])
    backup.disable(env["home"])
    view = backup.view(state.load(env["home"]))
    assert view["state"] == "off" and view["last_error"] is None


def test_off_because_encryption_was_turned_off_says_why(env):
    backup.enable(env["home"])
    (env["home"] / "primnox.db.vault").unlink()
    with pytest.raises(backup.BackupError):
        backup.push(env["home"], force=True)
    view = backup.view(state.load(env["home"]))
    assert view["state"] == "off" and "Encryption" in view["last_error"]


def test_no_push_while_shutting_down(env):
    backup.enable(env["home"])
    before = len(env["commits"])
    backup.stop()
    try:
        backup.push(env["home"], force=True)
    finally:
        backup.resume()
    assert len(env["commits"]) == before


# ── the offline check a user can run by hand ─────────────────────────────────
def test_the_pushed_backup_opens_offline_with_only_the_12_words(env, monkeypatch, tmp_path):
    import importlib.util
    words = vault.generate_mnemonic()
    monkeypatch.setattr(vault, "current_key", lambda: vault.derive_key(words))
    backup.enable(env["home"])
    downloaded = tmp_path / "downloaded.vault"
    downloaded.write_bytes(env["blobs"][0])

    script = Path(__file__).resolve().parents[1] / "scripts" / "decrypt_backup.py"
    spec = importlib.util.spec_from_file_location("decrypt_backup", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    out = tmp_path / "restored.db"
    assert module.main([str(downloaded), str(out)], words=words) == 0
    conn = sqlite3.connect(out)
    assert conn.execute("SELECT body FROM notes").fetchall() == [("hello",)]
    conn.close()
    # The wrong words open nothing.
    other = vault.generate_mnemonic()
    assert module.main([str(downloaded), str(tmp_path / "nope.db")], words=other) == 1


# ── schedule ─────────────────────────────────────────────────────────────────
HOUR = 3600.0


def _b(**kw):
    b = state.default_backup()
    b.update(enabled=True, **kw)
    return b


def test_due_when_never_pushed():
    assert backup.seconds_until_due(_b(), now=1_000.0, interval_s=24 * HOUR, retry_s=1800) == 0


def test_waits_out_the_interval():
    b = _b(last_pushed_at="1970-01-01T00:00:00Z", last_attempt_at="1970-01-01T00:00:00Z")
    assert backup.seconds_until_due(b, now=HOUR, interval_s=24 * HOUR, retry_s=1800) == 23 * HOUR


def test_a_failure_retries_sooner_than_the_interval():
    b = _b(last_pushed_at="1970-01-01T00:00:00Z", last_attempt_at="1970-01-01T01:00:00Z",
           last_error="offline")
    assert backup.seconds_until_due(b, now=HOUR, interval_s=24 * HOUR, retry_s=1800) == 1800


def test_nothing_is_due_while_backup_is_off():
    b = state.default_backup()
    assert backup.seconds_until_due(b, now=0.0, interval_s=HOUR, retry_s=60) is None
