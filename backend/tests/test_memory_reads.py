"""What a good model made of 79 short chats on 2026-12-24 goes through the checks of `memory/grounded.py` as it was.

The checks are there for what a small model gets wrong. The first of them refused four of these: with "bruno died on monday and
yesterday they fired me" only the first event was looked at, and a birth ended nothing of "Wife Anu is due in January".
`golden/memory_reads.json`: what was known, what was said, and what the model answered. The people in it are made up."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from primnox2.chat import turns
from primnox2.memory import lately, service as memory
from primnox2.settings import tunables
from primnox2.storage import db
from test_memory_lately import fresh  # noqa: F401 - a fixture

READS = json.loads((Path(__file__).parent / "golden" / "memory_reads.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("read", READS, ids=[r["name"] for r in READS])
def test_what_is_right_stays_as_it_was(read, monkeypatch):
    real, sensitive = tunables.get, [True]
    monkeypatch.setattr(tunables, "get", lambda k: sensitive[0] if k == "memory.sensitive" else real(k))
    for fact in read["known"]:
        memory.remember(fact)
    sensitive[0] = read.get("sensitive", False)
    cid, hour = turns.create_conversation()["id"], read.get("at", 12)
    at = int(datetime(2026, 12, 24, int(hour), int(hour % 1 * 60)).timestamp() * 1000)
    for n, text in enumerate(read["said"]):
        t = turns.create_turn(cid, text)["turn_id"]
        turns.complete(t, "Okay.")
        with db.tx() as c:
            c.execute("UPDATE turns SET created_at = ? WHERE id = ?", (at + n * 1000, t))
            c.execute("UPDATE messages SET created_at = ? WHERE turn_id = ?", (at + n * 1000, t))

    def model(messages, schema, **kw):
        if schema is lately.CHECKED:
            return SimpleNamespace(data={"lines": [{"line": chr(97 + n), "really": "…", "right": True} for n in range(12)]}, error=None)
        given = messages[-1]["content"].split("Known facts:\n")[1].split("\n\nThe chat")[0].splitlines()
        called = {line.split(" ", 1)[1]: line.split(" ", 1)[0] for line in given if " " in line}
        return SimpleNamespace(error=None, data={
            "notes": [{"text": n, "when": None, "tender": False} for n in read["notes"]], "over": [called[f] for f in read["over"]], "safety": read["safety"],
            "changed": [{"facts": [called[f] for f in c["facts"]], "said": max(read["said"], key=len), "now": c["now"]} for c in read["changed"]]})

    lately.read(cid, call=model)
    assert {m["text"] for m in memory.live() if not m["superseded_by"]} == set(read["facts"])
    assert set(read["notes"]) <= {r["text"] for r in lately.rows()}
