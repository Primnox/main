"""The Usage panel's numbers (chat/usage.py): tokens by model and by chat,
and cost only where it is known."""
from __future__ import annotations

import json
import time
import uuid

import pytest

from primnox2.chat import turns
from primnox2.chat import usage
from primnox2.storage import db


def _reply(conversation_id: str, usage_block: dict, *, at: int | None = None) -> None:
    """A finished reply with the usage the scheduler would have stored —
    written directly, so no model runs."""
    at = at or int(time.time() * 1000)
    turn_id = f"turn_{uuid.uuid4().hex}"
    with db.tx() as c:
        seq = c.execute("SELECT COUNT(*) FROM turns WHERE conversation_id = ?", (conversation_id,)).fetchone()[0]
        c.execute("INSERT INTO turns (id, conversation_id, seq_in_conversation, status, created_at, completed_at)"
                  " VALUES (?, ?, ?, 'completed', ?, ?)", (turn_id, conversation_id, seq + 1, at, at))
        c.execute("INSERT INTO messages (id, turn_id, role, text, partial, blocks, usage, created_at)"
                  " VALUES (?, ?, 'assistant', 'ok', 0, '[]', ?, ?)",
                  (f"msg_{uuid.uuid4().hex}", turn_id, json.dumps(usage_block), at))


LOCAL = {"model": "qwen3.5:9b", "local": True, "input_tokens": 1000, "output_tokens": 200,
         "model_calls": 2, "tool_calls": 1}
CLOUD_PRICED = {"model": "cloud-a", "local": False, "input_tokens": 300, "output_tokens": 100,
                "cache_read_input_tokens": 600, "cache_creation_input_tokens": 100,
                "model_calls": 1, "tool_calls": 0, "cost_usd": 0.0125}
CLOUD_UNPRICED = {"model": "cloud-b", "local": False, "input_tokens": 50, "output_tokens": 50, "model_calls": 1}


@pytest.fixture
def chat():
    return turns.create_conversation("Usage test")["id"]


def test_tokens_and_replies_add_up_by_model(chat):
    _reply(chat, LOCAL)
    _reply(chat, LOCAL)
    _reply(chat, CLOUD_PRICED)
    s = usage.summary(conversation_id=chat)
    assert s["totals"]["replies"] == 3
    assert s["totals"]["input"] == 2300 and s["totals"]["output"] == 500
    assert s["totals"]["cache_read"] == 600 and s["totals"]["cache_write"] == 100
    assert s["totals"]["model_calls"] == 5 and s["totals"]["tool_calls"] == 2
    local, cloud = s["models"]
    assert local["model"] == "qwen3.5:9b" and local["replies"] == 2 and local["local"] is True
    assert cloud["model"] == "cloud-a" and cloud["local"] is False
    assert abs(local["share"] + cloud["share"] - 1) < 1e-9 and local["share"] > cloud["share"]


def test_local_models_are_free_and_reported_cost_is_summed(chat):
    _reply(chat, LOCAL)
    _reply(chat, CLOUD_PRICED)
    _reply(chat, CLOUD_PRICED)
    s = usage.summary(conversation_id=chat)
    by = {m["model"]: m for m in s["models"]}
    assert by["qwen3.5:9b"]["cost_usd"] == 0 and by["qwen3.5:9b"]["cost_known"]
    assert by["cloud-a"]["cost_usd"] == pytest.approx(0.025)
    assert s["totals"]["cost_usd"] == pytest.approx(0.025) and s["totals"]["cost_known"]


def test_a_cloud_reply_with_no_reported_cost_is_unknown_not_free(chat):
    _reply(chat, CLOUD_PRICED)
    _reply(chat, CLOUD_UNPRICED)
    s = usage.summary(conversation_id=chat)
    by = {m["model"]: m for m in s["models"]}
    assert by["cloud-b"]["cost_usd"] is None and not by["cloud-b"]["cost_known"]
    # The total is then a floor, and says so.
    assert s["totals"]["cost_usd"] == pytest.approx(0.0125) and not s["totals"]["cost_known"]


def test_cache_hit_is_the_share_of_the_prompt_read_from_cache(chat):
    _reply(chat, CLOUD_PRICED)
    s = usage.summary(conversation_id=chat)
    assert s["cache_hit"] == pytest.approx(600 / (300 + 600 + 100))
    _reply(other := turns.create_conversation("no cache")["id"], LOCAL)
    assert usage.summary(conversation_id=other)["cache_hit"] is None


def test_since_leaves_out_older_replies(chat):
    now = int(time.time() * 1000)
    _reply(chat, LOCAL, at=now - 3_600_000)
    _reply(chat, CLOUD_PRICED, at=now)
    s = usage.summary(since=now - 60_000, conversation_id=chat)
    assert [m["model"] for m in s["models"]] == ["cloud-a"]


def test_the_chats_using_the_most_come_first():
    # Token counts no stray turn can outrank. The summary keeps only the top
    # conversations since `start`, and in the full suite a turn still
    # finishing in the background from an earlier test could land in that
    # window with more tokens than a 100-token chat and push "Small" off the
    # list — the test then failed only when run with everything else.
    small = turns.create_conversation("Small")["id"]
    big = turns.create_conversation("Big")["id"]
    start = int(time.time() * 1000) - 1
    _reply(small, {**CLOUD_UNPRICED, "input_tokens": 8_000_000, "output_tokens": 0})
    _reply(big, {**LOCAL, "input_tokens": 9_000_000, "output_tokens": 0})
    s = usage.summary(since=start)
    mine = [c for c in s["conversations"] if c["id"] in (small, big)]
    assert [c["title"] for c in mine] == ["Big", "Small"]
    assert mine[0]["tokens"] == 9_000_000


def test_an_older_reply_without_where_it_ran_is_judged_by_saved_profiles(chat, monkeypatch):
    monkeypatch.setattr(usage, "_models_on_this_machine", lambda: {"qwen3.5:9b"})
    old = {k: v for k, v in LOCAL.items() if k != "local"}
    _reply(chat, old)
    _reply(chat, {k: v for k, v in CLOUD_UNPRICED.items() if k != "local"})
    by = {m["model"]: m for m in usage.summary(conversation_id=chat)["models"]}
    assert by["qwen3.5:9b"]["cost_usd"] == 0 and by["qwen3.5:9b"]["cost_known"]
    assert by["cloud-b"]["cost_usd"] is None


def test_unreadable_usage_is_skipped_not_fatal(chat):
    _reply(chat, LOCAL)
    with db.tx() as c:
        c.execute("UPDATE messages SET usage = 'not json' WHERE turn_id IN"
                  " (SELECT id FROM turns WHERE conversation_id = ?)", (chat,))
    _reply(chat, CLOUD_PRICED)
    assert usage.summary(conversation_id=chat)["totals"]["replies"] == 1


def test_the_endpoint_answers_for_the_session(chat):
    from fastapi.testclient import TestClient
    from primnox2.app import app

    _reply(chat, LOCAL)
    with TestClient(app) as client:
        body = client.get("/usage", params={"session": True, "conversation_id": chat}).json()
    assert body["since"] == usage.STARTED_AT
    assert body["totals"]["replies"] == 1
