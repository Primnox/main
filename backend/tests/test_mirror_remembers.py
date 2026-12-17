"""Privacy Mirror reads each message once, however many steps a reply takes (2026-12-17)."""
from __future__ import annotations

import pytest

from primnox2.privacy import mirror


class Model:
    """Finds "Asha"; counts how often it is asked."""

    def __init__(self, fail=0):
        self.asked, self.fail = 0, fail

    def __call__(self, text, batch_size=None):
        if isinstance(text, list):
            return [self._one(t) for t in text]
        self.asked += 1
        if self.fail:
            self.fail -= 1
            raise RuntimeError("out of memory")
        return self._one(text)

    @staticmethod
    def _one(text):
        at = text.find("Asha")
        return [] if at < 0 else [{"entity_group": "FIRSTNAME", "start": at, "end": at + 4, "score": 0.99}]


@pytest.fixture
def use(monkeypatch):
    def go(model):
        monkeypatch.setattr(mirror, "_pipeline", model)
        return model
    return go


def test_a_message_seen_before_is_not_read_again_and_is_hidden_the_same(use):
    model = use(Model())
    text = "Asha went to the market and bought rice."
    first = mirror.ScrubSession().scrub(text)
    asked = model.asked
    assert "Asha" not in first and asked
    assert mirror.ScrubSession().scrub(text) == first and model.asked == asked
    mirror.ScrubSession().scrub(text + " Then home.")
    assert model.asked > asked


def test_each_session_numbers_for_itself(use):
    use(Model())
    session = mirror.ScrubSession()
    hidden = session.scrub("Asha went out.")
    assert session.rehydrate(hidden) == "Asha went out." and session.events[0]["original"] == "Asha"


def test_a_scan_that_failed_is_done_again(use):
    model = use(Model(fail=1))
    text = "Asha is at the library today."
    assert "Asha" in mirror.ScrubSession().scrub(text)       # the model saw nothing that time
    assert "Asha" not in mirror.ScrubSession().scrub(text)
    assert model.asked == 2


def test_another_models_findings_are_not_used(use):
    text = "Asha reads a lot."
    use(lambda t, batch_size=None: [[] for _ in t] if isinstance(t, list) else [])
    assert "Asha" in mirror.ScrubSession().scrub(text)
    use(Model())
    assert "Asha" not in mirror.ScrubSession().scrub(text)
    use(None)                                                # still loading: nothing is kept
    mirror.ScrubSession().scrub(text)
    use(Model())
    assert "Asha" not in mirror.ScrubSession().scrub(text)


def test_what_is_kept_is_bounded(use, monkeypatch):
    use(Model())
    monkeypatch.setattr(mirror, "_FOUND_MOST", 5)
    for n in range(12):
        mirror.ScrubSession().scrub(f"Line {n} of the notes.")
    assert len(mirror._found) == 5
