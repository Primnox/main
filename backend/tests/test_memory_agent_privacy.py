"""The memory agent's requests to a cloud model go through the Privacy Mirror.

It reads the user's memories. Before 2026-11-29, with the active chat model in
the cloud (the default), they were posted as written.
"""
from __future__ import annotations

import json

from primnox2.memory import agent
from primnox2.privacy import mirror
from primnox2.settings import service as settings_service


def _setup(monkeypatch, *, off_device: bool):
    monkeypatch.setattr(mirror, "_pipeline", None)
    monkeypatch.setattr(mirror, "ensure_model_ready", lambda timeout=0: False)
    monkeypatch.setattr(settings_service, "get",
                        lambda k, d=None: "on" if k == "privacy.mirror_enabled" else d)
    monkeypatch.setattr(agent, "_active_is_off_device", lambda: off_device)
    sent = []

    def raw(body):
        sent.append(json.loads(json.dumps(body)))
        user = body["messages"][-1]["content"]
        placeholder = next((w for w in user.split() if w.startswith("§")), "none")
        return {"choices": [{"message": {"content": "", "tool_calls": [
            {"id": "c1", "type": "function",
             "function": {"name": "update_folder", "arguments": json.dumps({"note": placeholder})}}]}}]}
    monkeypatch.setattr(agent, "_post_active_raw", raw)
    return sent


BODY = {"messages": [{"role": "system", "content": "You keep memory."},
                     {"role": "user", "content": "New memory: write to priya@example.com about rent"}]}


def test_a_cloud_request_is_scrubbed_and_the_reply_put_back(monkeypatch):
    sent = _setup(monkeypatch, off_device=True)
    reply = agent._post_active(BODY)
    assert "priya@example.com" not in json.dumps(sent[0])
    args = json.loads(reply["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"])
    assert args["note"] == "priya@example.com"


def test_a_local_model_gets_it_as_written(monkeypatch):
    sent = _setup(monkeypatch, off_device=False)
    agent._post_active(BODY)
    assert "priya@example.com" in json.dumps(sent[0])
