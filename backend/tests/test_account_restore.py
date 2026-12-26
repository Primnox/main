"""A backup brought back (account/restore.py), from the push that made it to the start that puts it in place.

One GitHub for two computers: the one that was lost, and the one it is brought back on."""
from __future__ import annotations

import base64
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

pytest.importorskip("sqlcipher3.dbapi2")

from account_fakes import FakeGitHub, FakeKeyring, signed_in_tokens  # noqa: E402
from primnox2 import paths  # noqa: E402
from primnox2.account import backup, github, restore, state, tokens  # noqa: E402
from primnox2.storage import db as storage_db, vault  # noqa: E402

REPO = "octo/primnox-data"


class Keychain(FakeKeyring):
    """Each computer has its own; `errors` is what vault.py imports beside it."""


@pytest.fixture
def world(monkeypatch, tmp_path):
    """GitHub, holding what is really pushed to it, and a way to sit down at one computer or another."""
    tokens.forget_memory()
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring())
    tokens.save(signed_in_tokens())
    backup.resume()
    gh, blobs, trees, commits, refs = FakeGitHub().install(monkeypatch), {}, {}, {}, {}
    body = lambda r: json.loads(r.content)                                         # noqa: E731

    def keep(store, name, value):
        store[f"{name}{len(store) + 1}"] = value
        return 201, {"sha": f"{name}{len(store)}"}

    def handler(request):
        gh.requests.append(request)
        path, method = request.url.path.removeprefix(f"/repos/{REPO}"), request.method
        if path == "/git/blobs":
            answer = keep(blobs, "blob", base64.b64decode(body(request)["content"]))
        elif path == "/git/trees" and method == "POST":
            answer = keep(trees, "tree", {f["path"]: f["sha"] for f in body(request)["tree"]})
        elif path == "/git/commits":
            answer = keep(commits, "commit", body(request)["tree"])
        elif path == "/git/refs":
            refs[body(request)["ref"]] = body(request)["sha"]
            answer = 201, {}
        elif path.startswith("/git/refs/"):
            refs[path.removeprefix("/git/")] = body(request)["sha"]
            answer = 200, {}
        elif path.startswith("/git/ref/"):
            answer = (200, {}) if f"refs/{path.removeprefix('/git/ref/')}" in refs else (404, {"message": "Not Found"})
        elif path.startswith("/git/matching-refs/"):
            start = f"refs/{path.removeprefix('/git/matching-refs/')}"
            answer = 200, [{"ref": r, "object": {"sha": s}} for r, s in refs.items() if r.startswith(start)]
        elif path.startswith("/git/trees/"):
            files = trees[commits[path.rsplit("/", 1)[1]]]
            answer = 200, {"tree": [{"path": p, "sha": s, "type": "blob"} for p, s in files.items()]}
        elif path.startswith("/git/blobs/"):
            answer = 200, {"content": base64.encodebytes(blobs[path.rsplit("/", 1)[1]]).decode(), "encoding": "base64"}
        elif path == "":
            answer = world.repo
        elif request.url.path == "/user/installations":
            answer = 200, {"installations": [{"id": 11, "app_id": github.APP_ID, "repository_selection": "all"}]}
        else:
            answer = 204, {}
        import httpx
        return httpx.Response(answer[0], json=answer[1])

    import httpx
    monkeypatch.setattr(github, "_transport", httpx.MockTransport(handler))

    class World:
        repo = (200, {"id": 5, "full_name": REPO, "private": True})

        def __init__(self):
            self.gh, self.blobs, self.chains = gh, blobs, {}

        def sit_at(self, name: str) -> Path:
            home = tmp_path / name
            home.mkdir(exist_ok=True)
            keychain = self.chains.setdefault(name, Keychain())
            monkeypatch.setitem(sys.modules, "keyring", keychain)
            monkeypatch.setattr(paths, "root", lambda: home)
            state.update(lambda d: d.update(account={"user_id": "u-7", "email": "octo@example.com"},
                                            github={"github_id": 7, "login": "octo"}, last_owner_id="u-7"), home)
            return home

    world = World()
    yield world
    tokens.forget_memory()


def write(home: Path, *said: str) -> None:
    conn = sqlite3.connect(home / "primnox.db", isolation_level=None)
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("CREATE TABLE IF NOT EXISTS notes (body TEXT)")
    conn.executemany("INSERT INTO notes VALUES (?)", [(s,) for s in said])
    conn.close()


def read(home: Path, key: bytes | None) -> list[str]:
    conn = vault._cipher_connect(home / "primnox.db", key)
    try:
        return [r[0] for r in conn.execute("SELECT body FROM notes")]
    finally:
        conn.close()


def leftovers(home: Path) -> list[str]:
    return sorted(p.name for p in home.iterdir() if p.name not in ("primnox.db", "account.json"))


@pytest.fixture
def lost(world):
    """A laptop that backed up, and is gone. Its words were written down."""
    home = world.sit_at("laptop")
    write(home, "from the laptop")
    words = vault.setup_vault(home / "primnox.db")
    vault.prepare(home / "primnox.db")
    backup.enable(home)
    return {"words": words, "id": state.load(home)["device_id"]}


def test_a_lost_computers_data_comes_back_on_a_new_one(world, lost):
    home = world.sit_at("new")
    write(home, "written before it was restored")
    db = home / "primnox.db"
    [found] = restore.listed(home)["backups"]
    assert found["id"] == lost["id"] and not found["this_computer"] and not found["newer"] and found["created_at"]

    restore.stage(lost["id"], f"  {lost['words'].upper()} ", home)
    assert read(home, None) == ["written before it was restored"], "nothing changes while the app is open"
    assert backup.view(state.load(home))["restore_from"] == found["created_at"]
    assert not list(home.glob(".primnox-backup-*")), "a plaintext copy was left on the disk"
    assert b"from the laptop" not in (home / "primnox.db.restore").read_bytes()

    key = vault.prepare(db)                                              # the next start
    assert key == vault.derive_key(lost["words"]) == vault.current_key()
    assert read(home, key) == ["from the laptop"]
    assert vault.state(db) == vault.ENCRYPTED and leftovers(home) == []
    assert backup.view(state.load(home))["restore_from"] is None
    assert vault.prepare(db) == key, "and the start after that is an ordinary one"


def test_the_new_computer_can_back_up_with_the_same_words(world, lost):
    home = world.sit_at("new")
    write(home, "x")
    restore.stage(lost["id"], lost["words"], home)
    vault.prepare(home / "primnox.db")
    backup.enable(home)
    both = restore.listed(home)["backups"]
    assert sorted(b["this_computer"] for b in both) == [False, True]


def test_a_computer_encrypted_with_other_words_takes_the_backups(world, lost):
    home = world.sit_at("new")
    db = home / "primnox.db"
    write(home, "other words")
    vault.setup_vault(db, keep_phrase=True)
    old = vault.prepare(db)
    vault.disable_vault(db)                          # and was about to be decrypted at the next start
    restore.stage(lost["id"], lost["words"], home)
    assert read(home, old) == ["other words"]
    key = vault.prepare(db)
    assert key != old and read(home, key) == ["from the laptop"]
    assert vault.state(db) == vault.ENCRYPTED, "the backup was decrypted because of what was there before it"
    assert vault.get_stored_phrase() is None, "the old words open nothing any more"


def test_the_wrong_words_change_nothing(world, lost):
    home = world.sit_at("new")
    write(home, "here")
    real = lost["words"].split()
    for words, says in ((vault.generate_mnemonic(), "don't open this backup"), ("one two three", "that is 3"),
                        (" ".join(["primnox", *real[1:]]), '"primnox" isn\'t one'), (" ".join([*real[1:], real[0]]), "")):
        with pytest.raises(backup.BackupError) as e:
            restore.stage(lost["id"], words, home)
        assert e.value.code == "wrong_words" and says in e.value.message
        assert words not in e.value.message
    assert leftovers(home) == [] and vault.prepare(home / "primnox.db") is None
    assert read(home, None) == ["here"]


def test_it_can_be_called_off(world, lost):
    home = world.sit_at("new")
    write(home, "here")
    restore.stage(lost["id"], lost["words"], home)
    restore.cancel(home)
    assert leftovers(home) == [] and backup.view(state.load(home))["restore_from"] is None
    assert vault.prepare(home / "primnox.db") is None and read(home, None) == ["here"]


def test_a_backup_from_a_newer_primnox_waits_for_the_update(world, lost, monkeypatch):
    home = world.sit_at("new")
    monkeypatch.setattr(storage_db, "SCHEMA_VERSION", storage_db.SCHEMA_VERSION - 1)
    assert restore.listed(home)["backups"][0]["newer"]
    with pytest.raises(backup.BackupError) as e:
        restore.stage(lost["id"], lost["words"], home)
    assert e.value.code == "newer_backup" and "Update Primnox" in e.value.message


def test_one_that_did_not_arrive_whole_is_refused(world, lost):
    home = world.sit_at("new")
    big = max(world.blobs, key=lambda k: len(world.blobs[k]))
    world.blobs[big] = world.blobs[big][:-5]
    with pytest.raises(backup.BackupError) as e:
        restore.stage(lost["id"], lost["words"], home)
    assert e.value.code == "damaged"


def test_no_backup_says_where_it_looked(world, lost):
    home = world.sit_at("new")
    world.__class__.repo = (404, {"message": "Not Found"})
    try:
        with pytest.raises(backup.BackupError) as e:
            restore.listed(home)
    finally:
        world.__class__.repo = (200, {"id": 5, "full_name": REPO, "private": True})
    assert e.value.code == "no_backup" and "@octo" in e.value.message


# ── a start that is cut off ──────────────────────────────────────────────────
@pytest.mark.parametrize("cut", ["the old one is away", "the new one is in place", "its key is saved"])
def test_a_crash_half_way_is_finished_at_the_next_start(world, lost, monkeypatch, cut):
    home = world.sit_at("new")
    db = home / "primnox.db"
    write(home, "here")
    restore.stage(lost["id"], lost["words"], home)

    class Cut(Exception):
        pass

    def stop(*a, **k):
        raise Cut

    with monkeypatch.context() as m:
        if cut == "the old one is away":
            real, calls = vault.os.replace, []
            m.setattr(vault.os, "replace", lambda a, b: (calls.append(a), real(a, b) if len(calls) == 1 else stop()))
        elif cut == "the new one is in place":
            m.setattr(vault, "_keychain_store", stop)
        else:
            m.setattr(vault, "_keychain_clear_phrase", stop)
        with pytest.raises(Cut):
            vault.prepare(db)
    key = vault.prepare(db)
    assert read(home, key) == ["from the laptop"] and leftovers(home) == []


def test_a_keychain_that_lost_the_key_leaves_the_data_that_was_here(world, lost, monkeypatch):
    home = world.sit_at("new")
    db = home / "primnox.db"
    write(home, "here")
    restore.stage(lost["id"], lost["words"], home)
    vault.os.replace(db, home / "primnox.db.old")                # cut off with the old one away
    vault._keychain_forget(vault._KEYRING_USER_RESTORE)
    assert vault.prepare(db) is None
    assert read(home, None) == ["here"] and leftovers(home) == []


def test_a_keychain_that_keeps_nothing_is_found_out_before_the_restart(world, lost, monkeypatch):
    home = world.sit_at("new")
    write(home, "here")
    monkeypatch.setattr(world.chains["new"], "set_password", lambda *a: None)
    with pytest.raises(backup.BackupError):
        restore.stage(lost["id"], lost["words"], home)
    assert leftovers(home) == []


# ── over HTTP ────────────────────────────────────────────────────────────────
def test_the_words_are_in_no_answer_and_no_log(world, lost, caplog):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from primnox2.account.routes import router
    home = world.sit_at("new")
    write(home, "here")
    caplog.set_level("DEBUG")
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as c:
        assert c.get("/account/backup/list").json()["backups"][0]["id"] == lost["id"]
        bad = c.post("/account/backup/restore", json={"id": "../main", "words": lost["words"]})
        assert bad.status_code == 422 and "Pick a backup" in bad.json()["detail"]["message"]
        good = c.post("/account/backup/restore", json={"id": lost["id"], "words": lost["words"]})
        assert good.status_code == 200 and good.json()["backup"]["restore_from"]
        assert c.post("/account/backup/restore/cancel").json()["backup"]["restore_from"] is None
    sent = "\n".join(str(r.url) + r.content.decode("utf-8", "replace") for r in world.gh.requests)
    for place in (bad.text, good.text, caplog.text, sent):
        assert lost["words"] not in place


def test_a_browser_using_this_pc_cannot_restore():
    from primnox2.remote import policy
    for method, path in (("GET", "/account/backup/list"), ("POST", "/account/backup/restore")):
        assert "on the PC itself" in policy.refused(method, path)
