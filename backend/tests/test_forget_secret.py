"""Deleting a secret: "nothing was stored" is fine, a keychain that refuses is not."""
import pytest
from keyring.errors import KeyringLocked, PasswordDeleteError

from primnox2.settings import models


class _Keychain:
    def __init__(self, exc=None):
        self.exc = exc
        self.deleted = []

    def delete_password(self, service, user):
        if self.exc:
            raise self.exc
        self.deleted.append((service, user))


def test_deleted_is_gone():
    kr = _Keychain()
    assert models.forget_secret(kr, "s", "u") and kr.deleted == [("s", "u")]


def test_never_stored_counts_as_gone():
    assert models.forget_secret(_Keychain(PasswordDeleteError("none")), "s", "u")


@pytest.mark.parametrize("exc", [KeyringLocked("locked"), OSError("access denied")])
def test_a_refusal_is_not_gone(exc, caplog):
    assert not models.forget_secret(_Keychain(exc), "s", "u")
    assert "may still be there" in caplog.text


def test_clearing_a_key_says_when_it_stayed(monkeypatch):
    monkeypatch.setattr(models, "_keyring", lambda: _Keychain(KeyringLocked("locked")))
    assert models.set_key("OpenRouter", "") is False
