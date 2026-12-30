"""The account's tokens live in the OS keyring and nowhere else — and when there is no
keyring, only in memory for this run, never in a file."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from primnox2.account import tokens  # noqa: E402


class FakeKeyring:
    def __init__(self, fail_writes: bool = False):
        self.store: dict[tuple[str, str], str] = {}
        self.fail_writes = fail_writes

    def get_password(self, service, user):
        return self.store.get((service, user))

    def set_password(self, service, user, value):
        if self.fail_writes:
            raise RuntimeError("locked")
        self.store[(service, user)] = value

    def delete_password(self, service, user):
        self.store.pop((service, user), None)


SAMPLE = tokens.Tokens(access_token="ghu_abc", refresh_token="ghr_def",
                       access_expires_at=1_000.0, refresh_expires_at=2_000.0)


@pytest.fixture(autouse=True)
def _reset():
    tokens.forget_memory()
    yield
    tokens.forget_memory()


def test_round_trips_through_the_keyring(monkeypatch):
    kr = FakeKeyring()
    monkeypatch.setattr(tokens, "_keyring", lambda: kr)
    assert tokens.save(SAMPLE) is True
    assert list(kr.store) == [(tokens.SERVICE, tokens.SUPABASE)]
    assert tokens.load() == SAMPLE
    assert tokens.persisted() is True


def test_no_keyring_keeps_tokens_in_memory_only(monkeypatch):
    monkeypatch.setattr(tokens, "_keyring", lambda: None)
    assert tokens.save(SAMPLE) is False
    assert tokens.load() == SAMPLE
    assert tokens.persisted() is False


def test_a_keyring_that_refuses_the_write_falls_back_to_memory(monkeypatch):
    monkeypatch.setattr(tokens, "_keyring", lambda: FakeKeyring(fail_writes=True))
    assert tokens.save(SAMPLE) is False
    assert tokens.load() == SAMPLE


def test_clear_removes_every_copy(monkeypatch):
    kr = FakeKeyring()
    monkeypatch.setattr(tokens, "_keyring", lambda: kr)
    tokens.save(SAMPLE)
    tokens.clear()
    assert kr.store == {}
    assert tokens.load() is None


def test_tokens_repr_never_shows_the_secrets():
    text = repr(SAMPLE) + str(SAMPLE)
    assert "ghu_abc" not in text and "ghr_def" not in text


def test_the_two_slots_never_touch_each_other(monkeypatch):
    kr = FakeKeyring()
    monkeypatch.setattr(tokens, "_keyring", lambda: kr)
    github_pair = SAMPLE
    session = tokens.Tokens(access_token="sb_access", refresh_token="sb_refresh")
    tokens.save(github_pair, tokens.GITHUB)
    tokens.save(session, tokens.SUPABASE)
    assert sorted(user for _svc, user in kr.store) == [tokens.GITHUB, tokens.SUPABASE]
    tokens.forget_memory()                                    # a fresh process reads the keyring
    assert tokens.load(tokens.GITHUB) == github_pair and tokens.load(tokens.SUPABASE) == session
    tokens.clear(tokens.GITHUB)
    assert tokens.load(tokens.GITHUB) is None and tokens.load(tokens.SUPABASE) == session
