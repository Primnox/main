"""The effort picked beside the model applies to chat replies."""
import json

from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.settings import service as settings


def _effort_during_a_reply(monkeypatch):
    seen = []
    monkeypatch.setitem(scheduler.HANDLERS, "chat.reply", lambda self, job: seen.append(gateway._effort.get()))
    scheduler.Scheduler._run(object.__new__(scheduler.Scheduler),
                             {"id": "j", "kind": "chat.reply", "payload": json.dumps({})})
    return seen[0]


def test_the_chosen_effort_is_used_for_a_chat_reply(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_CHAT_EFFORT", raising=False)
    assert _effort_during_a_reply(monkeypatch) == "auto"
    try:
        assert not settings.set_many({"chat.effort": "high"})["rejected"]
        assert _effort_during_a_reply(monkeypatch) == "high"
        assert "chat.effort" in settings.set_many({"chat.effort": "huge"})["rejected"]
    finally:
        settings.set_many({"chat.effort": ""})
