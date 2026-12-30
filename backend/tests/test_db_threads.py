"""One connection a thread (storage/db.py)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from primnox2.storage import db


@pytest.fixture
def after():
    was = db._db_path
    yield
    db.configure(was)


def test_a_thread_that_lives_on_reads_the_database_that_is_open_now(tmp_path, after):
    def words():
        return [r[0] for r in db.connect().execute("SELECT word FROM words")]

    with ThreadPoolExecutor(1) as pool:                 # as a web server's: the same thread for both
        seen = []
        for name in ("first", "second"):
            db.configure(tmp_path / f"{name}.db")
            with db.tx() as c:
                c.execute("CREATE TABLE words (word TEXT)")
                c.execute("INSERT INTO words VALUES (?)", (name,))
            seen.append(pool.submit(words).result())
        same = [pool.submit(lambda: id(db.connect())).result() for _ in range(2)]
        pool.submit(db.close_connection).result()       # Windows doesn't delete a file that is open
    assert seen == [["first"], ["second"]] and same[0] == same[1]


def test_one_let_go_of_is_opened_again(tmp_path, after):
    db.configure(tmp_path / "a.db")
    db.connect()
    db.close_connection()
    assert db.connect().execute("SELECT 1").fetchone()[0] == 1


def test_a_move_while_a_thread_is_opening_is_noticed_the_next_time(tmp_path, after, monkeypatch):
    """It read where the database is twice, and kept the file of before under the name of the new one."""
    old, new = tmp_path / "old.db", tmp_path / "new.db"
    db.configure(old)
    real, held = db.open, []

    def slow(path, *a, **k):
        conn = real(path, *a, **k)
        if path == old:
            db._db_path = new                            # moved in that moment
        return conn

    def file():
        return Path(db.connect().execute("PRAGMA database_list").fetchone()["file"]).name
    with ThreadPoolExecutor(1) as pool:
        with monkeypatch.context() as m:                 # gone before the clean-up: the app's own worker opens too
            m.setattr(db, "open", slow)
            held += [pool.submit(file).result(), pool.submit(file).result()]
        pool.submit(db.close_connection).result()
    assert held == ["old.db", "new.db"]


def test_threads_that_open_a_new_file_at_the_same_moment_all_get_it(tmp_path, after):
    """SQLite told some of them "database is locked", and on GitHub's Windows that took every test of a run after it along."""
    import threading
    gate, failed = threading.Barrier(5), []

    def look():
        gate.wait(10)
        try:
            db.connect().execute("SELECT count(*) FROM sqlite_master").fetchone()
        except Exception as exc:  # noqa: BLE001
            failed.append(str(exc))
        finally:
            db.close_connection()
    for n in range(40):
        db.configure(tmp_path / f"{n}.db")
        together = [threading.Thread(target=look) for _ in range(5)]
        for t in together:
            t.start()
        for t in together:
            t.join()
    assert failed == []
