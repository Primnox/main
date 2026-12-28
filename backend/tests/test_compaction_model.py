"""A conversation's summary is written by the model that conversation runs on,
by the route its own replies take: a local chat's turns never go to the cloud
to be summarised because a cloud model is the active one."""
from types import SimpleNamespace

import pytest

from primnox2.models import gateway, oneshot, routing


def _head(base_url, is_local=None, model="m"):
    return SimpleNamespace(provider=SimpleNamespace(base_url=base_url, is_local=is_local), model=model, label="p")


@pytest.fixture
def seen(monkeypatch):
    seen = {}

    def local(messages, schema, **kw):
        seen["local"] = kw
        return oneshot.JsonResult({"summary": "s"}, None, "", 1, 0, kw.get("model"))

    def stream(msgs, **kw):
        seen["cloud"] = kw
        return iter(['{"summary": "s"}'])

    def active(messages, schema, **kw):
        seen["active"] = True
        return oneshot.JsonResult({"summary": "s"}, None, "", 1, 0, None)

    monkeypatch.setattr(oneshot, "complete_json", local)
    monkeypatch.setattr(oneshot, "complete_json_any", active)
    monkeypatch.setattr(gateway, "stream_completion", stream)
    return seen


def test_a_local_chat_is_summarised_on_this_pc(monkeypatch, seen):
    monkeypatch.setattr(routing, "head_candidate_for", lambda _p: _head("http://127.0.0.1:11434", model="qwen3"))
    out = oneshot.complete_json_for("Ollama", [], {})
    assert out.data == {"summary": "s"}
    assert seen["local"]["base_url"] == "http://127.0.0.1:11434" and seen["local"]["model"] == "qwen3"
    assert "cloud" not in seen and "active" not in seen


def test_a_gateway_on_localhost_that_forwards_to_the_cloud_goes_by_the_chats_route(monkeypatch, seen):
    monkeypatch.setattr(routing, "head_candidate_for", lambda _p: _head("http://127.0.0.1:20128/v1", is_local=False))
    oneshot.complete_json_for("My service", [], {})
    assert seen["cloud"] == {"override_profile": "My service"} and "local" not in seen


def test_a_cloud_chat_goes_by_its_own_profile_not_the_active_one(monkeypatch, seen):
    monkeypatch.setattr(routing, "head_candidate_for", lambda _p: _head("https://openrouter.ai/api/v1"))
    oneshot.complete_json_for("OpenRouter", [], {})
    assert seen["cloud"] == {"override_profile": "OpenRouter"} and "active" not in seen


@pytest.mark.parametrize("profile, head", [(None, None), ("Gone", None)])
def test_no_profile_or_one_that_is_gone_is_the_active_model(monkeypatch, seen, profile, head):
    monkeypatch.setattr(routing, "head_candidate_for", lambda _p: head)
    oneshot.complete_json_for(profile, [], {})
    assert seen == {"active": True}


def test_compaction_asks_for_the_chats_own_model(monkeypatch):
    from primnox2.chat import turns
    from primnox2.context import compaction

    asked = {}

    def summarise(profile, messages, schema, **kw):
        asked["profile"] = profile
        return oneshot.JsonResult({"summary": "They planned a trip."}, None, "", 1, 0, None)

    monkeypatch.setattr(oneshot, "complete_json_for", summarise)
    monkeypatch.setattr(compaction, "_turn_rows", lambda cid, through=None: [
        {"seq": n, "user": "question " * 400, "assistant": "answer " * 400} for n in range(1, 7)
        if through is None or n <= through])
    monkeypatch.setattr(compaction, "usable", lambda cid: None)
    monkeypatch.setattr(compaction, "stored", lambda cid: None)
    conv = turns.create_conversation(title="Trip")
    cid = conv["id"] if isinstance(conv, dict) else conv
    compaction.compact(cid, 2000, model_profile="Ollama")
    assert asked == {"profile": "Ollama"}
