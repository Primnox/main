"""The memory agent: Gemma files each new memory in folders and slots and says
what it replaced, through tools, the way an assistant keeps its own notes
(memory/agent.py).

Gemma is never called here. `agent._chat` is replaced by a script of tool
calls per new memory, and a fake encoder maps text onto a few concepts so the
related memories it is shown are predictable.
"""
from __future__ import annotations

import io
import json
import math
import re
import urllib.error
import urllib.request

import pytest

from primnox2.memory import agent, folders, head
from primnox2.memory import service as memory
from primnox2.memory import verifier
from primnox2.settings import tunables
from primnox2.storage import db
from primnox2.tools import retrieval

CONCEPTS = {
    "commute": {"tram", "bike", "commute", "bus", "cycle", "cycling", "work"},
    "database": {"postgres", "mysql", "database"},
    "health": {"allergic", "penicillin", "allergy"},
    "music": {"piano", "guitar", "play"},
}


class FakeEncoder:
    def __call__(self, texts):
        out = []
        for text in texts:
            words = set(re.findall(r"[a-z]+", text.lower()))
            out.append([1.0 if words & group else 0.0 for group in CONCEPTS.values()] + [0.3])
        return out


class Gemma:
    """Answers each job from a script keyed by the new memory's text. A step is
    a list of (tool, args) calls, or a function of the messages so far that
    returns one."""

    def __init__(self, scripts):
        self.scripts = {k: list(v) for k, v in scripts.items()}
        self.jobs: list[list[dict]] = []

    def __call__(self, messages):
        new = re.search(r'New memory \[[^\]]+\]: "(.*)"', messages[1]["content"]).group(1)
        if len(messages) == 2:
            self.jobs.append(messages)
        steps = self.scripts.get(new, [])
        calls = steps.pop(0) if steps else []
        if callable(calls):
            calls = calls(messages)
        return {"message": {"role": "assistant", "content": "",
                            "tool_calls": [{"function": {"name": n, "arguments": a}} for n, a in calls]}}


def alias(messages, text):
    """The id the agent was shown for an earlier memory with this text."""
    seen = "\n".join(m.get("content") or "" for m in messages)
    return re.search(rf'(m\d+) \[[^\]]+\][^"\n]*"{re.escape(text)}"', seen).group(1)


def last_tool_reply(messages):
    return [m for m in messages if m["role"] == "tool"][-1]["content"]


@pytest.fixture(autouse=True)
def setup(monkeypatch):
    monkeypatch.setattr(retrieval, "_encoder", FakeEncoder())
    monkeypatch.setattr(retrieval, "_failed", False)
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT", "1")
    monkeypatch.delenv("PRIMNOX2_MEMORY_HEAD", raising=False)
    monkeypatch.delenv("PRIMNOX2_MEMORY_LLM_VERIFY", raising=False)
    monkeypatch.setattr(agent, "_state", {"warned": False, "down_until": 0.0, "device": None, "ready": True})
    agent.reset_stats()

    def wipe():
        with db.tx() as c:
            for table in ("memory_actions", "memory_filing", "memory_slots", "memory_folders",
                          "memory_verifications", "memories"):
                c.execute(f"DELETE FROM {table}")
    wipe()
    yield
    memory.drain_verifications()
    wipe()


def gemma(monkeypatch, scripts) -> Gemma:
    fake = Gemma(scripts)
    monkeypatch.setattr(agent, "_chat", fake)
    return fake


def said(*texts):
    out = [memory.remember(t) for t in texts]
    memory.drain_verifications()
    return [o["id"] for o in out]


def retired_by(mid):
    return memory.get(mid)["superseded_by"]


FILE = lambda slot, holds="one", kind="fact", folders_=None, memory_="new": (  # noqa: E731
    "file_memory", {"memory": memory_, "folders": folders_ or [slot.split(".")[0]], "slot": slot,
                    "holds": holds, "kind": kind})
DONE = ("done", {})
TRAM, BIKE = "I take the tram to work.", "Bought a bike, so no more tram for me."


def replace(text):
    return lambda messages: [("replace", {"old_id": alias(messages, text), "reason": "changed"})]


# ── on, off, and when Gemma cannot be reached ────────────────────────────────
def test_the_agent_is_on_by_default(monkeypatch):
    monkeypatch.delenv("PRIMNOX2_MEMORY_AGENT", raising=False)
    assert agent.enabled()


def test_flag_off_never_asks_gemma(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT", "0")
    fake = gemma(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]]})
    said(TRAM)
    assert fake.jobs == [] and folders.folders() == []


def test_with_ollama_unreachable_the_verifier_gets_the_save(monkeypatch):
    # conftest points OLLAMA_HOST at a port that refuses at once.
    monkeypatch.setattr(agent, "_state", {"warned": False, "down_until": 0.0, "device": None, "ready": False})
    monkeypatch.setenv("PRIMNOX2_MEMORY_LLM_VERIFY", "1")
    asked = []
    monkeypatch.setattr(verifier, "ask", lambda new, old: asked.append((new, old)) or verifier.Verdict("replaces", 0.99, 5))
    first, second = said("Spotify is basically my entire day.", "Switched to Apple Music, it came free with the Mac.")
    assert not agent.available()
    assert asked == [("Switched to Apple Music, it came free with the Mac.", "Spotify is basically my entire day.")]
    assert retired_by(first) == second


def test_a_gemma_that_fails_leaves_the_rules_result_and_logs_once(monkeypatch, caplog):
    def broken(messages):
        raise OSError("model blew up")

    monkeypatch.setattr(agent, "_chat", broken)
    with caplog.at_level("WARNING", logger=agent.log.name):
        first, second = said("I use Postgres", "I use MySQL")
        said("I play the piano.")
    assert retired_by(first) == second               # the rules' own decision stands
    assert len([r for r in caplog.records if "memory agent" in r.getMessage()]) == 1


LOCAL_MODEL = "gemma4:26b-a4b-it-q4_K_M"


def test_the_request_is_native_ollama_with_tools_and_the_chat_context_size(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT_MODEL", LOCAL_MODEL)   # the default is the chat's own model
    sent = []
    monkeypatch.setattr(head, "_post", lambda path, body: sent.append((path, body)) or {"message": {"content": ""}})
    agent._chat([{"role": "system", "content": "s"}, {"role": "user", "content": "u"}])
    ((path, body),) = sent
    assert path == "/api/chat" and body["model"] == agent.model_name() == LOCAL_MODEL
    assert body["think"] is False and body["stream"] is False
    assert body["options"]["num_ctx"] == tunables.get("models.ollama_context")
    assert body["options"]["temperature"] == 0
    assert {t["function"]["name"] for t in body["tools"]} == {
        "new_folder", "update_folder", "file_memory", "replace", "open_folder", "search_memory", "done"}


# ── in the cloud, through OmniRoute ──────────────────────────────────────────
class Cloud:
    """OmniRoute answering the agent with OpenAI tool calls from a Gemma script,
    every call with an id; checks that each tool answer names a call it was
    given. Requests without tools are the safety second look."""

    def __init__(self, scripts, review=None):
        self.gemma, self.review, self.bodies, self.n = Gemma(scripts), review, [], 0

    def __call__(self, body):
        self.bodies.append(body)
        if "tools" not in body:
            return self.review(body)
        messages = body["messages"]
        for i, m in enumerate(messages):
            if m["role"] == "tool":
                asked = next(p for p in reversed(messages[:i]) if p["role"] == "assistant")
                assert m["tool_call_id"] in {c["id"] for c in asked["tool_calls"]}
                assert all(isinstance(c["function"]["arguments"], str) for c in asked["tool_calls"])
        calls = []
        for c in self.gemma(messages)["message"]["tool_calls"]:
            self.n += 1
            calls.append({"id": f"c{self.n}", "type": "function",
                          "function": {"name": c["function"]["name"], "arguments": json.dumps(c["function"]["arguments"])}})
        return {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": calls}}]}


def cloud(monkeypatch, scripts, review=None) -> Cloud:
    fake = Cloud(scripts, review)
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT_MODEL", "omniroute:test/cloud-model")
    monkeypatch.setattr(agent, "_post_cloud", fake)
    monkeypatch.setattr(head, "_post", lambda path, body: pytest.fail(f"Ollama was asked: {path}"))
    return fake


def test_an_omniroute_model_runs_the_job_in_the_cloud_and_never_asks_ollama(monkeypatch):
    fake = cloud(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]],
                               BIKE: [[FILE("F1.commute")], replace(TRAM), [DONE]]})
    tram, bike = said(TRAM, BIKE)
    assert retired_by(tram) == bike
    assert {b["model"] for b in fake.bodies} == {"test/cloud-model"}
    assert all(b["temperature"] == 0 and "num_ctx" not in json.dumps(b) for b in fake.bodies)


def test_a_cloud_call_without_an_id_gets_one_the_answer_can_name(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT_MODEL", "omniroute:test/cloud-model")
    monkeypatch.setattr(agent, "_post_cloud", lambda body: {"choices": [{"message": {"tool_calls": [
        {"type": "function", "function": {"name": "done", "arguments": "{}"}}]}}]})
    (call,) = agent._chat([{"role": "system", "content": "s"}, {"role": "user", "content": "u"}])["message"]["tool_calls"]
    assert call["id"] == "call_2_0" and call["function"]["name"] == "done"


def test_a_cloud_model_that_must_reason_gets_low_reasoning_and_room_for_it(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT_MODEL", "omniroute:test/thinker")
    monkeypatch.setattr(agent, "_must_reason", set())
    bodies = []

    def gateway(body):
        bodies.append(body)
        if body["reasoning"] == {"enabled": False}:
            raise urllib.error.HTTPError("u", 400, "Reasoning is mandatory", {}, None)
        return {"choices": [{"message": {"content": "", "tool_calls": []}}]}

    monkeypatch.setattr(agent, "_post_cloud", gateway)
    turn = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
    agent._chat(turn)
    agent._chat(turn)
    assert [b["reasoning"] for b in bodies] == [{"enabled": False}, {"effort": "low"}, {"effort": "low"}]
    assert bodies[1]["max_tokens"] == agent.TURN_TOKENS + agent.REASONING_ROOM


@pytest.mark.parametrize("codes, answered, asked", [([502], True, 2), ([502, 502], False, 2), ([402], False, 1)])
def test_a_cloud_server_error_is_tried_once_more_and_nothing_else_is(monkeypatch, codes, answered, asked):
    tries = []

    def gateway(req, timeout):
        tries.append(req)
        if len(tries) <= len(codes):
            raise urllib.error.HTTPError(req.full_url, codes[len(tries) - 1], "no", {}, None)
        return io.BytesIO(b'{"choices": []}')

    monkeypatch.setattr(urllib.request, "urlopen", gateway)
    if answered:
        assert agent._post_cloud({"model": "m"}) == {"choices": []}
    else:
        with pytest.raises(urllib.error.HTTPError):
            agent._post_cloud({"model": "m"})
    assert len(tries) == asked


def _said_replaces(probability):
    tokens = ['{"relation": "', "replaces", '"}']
    logprobs = probability and {"content": [{"token": t, "logprob": -0.01,
                                             "top_logprobs": [{"token": t, "logprob": math.log(probability)}]}
                                            for t in tokens]}
    return lambda body: {"choices": [{"message": {"content": "".join(tokens)}, "logprobs": logprobs}]}


@pytest.mark.parametrize("probability, retired", [(None, False), (0.99, True)])
def test_in_the_cloud_a_safety_fact_goes_only_on_token_probabilities(monkeypatch, probability, retired):
    fake = cloud(monkeypatch, {ALLERGY: [[FILE("F1.health"), DONE]],
                               CLEAR: [[FILE("F1.health")], replace(ALLERGY), [DONE]]},
                 review=_said_replaces(probability))
    allergy, clear = said(ALLERGY, CLEAR)
    (looked,) = [b for b in fake.bodies if "tools" not in b]
    assert looked["model"] == "test/cloud-model" and ALLERGY in looked["messages"][1]["content"]
    assert (retired_by(allergy) == clear) is retired


# ── filing and replacing ─────────────────────────────────────────────────────
def test_it_files_the_new_memory_and_retires_what_it_replaced(monkeypatch):
    gemma(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]],
                        BIKE: [[FILE("F1.commute")], replace(TRAM), [DONE]]})
    tram, bike = said(TRAM, BIKE)
    assert retired_by(tram) == bike
    assert folders.filing(bike) == {"slot": "F1.commute", "slots": ["F1.commute"], "kind": "fact", "folders": ["F1"]}
    ops = [(a["op"], a["actor"]) for a in folders.actions() if a["op"] in ("file", "replace")]
    assert ops == [("file", "agent"), ("file", "agent"), ("replace", "agent")]
    assert agent.stats["retired"] == 1


def test_a_replace_across_slots_is_refused_and_the_agent_can_refile(monkeypatch):
    def refile(messages):
        assert "refused" in last_tool_reply(messages) and "F1.transport" in last_tool_reply(messages)
        name, args = FILE("F1.transport")
        return [(name, {**args, "move": True})]

    gemma(monkeypatch, {TRAM: [[FILE("F1.transport"), DONE]],
                        BIKE: [[FILE("F1.commute")], replace(TRAM), refile, replace(TRAM), [DONE]]})
    tram, bike = said(TRAM, BIKE)
    assert retired_by(tram) == bike and folders.filing(bike)["slot"] == "F1.transport"


def test_a_replace_across_slots_that_is_not_fixed_retires_nothing(monkeypatch):
    gemma(monkeypatch, {TRAM: [[FILE("F1.transport"), DONE]],
                        BIKE: [[FILE("F1.commute")], replace(TRAM), [DONE]]})
    tram, _ = said(TRAM, BIKE)
    assert retired_by(tram) is None
    assert agent.stats["refused"] >= 1


def test_done_asks_once_about_a_shared_one_value_slot_left_undecided(monkeypatch):
    def check(messages):
        assert "check first" in last_tool_reply(messages) and "F1.commute" in last_tool_reply(messages)
        return replace(TRAM)(messages) + [DONE]

    gemma(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]], BIKE: [[FILE("F1.commute"), DONE], check]})
    tram, bike = said(TRAM, BIKE)
    assert retired_by(tram) == bike and agent.stats["checks"] == 1


def test_done_again_after_the_check_leaves_both_standing(monkeypatch):
    gemma(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]], BIKE: [[FILE("F1.commute"), DONE], [DONE]]})
    tram, _ = said(TRAM, BIKE)
    assert retired_by(tram) is None and agent.stats["checks"] == 1


def test_no_check_when_the_shared_slot_holds_many(monkeypatch):
    piano, guitar = "I play the piano.", "Started learning guitar last month."
    gemma(monkeypatch, {piano: [[FILE("F1.instrument", holds="many"), DONE]],
                        guitar: [[FILE("F1.instrument", holds="many"), DONE]]})
    said(piano, guitar)
    assert agent.stats["checks"] == 0


def test_a_replace_before_filing_is_refused(monkeypatch):
    def check(messages):
        assert "file the new memory first" in last_tool_reply(messages)
        return [DONE]

    gemma(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]], BIKE: [replace(TRAM), check]})
    tram, _ = said(TRAM, BIKE)
    assert retired_by(tram) is None


def test_a_replace_of_a_memory_it_was_not_shown_is_refused(monkeypatch):
    gemma(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]],
                        BIKE: [[FILE("F1.commute"), ("replace", {"old_id": "m99", "reason": "?"}), DONE]]})
    tram, _ = said(TRAM, BIKE)
    assert retired_by(tram) is None and agent.stats["refused"] == 1


ALLERGY, CLEAR = "I'm allergic to penicillin.", "Turns out the penicillin allergy was a misdiagnosis, the test was clear."


@pytest.mark.parametrize("verdict, retired", [(None, False), (verifier.Verdict("replaces", 0.8, 5), False),
                                              (verifier.Verdict("replaces", 0.99, 5), True)])
def test_a_safety_fact_needs_a_sure_second_look(monkeypatch, verdict, retired):
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT_MODEL", LOCAL_MODEL)   # the default is the chat's own model
    looked = []
    monkeypatch.setattr(head, "review", lambda state: looked.append(state) or verdict)
    gemma(monkeypatch, {ALLERGY: [[FILE("F1.health"), DONE]],
                        CLEAR: [[FILE("F1.health")], replace(ALLERGY), [DONE]]})
    allergy, clear = said(ALLERGY, CLEAR)
    assert len(looked) == 1 and ALLERGY in looked[0] and CLEAR in looked[0]
    assert (retired_by(allergy) == clear) is retired


def test_the_rules_guess_stands_only_when_the_agent_confirms_it(monkeypatch):
    def confirm(messages):
        assert "quick rules" in messages[1]["content"]
        return [("replace", {"old_id": alias(messages, "I use Postgres"), "reason": "switched"})]

    gemma(monkeypatch, {"I use Postgres": [[FILE("F1.database"), DONE]],
                        "I use MySQL": [[FILE("F1.database")], confirm, [DONE]]})
    first, second = said("I use Postgres", "I use MySQL")
    assert retired_by(first) == second


def test_a_rules_guess_the_agent_does_not_confirm_is_undone(monkeypatch):
    gemma(monkeypatch, {"I use Postgres": [[FILE("F1.database"), DONE]],
                        "I use MySQL": [[FILE("F1.database"), DONE]]})
    first, second = said("I use Postgres", "I use MySQL")
    assert retired_by(first) is None and agent.stats["restored"] == 1


def test_a_job_that_never_files_changes_nothing_else(monkeypatch):
    gemma(monkeypatch, {"I use Postgres": [[FILE("F1.database"), DONE]], "I use MySQL": [[DONE], [DONE]]})
    first, second = said("I use Postgres", "I use MySQL")
    assert folders.filing(second) is None and agent.stats["unfiled"] == 1
    assert retired_by(first) == second               # an agent that did not do its job undoes nothing


# ── what it is shown ─────────────────────────────────────────────────────────
def test_the_first_message_holds_the_index_related_memories_and_the_new_one(monkeypatch):
    fake = gemma(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]], BIKE: [[FILE("F1.commute"), DONE]]})
    said(TRAM, BIKE)
    first = fake.jobs[1][1]["content"]
    assert "F1 Me (speaker) - slots: commute (one)" in first
    assert re.search(r'm1 \[\d{4}-\d\d-\d\d\] F1\.commute \(one\): "I take the tram to work\."', first)
    assert first.rstrip().endswith(f'New memory [{first.split("New memory [")[1][:10]}]: "{BIKE}"')
    assert fake.jobs[1][0]["content"] == agent.SYSTEM


def test_it_never_sees_what_was_said_after_the_memory_it_files(monkeypatch):
    fake = gemma(monkeypatch, {})
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT", "0")
    first, second = said(TRAM, BIKE)
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT", "1")
    agent._process(agent.Job(first, TRAM))
    shown = "\n".join(m["content"] for m in fake.jobs[0])
    assert TRAM in shown and BIKE not in shown


def test_open_folder_and_search_show_earlier_memories_with_ids(monkeypatch):
    def look(messages):
        reply = last_tool_reply(messages)
        assert re.search(r'm\d+ \[\d{4}-\d\d-\d\d\] F1\.commute \(one\): "I take the tram to work\."', reply)
        return [("search_memory", {"query": "tram"})]

    def check(messages):
        assert "tram" in last_tool_reply(messages)
        return [FILE("F1.commute"), DONE]

    gemma(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]], BIKE: [[("open_folder", {"folder": "F1"})], look, check]})
    said(TRAM, BIKE)


def test_a_folder_with_the_same_name_and_link_is_not_made_twice(monkeypatch):
    def check(messages):
        assert "already" in last_tool_reply(messages) and "F2" in last_tool_reply(messages)
        return [FILE("F2.lives_in", folders_=["F2", "F1"]), DONE]

    ana = ("new_folder", {"name": "Ana", "type": "person", "link": "my sister", "aliases": ["my sister"]})
    gemma(monkeypatch, {"My sister Ana lives in Cork.": [[ana, FILE("F2.lives_in", folders_=["F2", "F1"]), DONE]],
                        "My sister Ana moved to Galway.": [[ana], check]})
    said("My sister Ana lives in Cork.", "My sister Ana moved to Galway.")
    assert [f["name"] for f in folders.folders()] == ["Me", "Ana"]


def test_a_folder_for_the_user_is_refused_and_their_name_goes_on_f1(monkeypatch):
    def check(messages):
        assert "F1 is the user" in last_tool_reply(messages)
        return [("update_folder", {"folder": "F1", "name": "Ingrid"}), FILE("F1.job"), DONE]

    me = ("new_folder", {"name": "Ingrid", "type": "person", "link": "speaker"})
    gemma(monkeypatch, {"Hi, I'm Ingrid and I work as a nurse.": [[me], check]})
    said("Hi, I'm Ingrid and I work as a nurse.")
    assert [(f["id"], f["name"]) for f in folders.folders()] == [("F1", "Ingrid")]


def test_a_memory_can_be_filed_under_each_slot_it_sets(monkeypatch):
    gemma(monkeypatch, {"Hi, I'm Ingrid and I work as a nurse.": [[FILE("F1.name"), FILE("F1.job"), DONE]]})
    (m,) = said("Hi, I'm Ingrid and I work as a nurse.")
    assert folders.filing(m)["slots"] == ["F1.name", "F1.job"]


def test_a_memory_replaces_one_that_shares_any_of_its_slots(monkeypatch):
    first, later = "Hi, I'm Ingrid and I work as a nurse.", "I retired from nursing last month."
    gemma(monkeypatch, {first: [[FILE("F1.name"), FILE("F1.job"), DONE]],
                        later: [[FILE("F1.job")], replace(first), [DONE]]})
    a, b = said(first, later)
    assert retired_by(a) == b


def test_move_files_it_only_under_one_slot(monkeypatch):
    def move(messages):
        name, args = FILE("F1.job")
        return [(name, {**args, "move": True}), DONE]

    gemma(monkeypatch, {"Hi, I'm Ingrid and I work as a nurse.": [[FILE("F1.name"), FILE("F1.age")], move]})
    (m,) = said("Hi, I'm Ingrid and I work as a nurse.")
    assert folders.filing(m)["slots"] == ["F1.job"]


def test_a_folder_needs_a_category(monkeypatch):
    def check(messages):
        assert 'needs "category"' in last_tool_reply(messages)
        return [("new_folder", {"name": "Fjord", "category": "pet", "link": "our dog"}),
                FILE("F2.age", folders_=["F2", "F1"]), DONE]

    gemma(monkeypatch, {"Fjord, our elkhound, is seven.": [[("new_folder", {"name": "Fjord", "link": "our dog"})], check]})
    said("Fjord, our elkhound, is seven.")
    assert [(f["name"], f["type"]) for f in folders.folders()] == [("Me", "speaker"), ("Fjord", "pet")]


def test_the_steps_are_capped(monkeypatch):
    monkeypatch.setenv("PRIMNOX2_MEMORY_AGENT_STEPS", "3")
    fake = gemma(monkeypatch, {TRAM: [[("search_memory", {"query": "x"})]] * 10})
    said(TRAM)
    assert agent.stats["steps"] == 3
    assert len([m for m in fake.jobs[0] if m["role"] == "assistant"]) <= 3


# ── reading back ─────────────────────────────────────────────────────────────
def test_recall_shows_the_day_and_the_folder(monkeypatch):
    from primnox2.tools import builtins
    gemma(monkeypatch, {TRAM: [[FILE("F1.commute"), DONE]]})
    said(TRAM)
    out = builtins._recall_memory({"query": "how do I get to work"}, None)["output"]
    assert re.search(r"- \d{4}-\d\d-\d\d \[Me · commute\] I take the tram to work\.", out)


def test_the_prompt_groups_memories_by_folder(monkeypatch):
    gemma(monkeypatch, {
        TRAM: [[FILE("F1.commute"), DONE]],
        "My sister Ana lives in Cork.": [[("new_folder", {"name": "Ana", "type": "person", "link": "my sister"}),
                                          FILE("F2.lives_in", folders_=["F2"]), DONE]]})
    said(TRAM, "My sister Ana lives in Cork.")
    block = memory.render_for_prompt()
    assert re.search(r"Me:\n- I take the tram to work\. \(\d{4}-\d\d-\d\d\)", block)
    assert re.search(r"Ana \(my sister\):\n- My sister Ana lives in Cork\. \(\d{4}-\d\d-\d\d\)", block)


def test_a_replace_in_someone_elses_folder_needs_their_name(monkeypatch):
    # Ravi's move filed by mistake under Ana's folder must not retire her address.
    def check(messages):
        assert "does not name" in last_tool_reply(messages)
        return [DONE]

    ana = ("new_folder", {"name": "Ana", "type": "person", "link": "my sister", "aliases": ["my sister"]})
    cork = "My sister Ana lives in Cork."
    gemma(monkeypatch, {cork: [[ana, FILE("F2.lives_in", folders_=["F2"]), DONE]],
                        "Ravi moved to Galway.": [[FILE("F2.lives_in", folders_=["F2"])], replace(cork), check]})
    first, _ = said(cork, "Ravi moved to Galway.")
    assert retired_by(first) is None


def test_a_replace_that_names_the_owner_still_works(monkeypatch):
    ana = ("new_folder", {"name": "Ana", "type": "person", "link": "my sister", "aliases": ["my sister"]})
    cork = "My sister Ana lives in Cork."
    gemma(monkeypatch, {cork: [[ana, FILE("F2.lives_in", folders_=["F2"]), DONE]],
                        "Ana moved to Galway.": [[FILE("F2.lives_in", folders_=["F2"])], replace(cork), [DONE]]})
    first, second = said(cork, "Ana moved to Galway.")
    assert retired_by(first) == second
