"""Will installed copies take this installer?  python scripts/release/check_signature.py <Primnox_X_x64-setup.exe>

They hold it against the public key they were built with (frontend/src-tauri/tauri.conf.json), and a wrong key looks like any
other until nobody gets the update: the first pair was lost, and a signature of a new one is a perfectly good signature. This
does what they do, with the `.sig` beside the installer.

Needs `cryptography` (the backend's venv has it). Exits 1 and says what is wrong.
"""
from __future__ import annotations

import base64
import hashlib
import json
import sys
from pathlib import Path

CONF = Path(__file__).resolve().parents[2] / "frontend/src-tauri/tauri.conf.json"


def _lines(packed: str) -> list[str]:
    """Tauri keeps minisign's files whole, in base64."""
    return base64.b64decode(packed).decode("utf-8").splitlines()


def problem(installer: Path, conf: Path = CONF) -> str:
    """What is wrong with the signature beside `installer`, or nothing."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    beside = installer.with_name(installer.name + ".sig")
    if not beside.is_file():
        return f"There is no signature beside the installer: {beside.name}."
    try:
        # Two letters for the kind, eight bytes for which key, then the key or the signature itself.
        public = base64.b64decode(_lines(json.loads(conf.read_text(encoding="utf-8"))["plugins"]["updater"]["pubkey"])[1])
        _, signed, comment, both = _lines(beside.read_text(encoding="utf-8"))[:4]
        signed = base64.b64decode(signed)
        kind, whose, signature = signed[:2], signed[2:10], signed[10:]
    except (ValueError, IndexError, KeyError) as exc:
        return f"The signature or the public key can't be read ({type(exc).__name__})."
    if whose != public[2:10]:
        return "It was signed with another key than the one installed copies trust, so they would refuse it."
    data = installer.read_bytes()
    key = Ed25519PublicKey.from_public_bytes(public[10:])
    try:
        key.verify(signature, hashlib.blake2b(data).digest() if kind == b"ED" else data)
        key.verify(base64.b64decode(both), signature + comment.removeprefix("trusted comment: ").encode("utf-8"))
    except InvalidSignature:
        return "The signature doesn't belong to this file. Was the installer built again after it was signed?"
    return ""


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    wrong = problem(Path(sys.argv[1]))
    print(wrong or "Installed copies will take it.", file=sys.stderr if wrong else sys.stdout)
    sys.exit(1 if wrong else 0)
