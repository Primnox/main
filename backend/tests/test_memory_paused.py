"""A paused memory is kept, not used, and not added to."""
from __future__ import annotations

import pytest

from primnox2.memory import service
from primnox2.settings import tunables


@pytest.fixture
def paused():
    tunables.set_many({"memory.paused": 1})
    yield
    tunables.set_many({"memory.paused": 0})


def test_pausing_hides_memory_from_the_prompt_but_keeps_it():
    service.remember("The user plays the cello")
    assert "cello" in service.render_for_prompt()
    tunables.set_many({"memory.paused": 1})
    try:
        assert service.render_for_prompt() == ""
        assert any("cello" in m["text"] for m in service.live())
    finally:
        tunables.set_many({"memory.paused": 0})
    assert "cello" in service.render_for_prompt()


def test_remember_is_declined_while_paused(paused):
    with pytest.raises(service.MemoryRejected) as e:
        service.remember("The user keeps bees")
    assert "paused" in str(e.value)
    assert not any("bees" in m["text"] for m in service.live())
