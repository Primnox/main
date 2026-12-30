"""The seal on a record, and the key that opens it: the web's own, in Python.

What frontend/src/web/engine/seal.ts and web/client/src/crypto do, byte for byte, because each side has to open what the
other sealed (tests/test_sync_seal.py checks this against records that the web's code made).

    a passphrase --Argon2id--> a key that opens the data key --AES-256-GCM--> every record

Most accounts have no passphrase of their own: the vault is then made with a built-in one, which is no secret, and Primnox
could open what lies there. Somebody who set their own is asked for it once on this PC, and Primnox can't. The data key
stays in the keychain of the operating system, never in primnox.db and never in an answer of this backend.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import unicodedata
import zlib

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# frontend/src/web/engine/session.ts: the passphrase of an account that has none of its own, and its cheap derivation.
STANDARD_PASSPHRASE = "primnox-beta-vault"
STANDARD_COST = {"alg": "argon2id", "m": 1024, "t": 1, "p": 1}

_DEK = b"primnox-web/dek/v1"
_DEK_RECOVERY = b"primnox-web/dek-recovery/v1"
_RECOVERY_INFO = b"primnox-web/recovery-kek/v1"
_KEYS = b"vault:provider-keys/v1"
_LIVE = b"pnx/live/v1"
# Below this, deflate's header costs more than it saves.
_COMPRESS_FROM = 512
# A record is 512 KB at most, sealed. What it opens to is bounded too: a few KB of deflate can say gigabytes.
_MOST_OPENED = 64 * 1024 * 1024
# The vault row comes from a server: its cost is not to take this PC down. The web's own is 19 MB.
_MOST_KDF_KIB, _MOST_KDF_ROUNDS = 1024 * 1024, 16


class SealError(Exception):
    """Not sealed with this key, or not for this place."""


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _unb64(text) -> bytes:
    try:
        return base64.b64decode(text, validate=True)
    except Exception:
        raise SealError("not base64") from None


def _json(value) -> bytes:
    # As JSON.stringify writes it: no spaces, letters as they are. A lone surrogate can't be UTF-8: a browser writes it
    # as the replacement character, and so does this.
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")


# ── one box ──────────────────────────────────────────────────────────────────
def _box(key: bytes, plain: bytes, aad: bytes) -> dict:
    iv = os.urandom(12)
    return {"v": 1, "alg": "A256GCM", "iv": _b64(iv), "ct": _b64(AESGCM(key).encrypt(iv, plain, aad))}


def _unbox(key: bytes, box, aad: bytes) -> bytes:
    if not isinstance(box, dict) or box.get("v") != 1 or box.get("alg") != "A256GCM":
        raise SealError("not a sealed box")
    iv = _unb64(box.get("iv"))
    if len(iv) != 12:
        raise SealError("not a sealed box")
    try:
        return AESGCM(key).decrypt(iv, _unb64(box.get("ct")), aad)
    except InvalidTag:
        raise SealError("wrong key") from None


# ── one record ───────────────────────────────────────────────────────────────
def _seal(key: bytes, value, aad: bytes) -> str:
    plain, v = _json(value), "1"
    if len(plain) >= _COMPRESS_FROM:
        squeeze = zlib.compressobj(6, zlib.DEFLATED, -15)
        packed = squeeze.compress(plain) + squeeze.flush()
        if len(packed) < len(plain):
            plain, v = packed, "2"
    iv = os.urandom(12)
    return f"{v}.{_b64(iv)}.{_b64(AESGCM(key).encrypt(iv, plain, aad))}"


def _open(key: bytes, body, aad: bytes):
    v, _, rest = str(body or "").partition(".")
    iv, _, ct = rest.partition(".")
    if v not in ("1", "2") or not iv or not ct:
        raise SealError("not a sealed record")
    plain = _unbox(key, {"v": 1, "alg": "A256GCM", "iv": iv, "ct": ct}, aad)
    try:
        if v == "2":
            loosen = zlib.decompressobj(-15)
            plain = loosen.decompress(plain, _MOST_OPENED)
            if loosen.unconsumed_tail:
                raise SealError("too large")
        return json.loads(plain.decode("utf-8", "replace"))
    except (zlib.error, ValueError):
        raise SealError("damaged") from None


def _of(kind: str, record_id: str) -> bytes:
    return f"pnx/rec/v1|{kind}|{record_id}".encode()


def seal_record(key: bytes, kind: str, record_id: str, value) -> str:
    return _seal(key, value, _of(kind, record_id))


def open_record(key: bytes, kind: str, record_id: str, body: str):
    return _open(key, body, _of(kind, record_id))


def seal_live(key: bytes, value) -> str:
    return _seal(key, value, _LIVE)


def open_live(key: bytes, body: str):
    return _open(key, body, _LIVE)


def mark(key: bytes, value) -> str:
    """What a record says, as a mark that shows only whether it still says the same. Keyed: a plain hash of "Is vegetarian"
    can be guessed at by anybody who has the file."""
    own = hmac.new(key, b"primnox/sync/mark/v1", hashlib.sha256).digest()
    return hmac.new(own, json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8", "replace"),
                    hashlib.sha256).hexdigest()[:32]


def name_of(key: bytes) -> str:
    """Which key this is, without saying it."""
    return mark(key, "this key")


# ── the vault: the row that holds the data key ───────────────────────────────
def _from_passphrase(passphrase: str, kdf) -> bytes:
    if not isinstance(kdf, dict) or kdf.get("alg") != "argon2id":
        raise SealError("unknown key derivation")
    try:
        m, t, p = int(kdf["m"]), int(kdf["t"]), int(kdf["p"])
    except (KeyError, TypeError, ValueError):
        raise SealError("unknown key derivation") from None
    if not (8 <= m <= _MOST_KDF_KIB and 1 <= t <= _MOST_KDF_ROUNDS and 1 <= p <= 16):
        raise SealError("unknown key derivation")
    return Argon2id(salt=_unb64(kdf.get("saltB64")), length=32, iterations=t, lanes=p, memory_cost=m).derive(
        unicodedata.normalize("NFKC", passphrase).encode("utf-8"))


def open_vault(row: dict, passphrase: str = STANDARD_PASSPHRASE) -> bytes:
    """The data key, or SealError when that isn't the passphrase."""
    key = _unbox(_from_passphrase(passphrase, row.get("kdf")), row.get("wrapped_dek"), _DEK)
    if len(key) != 32:
        raise SealError("not a data key")
    return key


_SPACES = re.compile(r"\s+")


def words(text: str) -> str:
    return _SPACES.sub(" ", unicodedata.normalize("NFKD", text or "").strip().lower())


def looks_like_words(text: str) -> bool:
    return len(words(text).split(" ")) == 24


def _entropy(said: "list[str]") -> bytes:
    """BIP-39 backwards: 24 words are 256 bits and 8 of a checksum. storage/vault.py has it for its 12."""
    from ..storage.vault import load_wordlist
    place = {w: i for i, w in enumerate(load_wordlist())}
    if len(said) != 24 or any(w not in place for w in said):
        raise SealError("not recovery words")
    bits = "".join(f"{place[w]:011b}" for w in said)
    entropy = int(bits[:256], 2).to_bytes(32, "big")
    if bits[256:] != f"{hashlib.sha256(entropy).digest()[0]:08b}":
        raise SealError("not recovery words")
    return entropy


def open_vault_with_words(row: dict, text: str) -> bytes:
    """With the 24 recovery words, for somebody who has forgotten the passphrase."""
    if not row.get("wrapped_dek_recovery") or not row.get("recovery_salt_b64"):
        raise SealError("no recovery words")
    entropy = _entropy(words(text).split(" "))
    own = HKDF(algorithm=hashes.SHA256(), length=32, salt=_unb64(row["recovery_salt_b64"]), info=_RECOVERY_INFO).derive(entropy)
    key = _unbox(own, row["wrapped_dek_recovery"], _DEK_RECOVERY)
    if len(key) != 32:
        raise SealError("not a data key")
    return key


def fits(row: dict, key: bytes) -> "bool | None":
    """Is this kept key still that vault's? "Start over" on the web makes another one. The keys of the person's own models are
    sealed with it, and are in nearly every vault, an empty list too. None: this vault has none, so nobody can tell."""
    if not row.get("keys_ct"):
        return None
    try:
        _unbox(key, row["keys_ct"], _KEYS)
        return True
    except SealError:
        return False


def new_vault() -> "tuple[bytes, dict]":
    """For an account that was never opened on the web: the vault that a browser would make there (session.ts
    createStandard), so that the first browser finds it and opens it by itself."""
    key = os.urandom(32)
    kdf = {**STANDARD_COST, "saltB64": _b64(os.urandom(16))}
    return key, {"kdf": kdf, "wrapped_dek": _box(_from_passphrase(STANDARD_PASSPHRASE, kdf), key, _DEK),
                 "wrapped_dek_recovery": None, "recovery_salt_b64": None,
                 "keys_ct": _box(key, _json({"v": 3, "profiles": [], "active": None}), _KEYS), "key_version": 1}
