"""One connection a thread (storage/db.py)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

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
