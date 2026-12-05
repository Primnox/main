"""Plain SQLite vs SQLCipher for memory search — a measurement, not a migration.

Builds two scratch databases from the real schema (storage/schema.sql), fills
both with the same synthetic memories, and times:

  scan   — the SQL `memory/service.py::_scan` runs (every standing memory)
  search — the real `memory.service.search()`, end to end

Each is timed warm (connection open, pages cached) and cold (fresh connection
per query, so SQLCipher re-reads and re-decrypts every page it needs; the OS
file cache stays warm in both modes, so "cold" is SQLite-cold, not disk-cold).

Never touches a real primnox.db: everything lives in a temp directory that is
deleted at the end.

    pip install sqlcipher3-wheels
    python scripts/bench_sqlcipher.py [--sizes 1000 5000 20000] [--reps 30] [--cache-mb 64]

Caveat printed with the results: without torch installed, search() ranks by
words alone and never reads the `embedding` column, so the semantic step's
extra page reads are not in the numbers.
"""
from __future__ import annotations

import argparse
import os
import random
import secrets
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    import sqlcipher3.dbapi2 as sqlcipher
except ImportError:
    sys.exit("sqlcipher3 is not installed: pip install sqlcipher3-wheels")

from primnox2 import paths  # noqa: E402
from primnox2.cognition import topics as memory_topics  # noqa: E402
from primnox2.memory import service as memory  # noqa: E402
from primnox2.storage import db  # noqa: E402

# A raw 256-bit key, as production would pass once the vault has derived it.
# A passphrase key would add SQLCipher's own PBKDF2 to every connection open,
# which measures the KDF, not the encryption.
KEY_HEX = secrets.token_hex(32)
# PRAGMA cache_size applied to BOTH modes when --cache-mb is given (0 = SQLite's
# default, about 2 MB). SQLCipher pays to decrypt every page that falls out of
# this cache, so it is the knob that decides whether a warm scan is warm.
CACHE_MB = 0
EMBED_BYTES = 8 + 384 * 4  # tag + a 384-float vector, so pages are realistically full

SUBJECTS = ["I", "My sister", "My dog Max", "My manager", "My partner", "My friend Ravi"]
VERBS = ["likes", "prefers", "switched to", "is allergic to", "lives in", "works on",
         "drinks", "plays", "uses", "is learning"]
OBJECTS = ["black coffee", "green tea", "Python", "Rust", "TypeScript", "Berlin", "Lisbon",
           "peanuts", "the guitar", "chess", "dark mode", "light mode", "a standing desk",
           "Spanish", "the Primnox backend", "running at 6am", "vim", "VS Code", "jazz",
           "a Kindle", "oat milk", "the night shift", "climbing", "Bangalore"]
QUERIES = ["what do I drink in the morning", "which language do I code in",
           "where does my sister live", "what is my dog allergic to", "theme preference",
           "what instrument do I play", "editor", "where do I live", "what is Ravi learning",
           "what does my manager work on"]


class _CipherShim(types.ModuleType):
    """Stands in for `sqlite3` inside storage/db.py: same API, but connect()
    opens SQLCipher and keys the connection before anything else runs."""

    def __init__(self) -> None:
        super().__init__("sqlite3_cipher_shim")
        self.Row = sqlcipher.Row
        self.OperationalError = sqlcipher.OperationalError
        self.Connection = sqlcipher.Connection

    def __getattr__(self, name):
        return getattr(sqlcipher, name)

    @staticmethod
    def connect(path, *args, **kwargs):
        conn = sqlcipher.connect(path, *args, **kwargs)
        conn.execute(f"PRAGMA key = \"x'{KEY_HEX}'\"")
        if CACHE_MB:
            conn.execute(f"PRAGMA cache_size = -{CACHE_MB * 1024}")
        return conn


class _PlainShim(types.ModuleType):
    """The same cache setting for plain sqlite3, so the comparison stays fair."""

    def __init__(self) -> None:
        super().__init__("sqlite3_plain_shim")

    def __getattr__(self, name):
        return getattr(sqlite3, name)

    @staticmethod
    def connect(path, *args, **kwargs):
        conn = sqlite3.connect(path, *args, **kwargs)
        if CACHE_MB:
            conn.execute(f"PRAGMA cache_size = -{CACHE_MB * 1024}")
        return conn


def _use(mode: str, path: Path) -> None:
    db.close_connection()
    db.sqlite3 = _CipherShim() if mode == "sqlcipher" else _PlainShim()
    db.configure(path)


def _fill(n: int, seed: int) -> None:
    rnd = random.Random(seed)
    now = int(time.time() * 1000)
    rows = []
    for i in range(n):
        text = f"{rnd.choice(SUBJECTS)} {rnd.choice(VERBS)} {rnd.choice(OBJECTS)}"
        topic, kind = memory_topics.classify(text)
        ts = now - (n - i) * 60_000
        rows.append((f"mem_{i:06d}", text, "general", "imported",
                     rnd.randbytes(EMBED_BYTES), topic or "", kind, ts, ts))
    with db.tx() as c:
        c.executemany(
            "INSERT INTO memories (id,text,category,provenance,embedding,topic,kind,"
            "created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?)", rows)
    # Move the rows out of the -wal file so the main file holds them (and its
    # size means something).
    db.connect().execute("PRAGMA wal_checkpoint(TRUNCATE)")


def _scan() -> None:
    db.connect().execute(
        "SELECT id, text, topic, created_at, superseded_by FROM memories"
        " WHERE deleted_at IS NULL AND superseded_by IS NULL"
        " ORDER BY created_at DESC, rowid").fetchall()


def _time(fn, reps: int, cold: bool) -> list[float]:
    out = []
    for i in range(reps):
        if cold:
            db.close_connection()
        q = QUERIES[i % len(QUERIES)]
        t0 = time.perf_counter()
        fn(q)
        out.append((time.perf_counter() - t0) * 1000)
    return out


def _open_ms(reps: int) -> list[float]:
    """Fresh connection, PRAGMAs (and key), first page read — what a cold
    search pays once before the query itself."""
    out = []
    for _ in range(reps):
        db.close_connection()
        t0 = time.perf_counter()
        db.connect().execute("SELECT count(*) FROM sqlite_master").fetchone()
        out.append((time.perf_counter() - t0) * 1000)
    return out


def _fmt(ms: list[float]) -> str:
    ms = sorted(ms)
    p95 = ms[max(0, int(len(ms) * 0.95) - 1)]
    return f"{statistics.median(ms):8.2f} {p95:8.2f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", type=int, nargs="+", default=[1000, 5000, 20000])
    ap.add_argument("--reps", type=int, default=30)
    ap.add_argument("--cache-mb", type=int, default=0,
                    help="PRAGMA cache_size for both modes, in MB (0 = SQLite default ~2 MB)")
    args = ap.parse_args()
    global CACHE_MB
    CACHE_MB = args.cache_mb

    tmp = Path(tempfile.mkdtemp(prefix="primnox_bench_"))
    try:
        paths.configure(tmp)
        print(f"sqlite {sqlite3.sqlite_version} | sqlcipher "
              f"{sqlcipher.connect(':memory:').execute('PRAGMA cipher_version').fetchone()[0]}"
              f" | python {sys.version.split()[0]} | reps {args.reps}"
              f" | cache {args.cache_mb or 'default ~2'} MB")
        print("times in ms: median p95\n")
        print(f"{'memories':>8} {'what':<14} {'mode':<10} {'warm':>17} {'cold':>17} {'file MB':>8}")
        for n in args.sizes:
            results = {}
            for mode in ("plain", "sqlcipher"):
                path = tmp / f"{mode}_{n}.db"
                _use(mode, path)
                db.init()
                _fill(n, seed=n)
                memory.search(QUERIES[0])  # warm-up: imports, caches, lru tables
                size = path.stat().st_size / 1e6
                results[("open", mode)] = (_open_ms(args.reps),) * 2
                print(f"{n:>8} {'open conn':<14} {mode:<10} {_fmt(results[('open', mode)][0])}"
                      f" {'':>17} {size:8.2f}")
                for what, fn in (("scan", lambda q: _scan()), ("search()", memory.search)):
                    warm = _time(fn, args.reps, cold=False)
                    cold = _time(fn, args.reps, cold=True)
                    results[(what, mode)] = (warm, cold)
                    print(f"{n:>8} {what:<14} {mode:<10} {_fmt(warm)} {_fmt(cold)} {size:8.2f}")
                if mode == "sqlcipher":
                    raw = path.read_bytes()[:16]
                    assert raw != b"SQLite format 3\x00", "sqlcipher file is not encrypted"
            for what in ("open", "scan", "search()"):
                (pw, pc), (cw, cc) = results[(what, "plain")], results[(what, "sqlcipher")]
                print(f"{'':>8} {what:<14} {'overhead':<10} "
                      f"{(statistics.median(cw) / statistics.median(pw) - 1) * 100:+7.0f}%  "
                      f"{'':>8}{(statistics.median(cc) / statistics.median(pc) - 1) * 100:+7.0f}%")
            print()
        print("note: SQLCipher bundles its own SQLite build, which may differ from Python's;\n"
              "      warm differences of a few percent either way are within that and noise.")
        print("note: no torch here means search() ranked by words only; the semantic step's\n"
              "      reads of the embedding column are not measured.")
    finally:
        db.close_connection()
        db.sqlite3 = sqlite3
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    main()
