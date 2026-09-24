"""Open a Primnox desktop backup offline, with nothing but the 12 words.

    python scripts/decrypt_backup.py primnox.db.vault restored.db

Download `desktop/primnox.db.vault` from the `backup/<device>` branch of your
private primnox-data repo first. The words are read from the terminal, not from
the command line, so they never land in shell history.

This is the proof that a backup is a backup: it needs no Primnox install, no
GitHub, no keyring — only the file and the words. Restoring inside the app is a
later feature; this is how you check one by hand until then.
"""
from __future__ import annotations

import argparse
import getpass
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from primnox2.storage import vault  # noqa: E402


def main(argv: list[str] | None = None, words: str | None = None) -> int:
    parser = argparse.ArgumentParser(description="Decrypt a Primnox desktop backup with its 12 words.")
    parser.add_argument("backup", type=Path, help="the downloaded primnox.db.vault")
    parser.add_argument("output", type=Path, help="where to write the decrypted database")
    args = parser.parse_args(argv)

    if args.output.exists():
        print(f"{args.output} already exists; pick a new path so nothing is overwritten.", file=sys.stderr)
        return 2
    phrase = " ".join((words if words is not None else getpass.getpass("12 words: ")).split())
    ok, err = vault.validate_mnemonic(phrase)
    if not ok:
        print(f"Those words are not a valid recovery phrase: {err}", file=sys.stderr)
        return 2
    try:
        plain = vault.open_sealed(args.backup.read_bytes(), vault.derive_key(phrase))
    except Exception:
        print("Could not decrypt: wrong words, or not a Primnox backup.", file=sys.stderr)
        return 1

    args.output.write_bytes(plain)
    conn = sqlite3.connect(args.output)
    try:
        check = conn.execute("PRAGMA integrity_check").fetchone()[0]
        tables = conn.execute("SELECT count(*) FROM sqlite_master WHERE type = 'table'").fetchone()[0]
    finally:
        conn.close()
    print(f"Decrypted {len(plain):,} bytes to {args.output} · {tables} tables · integrity {check}")
    return 0 if check == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
