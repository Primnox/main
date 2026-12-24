"""What a life stands on is in the prompt however much else is remembered (memory/service.py `_CORE`)."""
from __future__ import annotations

import pytest

from primnox2.ids import new_id
from primnox2.memory import service as memory
from primnox2.storage import db

CORE = ["Name is Arjun.", "Works at Zoho as a designer.", "Has a wife named Meera.", "Lives in Pune, flat 402.", "Has a dog named Bruno.", "Is vegetarian."]


@pytest.fixture
def full(tmp_path):
    was = db._db_path
    db.configure(tmp_path / "f.db")
    db.init()
    rows = ["Is allergic to penicillin.", *CORE] + [f"{do} {what} {how} ({n})." for n in range(10) for do in ("Likes", "Owns", "Plays", "Studies", "Cooks") for what in ("old maps", "jazz records", "green tea") for how in ("with friend Anil", "on Sundays", "since 2019", "when it rains")]
    with db.tx() as c:
        for n, text in enumerate(rows):
            c.execute("INSERT INTO memories (id,text,category,provenance,topic,kind,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)", (new_id("mem"), text, "fact", "explicit", "", "", 1_000 + n, 1_000 + n))
    yield len(rows)
    db.configure(was)


def test_the_first_weeks_facts_are_not_pushed_out_by_hobbies(full):
    """Of 600, only the 200 newest went into the prompt, and the name wasn't one of them."""
    text = memory.render_for_prompt(said="plan my week")
    assert full > 600 and all(f in text for f in CORE)
    assert text.index("penicillin") < text.index("Name is Arjun."), "what keeps them safe comes before all"
    assert text.count("\n- ") <= 201


def test_in_a_small_window_they_come_first(full):
    head = memory.render_for_prompt(said="plan my week")[:1_200]
    assert all(f in head for f in CORE)


@pytest.mark.parametrize("text, core", [("Goes by Aria.", True), ("Father Ramesh lives in Pune.", True), ("Is a nurse at Apollo Hospital.", True), ("Born on 3 May 1998.", True), ("Speaks Telugu and Hindi.", True), ("Doesn't eat meat.", True), ("Boss is named Anil.", True),
                                        ("Likes jazz.", False), ("Studies old maps.", False), ("Named their bakery Crumb & Co.", False), ("Plays cricket with friend Anil.", False), ("Prefers short answers.", False)])
def test_what_counts_as_one(text, core):
    assert memory._is_core(text) is core
