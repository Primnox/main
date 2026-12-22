"""How much of what a script prints the app takes in."""
from __future__ import annotations

import io

from primnox2.sandbox import supervisor


class _Endless(io.StringIO):
    """A script printing for ever without a line break, up to `total` characters."""

    def __init__(self, total):
        super().__init__()
        self.left, self.longest = total, 0

    def readline(self, size=-1):
        n = self.left if size < 0 else min(size, self.left)
        self.left -= n
        self.longest = max(self.longest, n)
        return "x" * n


def test_a_line_without_an_end_is_read_in_pieces_and_kept_only_up_to_the_limit():
    out, kept, shown = _Endless(50 * 1024 * 1024), [], []
    supervisor._reader(out, kept, shown.append, [supervisor.MAX_STREAM_CHARS])
    assert out.left == 0                                    # all of it read, so the script never blocks
    assert out.longest <= supervisor.MAX_LINE_CHARS
    assert sum(map(len, kept)) <= supervisor.MAX_STREAM_CHARS + supervisor.MAX_LINE_CHARS
    assert sum(map(len, shown)) <= supervisor.MAX_STREAM_CHARS + supervisor.MAX_LINE_CHARS


def test_ordinary_lines_arrive_whole():
    kept, shown = [], []
    supervisor._reader(io.StringIO("one\ntwo\nthree"), kept, shown.append, [1000])
    assert kept == ["one\n", "two\n", "three"] and shown == ["one", "two", "three"]
