"""Saved passwords: what the user asked Primnox to remember that must stay secret.

"Remember my wifi password is chai2024" is a fair thing to ask, and refusing it
sends people to a sticky note. But memory is replayed into every prompt, so a
password kept there is handed to every model call from then on. So the value is
split from the fact: memory keeps "The user's wifi password is [saved
securely]", and the value goes here, sealed with AES-256-GCM (the cipher the
vault uses), one nonce per item, bound to its row by id. The model never sees
a value; `show_secret` puts it in a card in front of the user instead.

The key, so nobody has to turn anything on:
  - with the 12-word recovery phrase set up (storage/vault.py), the key is
    derived from the phrase with its own salt, so the same phrase that opens
    the database and the GitHub backup opens these on any PC;
  - without one, a random key kept in the OS keychain: protected by being
    signed in to Windows, and lost with this PC. That is said at the moment of
    saving, with the way out (set up the phrase), and when the phrase is set up
    everything is resealed under it.
  - a keychain that cannot be read (some Linux setups) falls back to a key
    file readable only by this user, and says so ("file").

A check value sealed under the current key lets a typed phrase be verified
before it replaces anything.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets as _random
import stat
import time
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ..ids import new_id
from ..storage import db

PLACEHOLDER = "[saved securely]"
_SALT = b"primnox2-locked"          # distinct from the vault's and the backup's
_CHECK = b"primnox-locked-check"
_SERVICE = "primnox2-vault"
_KEY_NAME = "locked-key"
_KIND_NAME = "locked-kind"
_STOP = {"my", "the", "a", "an", "of", "for", "to", "is", "what", "whats", "s", "user", "users",
         "saved", "securely", "please", "show", "me", "tell", "your"}


class Locked(Exception):
    """The items exist but this PC holds no key for them."""


# ── Keychain (patched in tests) ──────────────────────────────────────────────
def _key_file() -> Path:
    from .. import paths
    try:
        return paths.root() / "locked.key"
    except Exception:
        return Path(os.getenv("PRIMNOX2_HOME", ".")) / "locked.key"


def _kc_get(name: str) -> str | None:
    try:
        import keyring
        value = keyring.get_password(_SERVICE, name)
        if value is not None:
            return value
    except Exception:
        pass
    f = _key_file().with_suffix(f".{name}")
    return f.read_text().strip() if f.exists() else None


def _kc_set(name: str, value: str) -> None:
    try:
        import keyring
        keyring.set_password(_SERVICE, name, value)
        if keyring.get_password(_SERVICE, name) == value:
            return
    except Exception:
        pass
    f = _key_file().with_suffix(f".{name}")
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(value)
    os.chmod(f, stat.S_IRUSR | stat.S_IWUSR)
    _kc_set.used_file = True  # type: ignore[attr-defined]


def _kc_del(name: str) -> None:
    try:
        import keyring
        keyring.delete_password(_SERVICE, name)
    except Exception:
        pass
    f = _key_file().with_suffix(f".{name}")
    if f.exists():
        f.unlink()


# ── Keys ─────────────────────────────────────────────────────────────────────
def derive_from_phrase(mnemonic: str) -> bytes:
    normalized = " ".join(mnemonic.strip().lower().split())
    return hashlib.pbkdf2_hmac("sha512", normalized.encode("utf-8"), _SALT, 600_000, dklen=32)


def _seal(key: bytes, plaintext: bytes, aad: bytes) -> tuple[bytes, bytes]:
    nonce = _random.token_bytes(12)
    return nonce, AESGCM(key).encrypt(nonce, plaintext, aad)


def _open(key: bytes, nonce: bytes, ciphertext: bytes, aad: bytes) -> bytes:
    return AESGCM(key).decrypt(nonce, ciphertext, aad)


def _meta(name: str) -> bytes | None:
    row = db.connect().execute("SELECT value FROM locked_meta WHERE key = ?", (name,)).fetchone()
    return bytes(row["value"]) if row else None


def _set_meta(c, name: str, value: bytes) -> None:
    c.execute("INSERT INTO locked_meta (key, value) VALUES (?, ?)"
              " ON CONFLICT(key) DO UPDATE SET value = excluded.value", (name, value))


def _count() -> int:
    return db.connect().execute("SELECT COUNT(*) AS n FROM locked_items").fetchone()["n"]


def _install(key: bytes, kind: str) -> None:
    """Make `key` the current one: keychain, and the check value."""
    nonce, ct = _seal(key, _CHECK, b"check")
    with db.tx() as c:
        _set_meta(c, "check", nonce + ct)
        _set_meta(c, "kind", kind.encode())
    _kc_set(_KEY_NAME, key.hex())
    _kc_set(_KIND_NAME, kind)


def _verifies(key: bytes) -> bool:
    blob = _meta("check")
    if blob is None:
        return True
    try:
        return _open(key, blob[:12], blob[12:], b"check") == _CHECK
    except Exception:
        return False


def _key() -> bytes:
    stored = _kc_get(_KEY_NAME)
    if stored:
        key = bytes.fromhex(stored)
        if _verifies(key):
            return key
    # Nothing usable in the keychain. The vault's phrase may be: then the key
    # is the phrase's, as it would be on any PC with that phrase.
    from ..storage import vault
    phrase = vault.get_stored_phrase()
    if phrase:
        key = derive_from_phrase(phrase)
        if _verifies(key):
            _install(key, "phrase")
            return key
    if _count() == 0 and _meta("check") is None:
        key = _random.token_bytes(32)
        _install(key, "device")
        return key
    raise Locked("Your saved passwords are locked on this PC. Enter your 12-word recovery phrase "
                 "(Settings › Privacy & Security) to open them.")


def can_open() -> bool:
    """Whether this PC holds a key that opens the saved items."""
    try:
        _key()
        return True
    except Locked:
        return False


def protection() -> str:
    """'phrase' (recoverable anywhere with the 12 words), 'device' (this PC's
    keychain only), 'file' (a key file on this PC), or 'none' (nothing saved)."""
    if _count() == 0:
        return "none"
    kind = (_meta("kind") or b"device").decode()
    if kind == "device" and getattr(_kc_set, "used_file", False):
        return "file"
    return kind


# ── Items ────────────────────────────────────────────────────────────────────
def save(label: str, value: str, *, conversation_id: str | None = None) -> dict:
    if not value:
        raise ValueError("nothing to save")
    key = _key()
    label = label[:300]
    now = int(time.time() * 1000)
    # The same fact said again with a new value ("my locker code is 5521 now")
    # is a correction: the item keeps its place and takes the new value.
    row = db.connect().execute("SELECT id FROM locked_items WHERE label = ?", (label,)).fetchone()
    item_id = row["id"] if row else new_id("lock")
    nonce, ct = _seal(key, value.encode("utf-8"), item_id.encode())
    with db.tx() as c:
        if row:
            c.execute("UPDATE locked_items SET nonce = ?, ciphertext = ?, created_at = ? WHERE id = ?",
                      (nonce, ct, now, item_id))
        else:
            c.execute("INSERT INTO locked_items (id,label,nonce,ciphertext,conversation_id,created_at)"
                      " VALUES (?,?,?,?,?,?)", (item_id, label, nonce, ct, conversation_id, now))
    return {"id": item_id, "label": label, "created_at": now, "protection": protection()}


def list_items() -> list[dict]:
    rows = db.connect().execute(
        "SELECT id, label, created_at FROM locked_items ORDER BY created_at DESC")
    return [dict(r) for r in rows]


def reveal(item_id: str) -> str:
    row = db.connect().execute("SELECT nonce, ciphertext FROM locked_items WHERE id = ?",
                               (item_id,)).fetchone()
    if row is None:
        raise KeyError(item_id)
    key = _key()
    return _open(key, bytes(row["nonce"]), bytes(row["ciphertext"]), item_id.encode()).decode("utf-8")


def delete(item_id: str) -> None:
    with db.tx() as c:
        if c.execute("DELETE FROM locked_items WHERE id = ?", (item_id,)).rowcount == 0:
            raise KeyError(item_id)


def export() -> list[dict]:
    return [{"label": i["label"], "value": reveal(i["id"])} for i in list_items()]


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", (text or "").lower()) if w not in _STOP}


def find(query: str) -> dict | None:
    """The saved item that best matches what the user asked for, or None."""
    want = _words(query)
    if not want:
        return None
    best, best_score = None, 0.0
    for item in list_items():
        have = _words(item["label"])
        score = len(want & have) / len(want)
        if score > best_score:
            best, best_score = item, score
    return best if best_score >= 0.5 else None


# ── The phrase ───────────────────────────────────────────────────────────────
def _reseal(old: bytes, new: bytes) -> None:
    rows = db.connect().execute("SELECT id, nonce, ciphertext FROM locked_items").fetchall()
    opened = [(r["id"], _open(old, bytes(r["nonce"]), bytes(r["ciphertext"]), r["id"].encode())) for r in rows]
    with db.tx() as c:
        for item_id, plaintext in opened:
            nonce, ct = _seal(new, plaintext, item_id.encode())
            c.execute("UPDATE locked_items SET nonce = ?, ciphertext = ? WHERE id = ?", (nonce, ct, item_id))


def reseal_under_phrase(mnemonic: str) -> None:
    """When the recovery phrase is set up: from now on the phrase opens these."""
    new = derive_from_phrase(mnemonic)
    if _count():
        _reseal(_key(), new)
    _install(new, "phrase")


def recover(mnemonic: str) -> int:
    """On a PC whose keychain has no key: the phrase opens them. Returns how
    many items it opened. ValueError for a phrase that does not."""
    key = derive_from_phrase(mnemonic)
    if not _verifies(key):
        raise ValueError("That phrase does not open these passwords. Check the 12 words and their order.")
    _install(key, "phrase")
    return _count()
