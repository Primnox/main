"""What a step of a Code request thought goes back with its reply, so the next one needn't plan again."""
from __future__ import annotations

import json

import pytest

from primnox2.chat import turns
from primnox2.coding import sessions
from primnox2.models import gateway

STEP = [{"role": "user", "content": "go"}, {"role": "assistant", "content": "reading", "thinking": "call it quokka_seven"},
        {"role": "user", "content": "result"}]


def test_kept_for_a_code_session_only(tmp_path):
    with gateway.conversation(sessions.create(str(tmp_path), mode="auto")["id"]):
        assert gateway.own_thinking(" a plan ") == {"thinking": "a plan"} and gateway.own_thinking("  ") == {}
        long = gateway.own_thinking("x" * 90_000 + "the conclusion")["thinking"]
        assert len(long) == gateway.KEEP_THINKING and long.endswith("the conclusion")
    with gateway.conversation(turns.create_conversation("chat")["id"]):
        assert gateway.own_thinking("a plan") == {}


@pytest.mark.parametrize("provider,url,field", [
    (gateway.OpenAICompatProvider, "https://openrouter.ai/api/v1", "reasoning"),
    (gateway.OpenAICompatProvider, "https://api.example.test/v1", None),
    (gateway.AnthropicProvider, "https://api.example.test", None)])
def test_sent_by_the_name_the_service_reads_or_not_at_all(monkeypatch, provider, url, field):
    sent = []

    def fake(request, timeout=None):
        sent.append(json.loads(request.data))
        raise OSError("enough")
    monkeypatch.setattr(gateway, "_open", fake)
    with pytest.raises(OSError):
        list(provider(url, "k", "m").stream(STEP))
    body = json.dumps(sent[0])
    assert ("quokka_seven" in body) is bool(field)
    if field:
        assert sent[0]["messages"][1] == {"role": "assistant", "content": "reading", "reasoning": "call it quokka_seven"}


def test_never_past_the_privacy_mirror(mirror_on):
    assert "quokka_seven" not in json.dumps(gateway._scrub_outbound([dict(m) for m in STEP])[1])


# ── In a turn ────────────────────────────────────────────────────────────────

@pytest.fixture
def model(monkeypatch):
    seen: list[list[dict]] = []

    def install(*steps: "tuple[str, str]"):
        """Each step: (what it thinks, what it replies)."""
        def fake(messages, usage=None, scrub_map=None, on_thinking=None, route=None, override_profile=None,
                 on_wait=None, **_kw):
            seen.append([dict(m) for m in messages])
            thinks, says = steps[min(len(seen) - 1, len(steps) - 1)]
            for i in range(0, len(thinks), 5000):
                on_thinking(thinks[i:i + 5000])
                if on_wait(0) is False:
                    raise gateway.local_slots.Abandoned()
            yield says
        monkeypatch.setattr(gateway, "stream_completion", fake)
        return seen
    return install


def _turn(folder, text="add the dialect", ends="completed"):
    from conftest import run_turn, wait_for_turn
    (folder / "a.py").write_text("x = 1\n")
    tid = run_turn(sessions.create(str(folder), mode="auto")["id"], text)
    assert wait_for_turn(tid, timeout=60) == ends
    return tid


LIST = '<tool name="code_list">\n{}\n</tool>'


def test_the_next_step_is_sent_what_this_one_thought(tmp_path, model):
    seen = model(("name it quokka_seven", LIST), ("", "Done."))
    _turn(tmp_path)
    assert [m["thinking"] for m in seen[1] if "thinking" in m] == ["name it quokka_seven"]


def _plan(n):
    return "".join(f"point {i}, weighed. " for i in range(n // 15))[:n]


def test_a_long_plan_is_let_finish_and_one_without_end_is_stopped_and_kept(tmp_path, model):
    seen = model((_plan(80_000), LIST), ("", "Done."))
    _turn(tmp_path)
    assert not any("You were stopped" in m["content"] for m in seen[-1])
    seen.clear()
    seen = model((_plan(200_000), "never sent"), ("", "Done."))
    _turn(tmp_path)
    assert "You were stopped" in seen[1][-1]["content"] and len(seen[1][-2]["thinking"]) == gateway.KEEP_THINKING


def test_going_in_circles_is_said_once_before_it_ends_the_request(tmp_path, model):
    seen = model(*[("", LIST)] * 5, ("", '<tool name="code_read">\n{"path": "a.py"}\n</tool>'), ("", "Done."))
    _turn(tmp_path)
    assert "It takes: path, pattern" in seen[5][-1]["content"] and "x = 1" in seen[6][-1]["content"]
    seen.clear()
    seen = model(("", LIST))
    _turn(tmp_path, ends="failed")             # it never says a word, even when asked to wrap up
    assert 9 <= len(seen) <= 11 and sum("ends this request" in m["content"] for m in seen[-1]) == 1


def test_after_a_plan_was_stopped_the_next_step_has_less_room(tmp_path, model):
    """2026-12-22: told to act, the model planned the whole page a second time, and no file was written."""
    edit = '<tool name="code_edit">\n{"path": "a.py", "old_text": "x = 1", "new_text": "x = 2"}\n</tool>'
    seen = model((_plan(120_000), "never sent"), (_plan(50_000), "nor this"), ("", edit), (_plan(80_000), "Done."))
    _turn(tmp_path)
    stopped = [n for n, body in enumerate(seen) if "You were stopped" in body[-1]["content"]]
    assert stopped == [1, 2] and len(seen) == 4             # 120,000 is over 90,000; 50,000 over a third of it; 80,000 isn't, once it acted
