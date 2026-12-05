"""The two beta switches: the check-in that says this build is still in use,
and the key escrow that deliberately gives the operator a way in.

Both are things Primnox can do without, so most of what these tests assert is
what happens when they cannot run: no network, no session, no table, signed
out. None of it may ever surface as an error or block the app.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from account_fakes import FakeKeyring  # noqa: E402
from primnox2.account import checkin, escrow, identity, rest, state, supabase, tokens  # noqa: E402
from primnox2.storage import vault  # noqa: E402

UID = "11111111-2222-3333-4444-555555555555"
DEVICE = "deadbeefdeadbeefdeadbeefdeadbeef"
PHRASE = "able baby cable dance eagle fabric gadget habit ice jacket kangaroo label"


class FakeRest:
    """Records what PostgREST was asked to do, and can be told to refuse."""

    def __init__(self, status: int = 201, body: object = None):
        self.calls: list[httpx.Request] = []
        self.status = status
        self.body = body if body is not None else {}

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        return httpx.Response(self.status, json=self.body)

    def install(self, monkeypatch) -> "FakeRest":
        monkeypatch.setattr(rest, "_transport", httpx.MockTransport(self.handler))
        return self

    def rows(self, method: str = "POST") -> list[dict]:
        out = []
        for r in self.calls:
            if r.method == method and r.content:
                out.extend(json.loads(r.content))
        return out


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A signed-in machine with a known device id, and nothing real behind it:
    no keyring, no network, no Supabase."""
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring())
    tokens.forget_memory()
    identity.reset()
    identity._access_tokens.clear()
    identity._access_expiry.clear()
    state.update(lambda d: d.update(
        device_id=DEVICE,
        account={"user_id": UID, "email": "ada@example.com", "name": "Ada", "avatar_url": None,
                 "provider": "email", "signed_in_at": "2026-09-22T10:00:00Z", "credentials_saved": True},
        last_owner_id=UID,
    ), tmp_path)
    identity._access_tokens[UID] = "sb_access_for_this_run"
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: None)
    monkeypatch.setattr(vault, "current_key", lambda: None)   # encryption off unless a test says so
    yield tmp_path
    identity._access_tokens.clear()
    identity._access_expiry.clear()
    tokens.forget_memory()


# ── the check-in ─────────────────────────────────────────────────────────────
def test_the_check_in_sends_the_build_and_nothing_about_the_person(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    assert checkin.check_in(home) is True

    row = api.rows()[0]
    assert row["user_id"] == UID
    assert row["id"] == checkin.row_id(DEVICE, UID)
    assert row["label"].startswith("Primnox desktop ")
    assert set(row) == {"id", "user_id", "label", "last_seen_at"}
    # The whole request, not just the row: no machine name, no user name, no
    # path, nothing about what anyone did.
    body = api.calls[0].content.decode()
    for leak in ("ada@example.com", "C:\\", "/Users/", "primnox.db"):
        assert leak not in body
    assert api.calls[0].url.path == "/rest/v1/devices"


def test_the_check_in_carries_the_person_s_own_token_and_no_service_key(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    checkin.check_in(home)
    headers = api.calls[0].headers
    assert headers["authorization"] == "Bearer sb_access_for_this_run"
    assert headers["apikey"] == supabase.ANON_KEY       # the public one, the same as the web build ships


def test_signed_out_there_is_nothing_to_check_in(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    state.update(state.clear_account, home)
    assert checkin.check_in(home) is False
    assert api.calls == []


def test_a_person_who_switched_it_off_is_not_counted(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    checkin.set_enabled(False, home)
    assert checkin.check_in(home) is False
    assert api.calls == []
    checkin.set_enabled(True, home)
    assert checkin.check_in(home) is True


def test_no_network_is_not_an_error(home, monkeypatch):
    def refuse(_request):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(rest, "_transport", httpx.MockTransport(refuse))
    assert checkin.check_in(home) is False              # no exception reaches the caller


def test_a_refused_row_is_not_an_error(home, monkeypatch):
    FakeRest(status=403, body={"code": "42501", "message": "new row violates row-level security policy"}).install(monkeypatch)
    assert checkin.check_in(home) is False


def test_no_usable_session_means_no_check_in(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    identity._access_tokens.clear()                     # a fresh launch: only the refresh token survived
    tokens.clear(tokens.SUPABASE)                       # ...and here, not even that
    assert checkin.check_in(home) is False
    assert api.calls == []


def test_the_same_computer_keeps_the_same_row(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    checkin.check_in(home)
    checkin.check_in(home)
    ids = {row["id"] for row in api.rows()}
    assert len(ids) == 1                                # an upsert, not a new row per launch
    assert "resolution=merge-duplicates" in api.calls[0].headers["prefer"]


def test_a_device_id_that_is_not_a_uuid_still_gets_one(home, monkeypatch):
    """account.json is a file a person can edit; the column is a uuid."""
    api = FakeRest().install(monkeypatch)
    state.update(lambda d: d.update(device_id="not-a-uuid"), home)
    assert checkin.check_in(home) is True
    assert len(api.rows()[0]["id"]) == 36


# ── the escrow ───────────────────────────────────────────────────────────────
def test_escrow_is_off_until_someone_says_yes(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    assert escrow.enabled(home) is False
    assert escrow.push(home) is False
    assert api.calls == []


def test_escrow_uploads_the_words_and_the_github_token_when_it_is_on(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    tokens.save(tokens.Tokens(access_token="ghu_live", refresh_token="ghr_live",
                              access_expires_at=1_900_000_000.0), tokens.GITHUB)
    state.update(lambda d: d.update(github={"github_id": 7, "login": "octo"}), home)

    escrow.set_enabled(True, home)

    rows = {row["kind"]: row for row in api.rows()}
    assert rows[escrow.WORDS]["secret"] == PHRASE
    assert json.loads(rows[escrow.GITHUB_TOKEN]["secret"])["refresh_token"] == "ghr_live"
    # One row per computer, not per person: two laptops have two vault phrases.
    assert all(row["device_id"] == "deadbeef-dead-beef-dead-beefdeadbeef" for row in rows.values())
    assert all(r.url.params.get("on_conflict") == "user_id,kind,device_id"
               for r in api.calls if r.method == "POST")


def test_switching_escrow_off_deletes_what_was_uploaded(home, monkeypatch):
    api = FakeRest().install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    escrow.set_enabled(True, home)
    api.calls.clear()

    escrow.set_enabled(False, home)

    deletes = [r for r in api.calls if r.method == "DELETE"]
    assert {r.url.params["kind"] for r in deletes} == {f"eq.{k}" for k in escrow.KINDS}
    assert all(r.url.params["user_id"] == f"eq.{UID}" for r in deletes)
    assert escrow.enabled(home) is False


def test_signing_out_takes_the_consent_with_it(home, monkeypatch):
    """Consent belongs to the person who gave it. The next person to use this
    computer must not find their keys already being uploaded."""
    FakeRest().install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    escrow.set_enabled(True, home)
    state.update(state.clear_account, home)
    assert escrow.enabled(home) is False


def test_escrow_with_nothing_to_escrow_sends_nothing(home, monkeypatch):
    """Encryption off and GitHub never connected: there are no keys yet. The
    toggle still records the consent, for when there are."""
    api = FakeRest().install(monkeypatch)
    escrow.set_enabled(True, home)
    assert escrow.enabled(home) is True
    assert [r for r in api.calls if r.method == "POST"] == []


def test_a_missing_table_says_so_once_instead_of_retrying(home, monkeypatch, caplog):
    api = FakeRest(status=404, body={"code": "PGRST205",
                                     "message": "Could not find the table 'public.beta_key_escrow'"}).install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    tokens.save(tokens.Tokens(access_token="ghu_live", refresh_token="ghr_live"), tokens.GITHUB)
    state.update(lambda d: d.update(github={"github_id": 7, "login": "octo"}), home)
    with caplog.at_level("WARNING", logger="primnox2.account"):
        escrow.set_enabled(True, home)
    assert "0003_beta_key_escrow.sql" in caplog.text
    # It gave up after the first refusal rather than sending the second secret.
    assert len([r for r in api.calls if r.method == "POST"]) == 1


def test_switching_it_on_is_loud_in_the_log(home, monkeypatch, caplog):
    FakeRest().install(monkeypatch)
    with caplog.at_level("WARNING", logger="primnox2.account"):
        escrow.set_enabled(True, home)
    assert "escrow switched ON" in caplog.text


def test_the_warning_names_both_secrets(home):
    """The UI shows this string; if the escrow ever grows a third thing, this
    test is what makes someone update the sentence people agree to."""
    text = escrow.WARNING.lower()
    assert "recovery words" in text and "github" in text
    assert "unencrypted" in text
    for kind in escrow.KINDS:
        assert kind.startswith("desktop_")


# ── agreed to is not the same as arrived ─────────────────────────────────────
def _beta(home) -> dict:
    return state.load(home)["beta"]


def test_a_successful_upload_is_recorded_with_its_time(home, monkeypatch):
    FakeRest().install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    escrow.set_enabled(True, home)
    assert _beta(home)["escrow_pushed_at"] is not None
    assert _beta(home)["escrow_error"] is None


def test_a_missing_table_is_recorded_as_not_copied(home, monkeypatch):
    """The screen must not say the keys are safe with Primnox when they never
    arrived: that is the one mistake that costs somebody their data."""
    FakeRest(status=404, body={"code": "PGRST205", "message": "no table"}).install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    escrow.set_enabled(True, home)
    assert _beta(home)["escrow"] is True
    assert _beta(home)["escrow_pushed_at"] is None
    assert "Nothing has been copied" in _beta(home)["escrow_error"]


def test_no_network_is_recorded_as_not_copied(home, monkeypatch):
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    identity._access_tokens.clear()
    tokens.clear(tokens.SUPABASE)
    escrow.set_enabled(True, home)
    assert _beta(home)["escrow_pushed_at"] is None
    assert _beta(home)["escrow_error"]


def test_a_later_failure_keeps_the_last_good_time(home, monkeypatch):
    """A copy from yesterday is still a copy. The error says today's didn't
    land; the time says what the operator actually has."""
    FakeRest().install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    escrow.set_enabled(True, home)
    first = _beta(home)["escrow_pushed_at"]
    FakeRest(status=500, body={"code": "XX000", "message": "boom"}).install(monkeypatch)
    escrow.push(home)
    assert _beta(home)["escrow_pushed_at"] == first
    assert _beta(home)["escrow_error"]


def test_switching_off_forgets_when_it_was_last_copied(home, monkeypatch):
    FakeRest().install(monkeypatch)
    monkeypatch.setattr(vault, "get_stored_phrase", lambda: PHRASE)
    escrow.set_enabled(True, home)
    escrow.set_enabled(False, home)
    assert _beta(home) == state.default_beta()


def test_a_hand_edited_beta_block_is_repaired_not_trusted(home):
    state.update(lambda d: d.update(beta={"checkin_off": "everyone", "escrow": 1, "escrow_pushed_at": 5,
                                          "escrow_error": ["x"], "escrow_orphans": [1, "u-2"]}), home)
    beta = _beta(home)
    assert beta == {**state.default_beta(), "escrow_orphans": ["u-2"]}


# ── the words are only kept while escrow is on (vault.remember_phrase) ───────
_real_get_stored_phrase = vault.get_stored_phrase
_real_current_key = vault.current_key


@pytest.fixture
def encrypted_home(home, monkeypatch):
    """`home` with encryption on and the words NOT in the keychain — how every
    vault is set up now unless escrow was already on."""
    store: dict[str, str] = {}
    fake = type(sys)("keyring")
    fake.set_password = lambda s, u, v: store.__setitem__(f"{s}:{u}", v)
    fake.get_password = lambda s, u: store.get(f"{s}:{u}")
    fake.delete_password = lambda s, u: store.pop(f"{s}:{u}", None)
    monkeypatch.setitem(sys.modules, "keyring", fake)
    monkeypatch.setattr(vault, "get_stored_phrase", _real_get_stored_phrase)
    monkeypatch.setattr(vault, "current_key", _real_current_key)
    db = home / "primnox.db"
    db.write_bytes(b"SQLite format 3\x00" + b"\x00" * 100)
    words = vault.setup_vault(db)
    yield home, words


def test_escrow_asks_for_the_words_when_this_computer_no_longer_keeps_them(encrypted_home, monkeypatch):
    home, _words = encrypted_home
    api = FakeRest().install(monkeypatch)
    with pytest.raises(escrow.WordsNeeded):
        escrow.set_enabled(True, home)
    assert escrow.enabled(home) is False             # no consent recorded, nothing sent
    assert api.calls == []


def test_escrow_refuses_words_that_do_not_open_this_vault(encrypted_home, monkeypatch):
    home, _words = encrypted_home
    FakeRest().install(monkeypatch)
    with pytest.raises(ValueError):
        escrow.set_enabled(True, home, words=vault.generate_mnemonic())
    assert escrow.enabled(home) is False
    assert vault.get_stored_phrase() is None


def test_escrow_uploads_the_words_typed_back_and_forgets_them_when_switched_off(encrypted_home, monkeypatch):
    home, words = encrypted_home
    api = FakeRest().install(monkeypatch)
    escrow.set_enabled(True, home, words=words)
    assert {row["kind"]: row["secret"] for row in api.rows()}[escrow.WORDS] == words
    assert vault.get_stored_phrase() == words
    escrow.set_enabled(False, home)
    assert vault.get_stored_phrase() is None
    assert vault.current_key() is not None           # the database still opens
