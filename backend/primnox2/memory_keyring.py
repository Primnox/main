"""A keyring that keeps nothing, for a Primnox started to test or film something.

PRIMNOX2_HOME gives such a run a data folder of its own, but the operating
system's keyring is one for the whole computer: on 2026-12-17 a test run saved a
pretend key for "OpenRouter" and it replaced the owner's real one. With
PRIMNOX2_KEYRING=memory every secret lives and dies with the process.
"""
from __future__ import annotations

import keyring
from keyring.backend import KeyringBackend
from keyring.errors import PasswordDeleteError


class MemoryKeyring(KeyringBackend):
    priority = 0.1

    def __init__(self) -> None:
        super().__init__()
        self._kept: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> "str | None":
        return self._kept.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self._kept[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if self._kept.pop((service, username), None) is None:
            raise PasswordDeleteError("not saved")


def use() -> None:
    keyring.set_keyring(MemoryKeyring())
