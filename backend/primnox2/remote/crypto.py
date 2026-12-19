"""The seal on remote control's links.

Who may connect is settled by the account: the relay joins a browser to a PC
only when both are signed in to the same Primnox account, and only while
remote control is switched on at the PC. What this file adds is that the relay
carries every frame without being able to read it.

A link starts with a hello each way, in the clear: a fresh P-256 public key
and 16 random bytes from each side. Each side combines its own private key
with the other's public key (ECDH) into a secret nobody watching the hellos
can work out, and derives one AES-256-GCM key per direction from it and both
nonces. Every link has keys of its own, thrown away when it closes. Frames
carry a counter as their IV and must arrive in order: a frame replayed,
dropped or moved from another link fails to open, and the link is closed.

This keeps out anyone who can only read the traffic. The relay could still
put itself in the middle of a hello; the account check is what stands
against that, the same trust the rest of Primnox Web already rests on.

frontend/src/web/remote/seal.ts is the browser's half. The constants here and
there must stay identical.
"""
from __future__ import annotations

import base64
import json

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

VERSION = "primnox-remote/1"
HELLO = "h1."
SEALED = "s1."
NONCE_BYTES = 16


class SealError(Exception):
    """A frame that isn't one this link's other end sealed, in order."""


def _hkdf(ikm: bytes, salt: bytes, info: str, n: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt or None,
                info=info.encode("ascii")).derive(ikm)


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def unb64(text: str) -> bytes:
    return base64.b64decode(text, validate=True)


def new_key() -> tuple[ec.EllipticCurvePrivateKey, bytes]:
    """A key pair for one link: the private half, and the public half as it goes in a hello."""
    private = ec.generate_private_key(ec.SECP256R1())
    public = private.public_key().public_bytes(serialization.Encoding.X962,
                                               serialization.PublicFormat.UncompressedPoint)
    return private, public


def shared(private: ec.EllipticCurvePrivateKey, peer_public: bytes) -> bytes:
    try:
        peer = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), peer_public)
    except Exception as exc:
        raise SealError("not a public key") from exc
    return private.exchange(ec.ECDH(), peer)


def hello(obj: dict) -> str:
    return HELLO + b64(json.dumps(obj, separators=(",", ":")).encode("utf-8"))


def read_hello(frame: str) -> dict | None:
    if not frame.startswith(HELLO):
        return None
    try:
        v = json.loads(unb64(frame[len(HELLO):]))
    except Exception:
        return None
    return v if isinstance(v, dict) else None


class Session:
    """One link's two keys and two counters. `side` is "desk" here and "web" in the browser."""

    def __init__(self, secret: bytes, web_nonce: bytes, desk_nonce: bytes, side: str = "desk"):
        if len(web_nonce) != NONCE_BYTES or len(desk_nonce) != NONCE_BYTES:
            raise SealError("bad nonce")
        salt = web_nonce + desk_nonce
        w2d = AESGCM(_hkdf(secret, salt, f"{VERSION} web->desk", 32))
        d2w = AESGCM(_hkdf(secret, salt, f"{VERSION} desk->web", 32))
        self._out, self._in = (d2w, w2d) if side == "desk" else (w2d, d2w)
        self._sent = 0
        self._next = 0

    @staticmethod
    def _iv(n: int) -> bytes:
        return b"\x00\x00\x00\x00" + n.to_bytes(8, "big")

    def seal(self, obj: dict) -> str:
        n = self._sent
        self._sent += 1
        body = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        return SEALED + b64(self._iv(n) + self._out.encrypt(self._iv(n), body, None))

    def open(self, frame: str) -> dict:
        if not frame.startswith(SEALED):
            raise SealError("not sealed")
        try:
            raw = unb64(frame[len(SEALED):])
        except Exception as exc:
            raise SealError("not base64") from exc
        iv, ct = raw[:12], raw[12:]
        # In order, exactly: the relay keeps a socket's order, so anything
        # else is a frame replayed, dropped or moved from another link.
        if len(iv) != 12 or iv != self._iv(self._next):
            raise SealError("out of order")
        try:
            body = self._in.decrypt(iv, ct, None)
        except Exception as exc:
            raise SealError("doesn't open") from exc
        self._next += 1
        try:
            v = json.loads(body)
        except Exception as exc:
            raise SealError("not JSON") from exc
        if not isinstance(v, dict):
            raise SealError("not an object")
        return v
