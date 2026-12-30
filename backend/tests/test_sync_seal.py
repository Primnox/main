"""What the web sealed opens here, byte for byte (frontend/tests/pc-sync-seals.json; the other half is frontend/tests/webPcSync.test.ts)."""
import json
from pathlib import Path

import pytest

from primnox2.sync import seal

SEALS = json.loads((Path(__file__).resolve().parents[2] / "frontend" / "tests" / "pc-sync-seals.json").read_text(encoding="utf-8"))
WEB = SEALS["web"]


def test_the_built_in_passphrase_opens_the_webs_vault_and_its_records():
    key = seal.open_vault(WEB["standard"])
    assert seal.open_record(key, "conv", "conv_fixture-1", WEB["short"]) == SEALS["short"]
    assert seal.open_record(key, "turn", "turn_fixture-1", WEB["long"]) == SEALS["long"]
    assert seal.open_live(key, WEB["live"]) == {"p": 7}
    assert seal.fits(WEB["standard"], key) is True and seal.fits(WEB["own"], key) is False


def test_a_passphrase_of_their_own_and_the_24_words_open_the_same_key():
    with pytest.raises(seal.SealError):
        seal.open_vault(WEB["own"])
    key = seal.open_vault(WEB["own"], SEALS["passphrase"])
    assert seal.looks_like_words(SEALS["words"]) and not seal.looks_like_words(SEALS["passphrase"])
    assert seal.open_vault_with_words(WEB["own"], "  " + SEALS["words"].upper() + "\n") == key
    assert seal.open_record(key, "conv", "conv_fixture-1", WEB["own_short"]) == SEALS["short"]


def test_a_record_opens_only_as_what_it_is():
    key = seal.open_vault(WEB["standard"])
    for kind, rid, body in (("conv", "conv_2", WEB["short"]), ("turn", "conv_fixture-1", WEB["short"]), ("conv", "conv_fixture-1", WEB["long"]), ("conv", "conv_fixture-1", None), ("conv", "conv_fixture-1", "3.a.b")):
        with pytest.raises(seal.SealError):
            seal.open_record(key, kind, rid, body)
    with pytest.raises(seal.SealError):
        seal.open_record(b"x" * 32, "conv", "conv_fixture-1", WEB["short"])


def test_a_new_vault_opens_with_the_built_in_passphrase():
    key, row = seal.new_vault()
    assert seal.open_vault(row) == key and seal.fits(row, key) and seal.new_vault()[0] != key


def test_a_mark_says_nothing_of_what_it_marks():
    assert seal.mark(b"a" * 32, {"text": "Is vegetarian"}) != seal.mark(b"b" * 32, {"text": "Is vegetarian"})
    assert seal.mark(b"a" * 32, {"a": 1, "b": 2}) == seal.mark(b"a" * 32, {"b": 2, "a": 1})
