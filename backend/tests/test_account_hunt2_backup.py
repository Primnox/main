"""Second bug hunt, backup engine and trust boundaries. See test_account_hunt2.py."""
from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeKeyring, signed_in_tokens  # noqa: E402
from primnox2.account import backup, github, state, tokens  # noqa: E402
from primnox2.storage import vault  # noqa: E402
from test_account_backup import KEY, REPO, env  # noqa: E402,F401  (the fixture)

OTHER_KEY = bytes(range(1, 33))


def _private_after_create(gh):
    """What GitHub really answers once the repo exists."""
    gh.on("GET", f"/repos/{REPO}", (404, {"message": "Not Found"}),
          (200, {"id": 5, "full_name": REPO, "private": True}))


def test_h15_new_words_reseal_the_backup_even_when_the_data_did_not_change(env, monkeypatch):
    """Turn encryption off and on again with new words, before the next backup:
    the plaintext is identical, so the push was skipped — and the repo kept a
    copy only the OLD words open, while the screen said all was well."""
    _private_after_create(env["gh"])
    backup.enable(env["home"])
    assert len(env["blobs"]) == 2                     # ciphertext + meta
    monkeypatch.setattr(vault, "current_key", lambda: OTHER_KEY)
    backup.push(env["home"])
    assert len(env["blobs"]) == 4, "the backup is still sealed with the old key"
    assert vault.open_sealed(env["blobs"][2], OTHER_KEY)


def test_h16_all_repositories_with_more_than_a_page_of_them_is_not_refused(env):
    gh = env["gh"]
    _private_after_create(gh)
    gh.on("GET", "/user/installations", (200, {"installations": [
        {"id": 11, "app_id": github.APP_ID, "repository_selection": "all",
         "account": {"login": "octo", "type": "User"}}]}))
    gh.on("PUT", "/user/installations/11/repositories/5", (422, {"message": "all repos already"}))
    gh.on("GET", "/user/installations/11/repositories",
          (200, {"total_count": 150, "repositories": [{"id": 1000 + i} for i in range(100)]}))
    backup.enable(env["home"])                        # raised repo_out_of_reach before
    assert state.load(env["home"])["backup"]["enabled"] is True


def test_h30_an_installation_on_every_repository_is_said_out_loud(env):
    """The code panel promises "one private repository and nothing else".
    With "All repositories" chosen on GitHub that is not true, and the only
    honest thing is to say so."""
    gh = env["gh"]
    _private_after_create(gh)
    gh.on("GET", "/user/installations", (200, {"installations": [
        {"id": 11, "app_id": github.APP_ID, "repository_selection": "all",
         "account": {"login": "octo", "type": "User"}}]}))
    gh.on("PUT", "/user/installations/11/repositories/5", (422, {"message": "all repos already"}))
    backup.enable(env["home"])
    assert backup.view(state.load(env["home"]))["access_warning"]


def test_h32_an_organisation_installation_is_not_mistaken_for_the_person_s_own(env):
    gh = env["gh"]
    _private_after_create(gh)
    gh.on("GET", "/user/installations", (200, {"installations": [
        {"id": 99, "app_id": github.APP_ID, "account": {"login": "acme", "type": "Organization"}},
        {"id": 11, "app_id": github.APP_ID, "account": {"login": "octo", "type": "User"}}]}))
    gh.on("PUT", "/user/installations/99/repositories/5", (422, {"message": "not in this org"}))
    gh.on("GET", "/user/installations/99/repositories", (200, {"repositories": []}))
    backup.enable(env["home"])
    assert state.load(env["home"])["backup"]["installation_id"] == 11


def test_h27_a_repository_made_public_after_setup_stops_the_backup(env):
    """Private was checked once, at setup. Making the repo public later — a
    click on GitHub — must not leave Primnox pushing into it every day."""
    gh = env["gh"]
    _private_after_create(gh)
    backup.enable(env["home"])
    before = len(env["blobs"])
    gh.on("GET", f"/repos/{REPO}", (200, {"id": 5, "full_name": REPO, "private": False}))
    env["conn"].execute("INSERT INTO notes VALUES ('new')")
    env["conn"].commit()
    with pytest.raises(backup.BackupError) as err:
        backup.push(env["home"])
    assert err.value.code == "repo_public"
    assert len(env["blobs"]) == before


def test_h17_a_renamed_github_account_keeps_backing_up(monkeypatch):
    """GitHub answers a renamed owner's old paths with a redirect. Not
    following it left every push failing for ever with "couldn't reach"."""
    tokens.forget_memory()
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring())
    tokens.save(signed_in_tokens())

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/repos/old-name/primnox-data/git/blobs":
            return httpx.Response(307, headers={"Location": "https://api.github.com/repositories/5/git/blobs"})
        if request.url.path == "/repositories/5/git/blobs":
            return httpx.Response(201, json={"sha": "moved"})
        return httpx.Response(404, json={})

    monkeypatch.setattr(github, "_transport", httpx.MockTransport(handler))
    assert github.create_blob("old-name/primnox-data", b"x") == "moved"
    tokens.forget_memory()


def test_h28_a_device_id_git_cannot_name_a_branch_after_is_repaired(tmp_path):
    state.update(lambda d: d.update(device_id="my laptop..lock"), tmp_path)
    fixed = state.load(tmp_path)["device_id"]
    assert fixed != "my laptop..lock"
    assert " " not in fixed and ".." not in fixed


def test_h28b_a_device_id_that_already_names_a_branch_survives(tmp_path):
    state.update(lambda d: d.update(device_id="dev-1"), tmp_path)
    assert state.load(tmp_path)["device_id"] == "dev-1"


# ══ the server's trust boundaries ═════════════════════════════════════════════
def test_h18_the_test_suite_s_host_name_is_not_trusted_outside_tests():
    from primnox2 import app as app_module
    assert "testserver" not in app_module.allowed_hosts(testing=False)
    assert "testserver" in app_module.allowed_hosts(testing=True)


def test_h19_dev_server_origins_are_not_trusted_by_the_installed_app():
    """Any page served on localhost:5173 or :5273 — any Vite project, any
    local tool — could otherwise switch escrow on or read the account email."""
    from primnox2 import app as app_module
    installed = app_module.allowed_origins(frozen=True)
    assert not any(o.startswith("http://localhost:") or o.startswith("http://127.0.0.1:") for o in installed)
    assert "http://tauri.localhost" in installed
    assert "http://localhost:5273" in app_module.allowed_origins(frozen=False)


@pytest.fixture(autouse=True)
def _backup_door_open():
    """A TestClient's shutdown (in another test) shuts the backup and snapshot
    doors; every test here starts with them open."""
    backup.resume()
    yield
    backup.resume()


def test_h35_a_keychain_that_cannot_be_read_right_now_does_not_switch_backup_off(env, monkeypatch):
    """Encryption is still on — only the key is momentarily unreadable (a
    locked session, a keyring service restarting). Recording "encryption was
    turned off" and disabling backup made one hiccup permanent, with a false
    reason."""
    _private_after_create(env["gh"])
    backup.enable(env["home"])
    monkeypatch.setattr(vault, "current_key", lambda: None)       # .vault still exists
    with pytest.raises(backup.BackupError):
        backup.push(env["home"])
    b = state.load(env["home"])["backup"]
    assert b["enabled"] is True
    assert "turned off" not in (b["last_error"] or "")
