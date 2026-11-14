"""models/oneshot.py: one structured, non-streaming call to the local model.

The HTTP layer is injected, so these tests check the contract (schema sent,
fences stripped, one repair, errors as values, local only) without a model.
"""
from __future__ import annotations

import json

from primnox2.models import oneshot

SCHEMA = {"type": "object", "properties": {"say": {"type": "string"}}, "required": ["say"]}


class FakePost:
    def __init__(self, *contents, status=200):
        self.contents = list(contents)
        self.status = status
        self.calls = []

    def __call__(self, url, payload, timeout):
        self.calls.append((url, payload))
        if self.status != 200:
            raise oneshot.HttpError(self.status, "nope")
        content = self.contents.pop(0) if len(self.contents) > 1 else self.contents[0]
        return {"message": {"content": content}}


def call(post, **kw):
    kw.setdefault("model", "gemma4:26b-a4b-it-q4_K_M")
    kw.setdefault("base_url", "http://127.0.0.1:11434")
    return oneshot.complete_json([{"role": "user", "content": "hi"}], SCHEMA, post=post, **kw)


def test_valid_json_comes_back_as_data():
    post = FakePost('{"say": "Insert 30."}')
    result = call(post)
    assert result.ok and result.data == {"say": "Insert 30."} and result.attempts == 1


def test_the_schema_goes_to_ollama_as_format_with_thinking_off():
    post = FakePost('{"say": "x"}')
    call(post, max_tokens=300)
    url, payload = post.calls[0]
    assert url == "http://127.0.0.1:11434/api/chat"
    assert payload["format"] == SCHEMA and payload["stream"] is False and payload["think"] is False
    assert payload["options"]["num_predict"] == 300 and payload["options"]["num_ctx"] > 0


def test_a_v1_base_url_is_trimmed_to_the_native_root():
    post = FakePost('{"say": "x"}')
    call(post, base_url="http://localhost:11434/v1")
    assert post.calls[0][0] == "http://localhost:11434/api/chat"


def test_a_fenced_answer_is_unwrapped():
    post = FakePost('Here you go:\n```json\n{"say": "fenced"}\n```')
    assert call(post).data == {"say": "fenced"}


def test_malformed_json_gets_one_repair_request():
    post = FakePost('{"say": "unterminated', '{"say": "fixed"}')
    result = call(post)
    assert result.ok and result.data == {"say": "fixed"} and result.attempts == 2
    repair_messages = post.calls[1][1]["messages"]
    assert "valid JSON" in repair_messages[-1]["content"]


def test_malformed_twice_is_an_error_value_not_an_exception():
    post = FakePost("not json", "still not json")
    result = call(post)
    assert not result.ok and result.data is None and "JSON" in result.error
    assert result.attempts == 2


def test_a_json_array_is_not_an_object():
    post = FakePost('["a"]', '["a"]')
    assert not call(post).ok


def test_an_http_failure_is_an_error_value():
    result = call(FakePost("", status=500))
    assert not result.ok and "500" in result.error


def test_a_cloud_active_provider_is_refused(monkeypatch):
    """Study planning sends the learner's own material. It never leaves the
    machine on its own: no local model means no plan, not a cloud fallback."""
    class Cloud:
        base_url = "https://api.example.com/v1"
    monkeypatch.setattr(oneshot.gateway, "active_provider", lambda: (Cloud(), "big-model"))
    result = oneshot.complete_json([{"role": "user", "content": "hi"}], SCHEMA,
                                   post=FakePost('{"say": "x"}'))
    assert not result.ok and "local model" in result.error


def test_the_active_local_provider_is_used_when_none_is_named(monkeypatch):
    class Local:
        base_url = "http://127.0.0.1:11434/v1"
    monkeypatch.setattr(oneshot.gateway, "active_provider", lambda: (Local(), "gemma4:26b"))
    post = FakePost('{"say": "x"}')
    oneshot.complete_json([{"role": "user", "content": "hi"}], SCHEMA, post=post)
    assert post.calls[0][1]["model"] == "gemma4:26b"


def test_raw_text_is_kept_for_diagnostics():
    post = FakePost('{"say": "x"}')
    assert json.loads(call(post).raw) == {"say": "x"}


def test_a_local_address_that_forwards_to_the_cloud_is_refused(monkeypatch):
    class Gateway:
        base_url = "http://127.0.0.1:20128/v1"
        is_local = False
    monkeypatch.setattr(oneshot.gateway, "active_provider", lambda: (Gateway(), "routed-model"))
    post = FakePost('{"say": "x"}')
    result = oneshot.complete_json([{"role": "user", "content": "hi"}], SCHEMA, post=post)
    assert not result.ok and "local model" in result.error
    assert post.calls == []


def test_an_explicit_cloud_address_is_refused():
    post = FakePost('{"say": "x"}')
    result = oneshot.complete_json([{"role": "user", "content": "hi"}], SCHEMA, model="m",
                                   base_url="https://api.example.com", post=post)
    assert not result.ok and post.calls == []


# ── Study's cloud consent ───────────────────────────────────────────────────
class CloudChat:
    """A cloud chat provider: what it was asked, and replies in order."""
    base_url = "https://api.example.com/v1"
    is_local = False
    model = "big-model"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.asked = []

    def stream(self, messages, model=None, **_):
        self.asked.append((messages, model))
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        yield from (reply[:5], reply[5:])


def _study(monkeypatch, provider, consent, content="plan binary search", scrub=None):
    monkeypatch.setattr(oneshot.gateway, "active_provider", lambda: (provider, provider.model))
    # The mirror is the gateway's; these tests stand in for it, so they don't
    # load a detector model and can say exactly what it hid.
    monkeypatch.setattr(oneshot.gateway, "_scrub_outbound", scrub or (lambda m: (None, m)))
    if consent:
        monkeypatch.setenv("PRIMNOX2_STUDY_CLOUD", "on")
    else:
        monkeypatch.delenv("PRIMNOX2_STUDY_CLOUD", raising=False)
    return oneshot.complete_json_for_study([{"role": "user", "content": content}], SCHEMA)


class FakeMirror:
    """A scrub that hides the values it is given behind §LABEL_n§ placeholders
    and puts them back, as privacy/mirror.py's ScrubSession does."""

    def __init__(self, **hidden):
        self.to_original = {f"§{label}_1§": value for label, value in hidden.items()}
        self.seen = []

    def __call__(self, messages):
        self.seen.append(messages)
        out = []
        for m in messages:
            text = m["content"]
            if m["role"] != "system":
                for ph, value in self.to_original.items():
                    text = text.replace(value, ph)
            out.append({**m, "content": text})
        return self, out

    def rehydrate(self, text):
        for ph, value in self.to_original.items():
            text = text.replace(ph, value)
        return text


def test_study_stays_local_until_the_learner_allows_the_cloud(monkeypatch):
    cloud = CloudChat('{"say": "x"}')
    result = _study(monkeypatch, cloud, consent=False)
    assert not result.ok and "Let Study use it" in result.error
    assert cloud.asked == []


def test_once_allowed_study_uses_the_active_cloud_model_with_the_schema_in_the_instructions(monkeypatch):
    cloud = CloudChat('{"say": "Halve the range."}')
    result = _study(monkeypatch, cloud, consent=True)
    assert result.ok and result.data == {"say": "Halve the range."}
    messages, model = cloud.asked[0]
    assert model == "big-model"
    assert messages[0]["role"] == "system" and '"required":["say"]' in messages[0]["content"]
    assert messages[-1]["content"] == "plan binary search"


def test_a_cloud_reply_that_is_not_json_is_repaired_once(monkeypatch):
    cloud = CloudChat("Sure! Here you go.", '```json\n{"say": "ok"}\n```')
    result = _study(monkeypatch, cloud, consent=True)
    assert result.ok and result.attempts == 2
    assert cloud.asked[1][0][-1]["content"] == oneshot.REPAIR_PROMPT


def test_a_cloud_error_comes_back_as_a_value(monkeypatch):
    class Down(CloudChat):
        def stream(self, messages, model=None, **_):
            raise OSError("connection refused")
            yield  # pragma: no cover
    result = _study(monkeypatch, Down(), consent=True)
    assert not result.ok and "cloud model didn't answer" in result.error


def test_study_consent_does_not_reach_other_callers(monkeypatch):
    """The consent is Study's: drift's judge and anything else calling
    complete_json directly stays local whatever the setting says."""
    cloud = CloudChat('{"say": "x"}')
    monkeypatch.setattr(oneshot.gateway, "active_provider", lambda: (cloud, cloud.model))
    monkeypatch.setenv("PRIMNOX2_STUDY_CLOUD", "on")
    result = oneshot.complete_json([{"role": "user", "content": "hi"}], SCHEMA, post=FakePost('{"say": "x"}'))
    assert not result.ok and cloud.asked == []


def test_a_local_model_is_still_used_natively_when_the_cloud_is_allowed(monkeypatch):
    class Local:
        base_url = "http://127.0.0.1:11434/v1"
        is_local = True
        model = "gemma4:26b"
    monkeypatch.setattr(oneshot.gateway, "active_provider", lambda: (Local(), "gemma4:26b"))
    monkeypatch.setenv("PRIMNOX2_STUDY_CLOUD", "on")
    post = FakePost('{"say": "x"}')
    result = oneshot.complete_json_for_study([{"role": "user", "content": "hi"}], SCHEMA, post=post)
    assert result.ok and post.calls[0][0].endswith("/api/chat")


# ── Study's cloud calls and the Privacy Mirror ──────────────────────────────
def test_a_study_cloud_call_sends_placeholders_and_gives_back_the_originals(monkeypatch):
    """What reaches the cloud is the scrubbed text; what reaches the lesson is
    the learner's own words."""
    mirror = FakeMirror(EMAIL="ada@example.com")
    cloud = CloudChat('{"say": "Write to §EMAIL_1§ when the range is empty."}')
    result = _study(monkeypatch, cloud, consent=True,
                    content="plan binary search for ada@example.com", scrub=mirror)
    sent = cloud.asked[0][0]
    assert all("ada@example.com" not in m["content"] for m in sent)
    assert sent[-1]["content"] == "plan binary search for §EMAIL_1§"
    assert result.ok and result.data == {"say": "Write to ada@example.com when the range is empty."}
    assert "§EMAIL_1§" not in result.raw


def test_the_schema_instruction_is_not_scrubbed(monkeypatch):
    """Primnox's own instruction goes as written, as the gateway sends a chat's
    system prompt: scrubbing it mangles the syntax the model must follow."""
    mirror = FakeMirror(EMAIL="ada@example.com")
    cloud = CloudChat('{"say": "x"}')
    _study(monkeypatch, cloud, consent=True, scrub=mirror)
    assert mirror.seen[0] == [{"role": "user", "content": "plan binary search"}]
    assert cloud.asked[0][0][0]["content"].startswith("Reply with only a JSON object")


def test_originals_are_restored_after_parsing_so_quotes_and_backslashes_survive(monkeypatch):
    """Put back into the raw text first, a path with a quote in it would end
    the JSON string early and the answer would fail to parse."""
    path = r'C:\Users\Ada "Lovelace"'
    mirror = FakeMirror(PATH=path)
    cloud = CloudChat('{"say": "Open §PATH_1§ first.", "§PATH_1§": ["§PATH_1§"]}')
    result = _study(monkeypatch, cloud, consent=True, content=f"notes are in {path}", scrub=mirror)
    assert result.ok
    assert result.data == {"say": f"Open {path} first.", path: [path]}


def test_a_repair_shows_the_model_its_own_scrubbed_reply(monkeypatch):
    mirror = FakeMirror(EMAIL="ada@example.com")
    cloud = CloudChat("Sure, §EMAIL_1§!", '{"say": "ok"}')
    result = _study(monkeypatch, cloud, consent=True, content="for ada@example.com", scrub=mirror)
    assert result.ok and result.attempts == 2
    retry = cloud.asked[1][0]
    assert all("ada@example.com" not in m["content"] for m in retry)
    assert retry[-2] == {"role": "assistant", "content": "Sure, §EMAIL_1§!"}


def test_the_learners_brief_is_in_the_user_message_where_the_mirror_reaches_it():
    """The system message is sent as written; the brief is the learner's text."""
    from primnox2.study import prompts
    brief = "Exam on Friday; email results to ada@example.com"
    built = [
        prompts.outline_messages("AVL rotations", level="beginner", brief=brief, sources=None,
                                 max_objects=8, max_beats=4),
        prompts.narration_messages(title="AVL", level="beginner", brief=brief, goal="g",
                                   steps=["Insert 30."], drawn=[], sources=None, max_words=40),
        prompts.narration_messages(title="TCP", level="beginner", brief=brief, goal="g",
                                   steps=["SYN"], drawn=[], sources=None, max_words=40,
                                   can_draw=False),
    ]
    for system, user in built:
        assert brief not in system["content"]
        assert f"Keep in mind:\n{brief}" in user["content"]
