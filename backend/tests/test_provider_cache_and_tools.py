"""How Primnox talks to a cloud model: caching, cache counts, native tools, think words.

Found 2026-12-20 against Claude Code: only the direct Anthropic route asked for
caching, no provider's cache reads were counted (Usage showed 0 for DeepSeek),
tools were sent natively only as a retry, and "think hard" meant nothing."""
from __future__ import annotations

import io
import json

import pytest

from primnox2.models import gateway


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _stream(*chunks: dict) -> _Response:
    lines = b"".join(b"data: " + json.dumps(c).encode() + b"\n\n" for c in chunks)
    return _Response(lines + b"data: [DONE]\n\n")


@pytest.fixture
def sent(monkeypatch):
    """Every request body sent, and the reply each gets."""
    bodies: list[dict] = []
    replies: list[_Response] = []

    def fake_open(request, timeout=None):
        bodies.append(json.loads(request.data))
        return replies.pop(0) if replies else _stream(
            {"choices": [{"delta": {"content": "ok"}, "finish_reason": "stop"}],
             "usage": {"prompt_tokens": 10, "completion_tokens": 1}})

    monkeypatch.setattr(gateway, "_open", fake_open)
    return bodies, replies


LONG = "word " * 5000          # well past the smallest cacheable prefix


def _conversation():
    return [{"role": "system", "content": LONG}, {"role": "system", "content": "looked up for this question"},
            {"role": "user", "content": "first"}, {"role": "assistant", "content": "<tool name=\"x\">{}</tool>"},
            {"role": "user", "content": "result " * 50}]


def _openrouter(model):
    return gateway.OpenAICompatProvider("https://openrouter.ai/api/v1", "k", model)


# ── caching ────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("model, marked", [
    ("anthropic/claude-sonnet-5.5", True), ("google/gemini-2.0-flash-001", True),
    ("deepseek/deepseek-v4.1-flash", False), ("openai/gpt-5.6", False), ("x-ai/grok-5", False),
])
def test_only_families_that_need_markers_get_them(sent, model, marked):
    bodies, _ = sent
    list(_openrouter(model).stream(_conversation()))
    text = json.dumps(bodies[0]["messages"])
    assert ("cache_control" in text) is marked


def test_markers_sit_on_the_preamble_and_the_end_of_the_conversation(sent):
    bodies, _ = sent
    list(_openrouter("anthropic/claude-sonnet-5.5").stream(_conversation()))
    msgs = bodies[0]["messages"]
    assert msgs[0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert msgs[1]["content"] == "looked up for this question"        # changes per question: not marked
    assert msgs[-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert json.dumps(msgs).count("cache_control") == 2                 # Anthropic allows four


def test_no_markers_on_a_short_prompt_or_a_turns_first_call():
    short = [{"role": "system", "content": "hi"}, {"role": "user", "content": "a"}]
    assert gateway._mark_for_cache(short) == short
    first = [{"role": "system", "content": LONG}, {"role": "user", "content": "only one"}]
    marked = gateway._mark_for_cache(first)
    assert "cache_control" in json.dumps(marked[0]) and marked[1]["content"] == "only one"


def test_a_message_with_a_picture_gets_its_marker_on_the_text():
    msgs = [{"role": "system", "content": LONG}, {"role": "user", "content": "a"},
            {"role": "user", "content": [{"type": "image_url", "image_url": {"url": "data:image/png;base64,AA"}},
                                         {"type": "text", "text": "what is this"}]}]
    last = gateway._mark_for_cache(msgs)[-1]["content"]
    assert "cache_control" not in last[0] and last[1]["cache_control"] == {"type": "ephemeral"}


def test_openrouter_keeps_a_conversation_on_one_provider(sent):
    bodies, _ = sent
    with gateway.conversation("conv_abc"):
        list(_openrouter("deepseek/deepseek-v4.1-flash").stream(_conversation()))
        list(_openrouter("deepseek/deepseek-v4.1-flash").stream(_conversation()))
    with gateway.conversation("conv_other"):
        list(_openrouter("deepseek/deepseek-v4.1-flash").stream(_conversation()))
    ids = [b.get("session_id") for b in bodies]
    assert ids[0] and ids[0] == ids[1] != ids[2]
    assert "conv_abc" not in ids[0]                       # a hash, not Primnox's id


def test_no_session_id_off_openrouter(sent):
    bodies, _ = sent
    with gateway.conversation("conv_abc"):
        list(gateway.OpenAICompatProvider("https://api.deepseek.com/v1", "k", "deepseek-chat").stream(_conversation()))
    assert "session_id" not in bodies[0]


# ── cache counts ───────────────────────────────────────────────────────────
@pytest.mark.parametrize("reported, expected", [
    ({"prompt_tokens": 1000, "completion_tokens": 5, "prompt_tokens_details": {"cached_tokens": 800}},
     {"input_tokens": 200, "cache_read_input_tokens": 800, "output_tokens": 5}),
    ({"prompt_tokens": 1000, "completion_tokens": 5,
      "prompt_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 900}},
     {"input_tokens": 100, "cache_creation_input_tokens": 900, "output_tokens": 5}),
    ({"prompt_tokens": 1000, "completion_tokens": 5, "prompt_cache_hit_tokens": 600, "prompt_cache_miss_tokens": 400},
     {"input_tokens": 400, "cache_read_input_tokens": 600, "output_tokens": 5}),     # DeepSeek's own API
    ({"prompt_tokens": 1000, "completion_tokens": 5}, {"input_tokens": 1000, "output_tokens": 5}),
])
def test_cache_reads_and_writes_are_counted(sent, reported, expected):
    _, replies = sent
    replies.append(_stream({"choices": [{"delta": {"content": "hi"}, "finish_reason": "stop"}], "usage": reported}))
    usage: dict = {}
    list(_openrouter("deepseek/deepseek-v4.1-flash").stream(_conversation(), usage=usage))
    for key, value in expected.items():
        assert usage[key] == value, (key, usage)
    assert usage["prompt_tokens_total"] == 1000


# ── native tools ───────────────────────────────────────────────────────────
TOOLS = [{"type": "function", "function": {"name": "read_file", "description": "Read a file.",
                                            "parameters": {"type": "object", "properties": {}, "required": []}}}]


def test_a_cloud_model_is_offered_the_tools_on_every_step(sent):
    bodies, _ = sent
    with gateway.offering(TOOLS):
        list(_openrouter("deepseek/deepseek-v4.1-flash").stream(_conversation()))
    assert bodies[0]["tools"] == TOOLS


def test_a_model_on_this_computer_gets_them_only_when_forced(sent):
    bodies, _ = sent
    local = gateway.OpenAICompatProvider("http://127.0.0.1:1234/v1", "", "qwen")
    with gateway.offering(TOOLS):
        list(local.stream(_conversation()))
    with gateway.offering(TOOLS, forced=True):
        list(local.stream(_conversation()))
    assert "tools" not in bodies[0] and bodies[1]["tools"] == TOOLS


def test_native_calls_can_be_switched_off(sent, monkeypatch):
    bodies, _ = sent
    monkeypatch.setenv("PRIMNOX2_TOOLS_NATIVE_CALLS", "0")
    with gateway.offering(TOOLS):
        list(_openrouter("deepseek/deepseek-v4.1-flash").stream(_conversation()))
    assert "tools" not in bodies[0]


def test_two_native_calls_come_back_in_order_and_whole(sent):
    _, replies = sent
    replies.append(_stream(
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "a", "function": {"name": "read_file", "arguments": '{"pa'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 1, "id": "b", "function": {"name": "list_folder", "arguments": '{"path": "src"}'}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": 'th": "a.md"}'}}]}}]},
        {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}))
    text = "".join(_openrouter("deepseek/deepseek-v4.1-flash").stream(_conversation()))
    assert text.index('<tool name="read_file">') < text.index('<tool name="list_folder">')
    assert '{"path": "a.md"}' in text


def test_a_native_call_whose_text_holds_a_closing_tag_survives(sent):
    from primnox2.tools import runtime as rt
    _, replies = sent
    args = json.dumps({"path": "notes.md", "content": "see </tool> here"})
    replies.append(_stream(
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"name": "write_file", "arguments": args}}]}}]},
        {"choices": [{"delta": {}, "finish_reason": "tool_calls"}]}))
    text = "".join(_openrouter("deepseek/deepseek-v4.1-flash").stream(_conversation()))
    block = text[text.index("<tool"):]
    body = block.split("\n", 1)[1].rsplit("\n</tool>", 1)[0]
    assert json.loads(body)["content"] == "see </tool> here"
    assert rt is not None


def test_a_model_without_tool_support_is_asked_again_without_them(monkeypatch):
    import urllib.error
    bodies = []

    def fake_open(request, timeout=None):
        body = json.loads(request.data)
        bodies.append(body)
        if "tools" in body:
            raise urllib.error.HTTPError(request.full_url, 404, "No endpoints found that support tool use", {}, None)
        return _stream({"choices": [{"delta": {"content": "fine"}, "finish_reason": "stop"}]})

    monkeypatch.setattr(gateway, "_open", fake_open)
    with gateway.offering(TOOLS):
        out = "".join(_openrouter("some/old-model").stream(_conversation()))
    assert out == "fine" and "tools" in bodies[0] and "tools" not in bodies[1]


def test_the_anthropic_route_sends_tools_and_reads_tool_use(monkeypatch):
    bodies = []
    events = [
        {"type": "message_start", "message": {"usage": {"input_tokens": 5}}},
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Reading."}},
        {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "t1", "name": "read_file"}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '{"path": '}},
        {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '"a.md"}'}},
        {"type": "message_delta", "delta": {"stop_reason": "tool_use"}, "usage": {"output_tokens": 9}},
        {"type": "message_stop"},
    ]

    def fake_open(request, timeout=None):
        bodies.append(json.loads(request.data))
        return _Response(b"".join(b"data: " + json.dumps(e).encode() + b"\n\n" for e in events))

    monkeypatch.setattr(gateway, "_open", fake_open)
    provider = gateway.AnthropicProvider("https://api.anthropic.com", "k", "claude-sonnet-5-5")
    with gateway.offering(TOOLS):
        text = "".join(provider.stream([{"role": "system", "content": "s"}, {"role": "user", "content": "go"}]))
    assert bodies[0]["tools"][0] == {"name": "read_file", "description": "Read a file.",
                                     "input_schema": TOOLS[0]["function"]["parameters"]}
    assert text.startswith("Reading.") and '<tool name="read_file">\n{"path": "a.md"}\n</tool>' in text


# ── think words ────────────────────────────────────────────────────────────
@pytest.mark.parametrize("text, current, expected", [
    ("ultrathink about the cache", None, "high"),
    ("think harder about this bug", "low", "high"),
    ("think hard before you change it", None, "medium"),
    ("think hard", "high", "high"),                     # never lower than the session's
    ("what do you think of this?", "low", "low"),
    ("I think it's broken", None, None),
])
def test_think_words_raise_the_effort_for_one_request(text, current, expected):
    assert gateway.effort_from_words(text, current) == expected


# ── pictures ───────────────────────────────────────────────────────────────
PIC = [{"mime": "image/png", "data": "iVBORw0KGgo=", "name": "shot.png"}]


def _with_picture():
    return [{"role": "system", "content": "s"},
            {"role": "user", "content": "what is wrong here? [OCR: Error 404]", "images": PIC}]


def test_a_model_that_sees_gets_the_picture(sent):
    bodies, _ = sent
    list(_openrouter("openai/gpt-5.6").stream(_with_picture()))
    last = bodies[0]["messages"][-1]
    assert last["content"][0] == {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="}}
    assert last["content"][1]["text"].startswith("what is wrong here?")
    assert "images" not in last


def test_a_model_that_cannot_see_gets_the_text_only(sent):
    bodies, _ = sent
    list(_openrouter("deepseek/deepseek-v4-pro").stream(_with_picture()))
    last = bodies[0]["messages"][-1]
    assert last == {"role": "user", "content": "what is wrong here? [OCR: Error 404]"}


def test_the_anthropic_route_sends_its_own_image_part(monkeypatch):
    bodies = []

    def fake_open(request, timeout=None):
        bodies.append(json.loads(request.data))
        return _Response(b'data: {"type": "message_stop"}\n\n')

    monkeypatch.setattr(gateway, "_open", fake_open)
    list(gateway.AnthropicProvider("https://api.anthropic.com", "k", "claude-sonnet-5-5").stream(_with_picture()))
    part = bodies[0]["messages"][-1]["content"][0]
    assert part == {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "iVBORw0KGgo="}}


def test_the_privacy_mirror_keeps_pictures_on_this_pc(monkeypatch):
    from primnox2.settings import service as settings_service
    monkeypatch.setattr(settings_service, "get", lambda key, default=None: "on" if key == "privacy.mirror_enabled" else default)
    import primnox2.privacy.mirror as mirror
    monkeypatch.setattr(mirror, "ensure_model_ready", lambda timeout=0: None)

    class Session:
        to_original: dict = {}

        def scrub(self, text):
            return text

    monkeypatch.setattr(mirror, "ScrubSession", Session)
    _, out = gateway._scrub_outbound(_with_picture())
    assert all("images" not in m for m in out)
    monkeypatch.setattr(settings_service, "get", lambda key, default=None: "off" if key == "privacy.mirror_enabled" else default)
    _, kept = gateway._scrub_outbound(_with_picture())
    assert kept[-1]["images"] == PIC


def test_attached_pictures_are_resized_and_capped(tmp_path):
    from PIL import Image

    from primnox2.context import images
    paths = []
    for n in range(6):
        p = tmp_path / f"p{n}.png"
        Image.new("RGB", (4000, 1000), (n * 30, 0, 0)).save(p)
        paths.append({"kind": "image", "path": str(p), "original_name": p.name})
    out = images.for_assets(paths + [{"kind": "pdf", "path": str(tmp_path / "x.pdf")}])
    assert len(out) == images.MAX_IMAGES and out[0]["mime"] == "image/jpeg"
    import base64
    import io as _io
    with Image.open(_io.BytesIO(base64.b64decode(out[0]["data"]))) as im:
        assert max(im.size) == images.MAX_SIDE


# ── OpenRouter's own list of what each model takes ─────────────────────────
def test_openrouters_list_decides_who_sees_pictures(sent, monkeypatch):
    """2026-12-21, a real call: DeepSeek V4.1 Flash takes images on OpenRouter, the
    family table said it didn't, and a picture of "ERROR 418" got "Hello, World!"."""
    from primnox2.models import or_catalogue
    monkeypatch.setattr(or_catalogue, "_ensure", lambda: None)
    monkeypatch.setattr(or_catalogue, "_models", or_catalogue._absorb([
        {"id": "deepseek/deepseek-v4.1-flash-1214", "architecture": {"input_modalities": ["text", "image"]},
         "supported_parameters": ["tools"]},
        {"id": "mistralai/pixtral-large-2502", "architecture": {"input_modalities": ["text", "image"]},
         "supported_parameters": ["temperature"]}]))
    bodies, _ = sent
    list(_openrouter("deepseek/deepseek-v4.1-flash-1214").stream(_with_picture()))
    assert bodies[0]["messages"][-1]["content"][0]["type"] == "image_url"
    with gateway.offering(TOOLS):
        list(_openrouter("mistralai/pixtral-large-2502").stream(_conversation()))
    assert "tools" not in bodies[1]                       # no 404 round trip
    assert or_catalogue.takes_images("deepseek/deepseek-v4.1-flash-1214:free") is True
    assert or_catalogue.takes_images("unknown/model") is None


def test_a_picture_waits_for_the_list_and_words_do_not(monkeypatch):
    """2027-01-01: the first message after an install was answered without its screenshot, for the list was still on its way."""
    import threading
    import time as clock

    from primnox2.models import or_catalogue
    monkeypatch.setattr(or_catalogue, "_ensure", lambda: None)
    monkeypatch.setattr(or_catalogue, "_models", {})
    monkeypatch.setattr(or_catalogue, "_fetching", True)
    base, model = "https://openrouter.ai/api/v1", "somebody/new-model"
    began = clock.monotonic()
    assert gateway._can_see(base, model, gateway._wait_for([{"role": "user", "content": "hi"}])) is False
    assert clock.monotonic() - began < 0.2

    def arrives():
        or_catalogue._models = or_catalogue._absorb([{"id": model, "architecture": {"input_modalities": ["text", "image"]}}])
        or_catalogue._fetching = False
    threading.Timer(0.3, arrives).start()
    assert gateway._can_see(base, model, gateway._wait_for(_with_picture())) is True
    # It couldn't be had: no waiting for what isn't coming, and the table knows the credits' model.
    or_catalogue._models = {}
    began = clock.monotonic()
    assert gateway._can_see(base, model, 5.0) is False
    assert gateway._can_see(base, "deepseek/deepseek-v4.1-flash-1214", 5.0) is True
    assert gateway._can_see(base, "deepseek/deepseek-v4-pro", 5.0) is False
    assert clock.monotonic() - began < 0.5


def test_a_whole_screen_stays_large_enough_to_read(tmp_path):
    """At 1568 the small words of a 2560 x 1440 screenshot were misread."""
    import base64
    import io as _io

    from PIL import Image

    from primnox2.context import images
    at = tmp_path / "screen.png"
    Image.new("RGB", (1920, 1080), "white").save(at)
    [got] = images.for_assets([{"kind": "image", "path": str(at), "original_name": at.name}])
    with Image.open(_io.BytesIO(base64.b64decode(got["data"]))) as im:
        assert im.size == (1920, 1080)


def test_the_window_comes_from_openrouters_list(monkeypatch):
    """2026-12-21: DeepSeek V4.1 Flash ran at the table's 64,000 tokens; it takes 1,048,576."""
    from primnox2.models import or_catalogue
    monkeypatch.setattr(or_catalogue, "_ensure", lambda: None)
    monkeypatch.setattr(or_catalogue, "_models", or_catalogue._absorb([
        {"id": "deepseek/deepseek-v4.1-flash-1214", "context_length": 1048576}]))
    p = _openrouter("deepseek/deepseek-v4.1-flash-1214")
    assert gateway.context_window_info(p, p.model) == (1048576, "provider")


def test_openrouter_is_not_sent_anthropic_headers():
    """Given anthropic-version, OpenRouter lists models in Anthropic's format under other names."""
    from primnox2.settings.connections import _headers
    to_or = _headers("k", "https://openrouter.ai/api/v1")
    assert to_or["Authorization"] == "Bearer k" and "anthropic-version" not in to_or and "x-api-key" not in to_or
    elsewhere = _headers("k", "https://api.anthropic.com")
    assert elsewhere["x-api-key"] == "k" and elsewhere["anthropic-version"]


# ── one preamble ───────────────────────────────────────────────────────────
@pytest.mark.parametrize("url, model, apart", [
    ("http://127.0.0.1:1234/v1", "qwen3.5-4b", False), ("https://api.example.com/v1", "qwen3.5-35b", False),
    ("https://openrouter.ai/api/v1", "qwen/qwen3.5-35b", False), ("https://openrouter.ai/api/v1", "anthropic/claude-sonnet-5.5", True),
])
def test_the_instructions_are_one_message_at_the_start(sent, url, model, apart):
    """Qwen 3.5's template answers a second system message with a 500, so every chat with something on the to-do list,
    a project or a memory failed on LM Studio and llama.cpp (2026-12-25)."""
    bodies, _ = sent
    list(gateway.OpenAICompatProvider(url, "k", model, model != "x", False, kind="custom").stream(_conversation()))
    roles = [m["role"] for m in bodies[0]["messages"]]
    assert roles == ["system"] * (2 if apart else 1) + ["user", "assistant", "user"]
    if not apart:
        first = bodies[0]["messages"][0]["content"]
        assert first.startswith("word ") and first.endswith("\n\nlooked up for this question")


def test_openrouter_is_told_that_it_is_primnox_and_nobody_else_is(monkeypatch):
    """Everybody's own list of requests there said "App: Unknown"."""
    import urllib.request
    asked: list = []

    def opened(request, timeout=None):
        asked.append({k.lower(): v for k, v in request.header_items()})
        raise OSError("enough")
    monkeypatch.setattr(gateway, "_open", opened)
    for url in ("https://openrouter.ai/api/v1", "https://api.deepseek.com/v1", "http://127.0.0.1:1234/v1"):
        try:
            list(gateway.OpenAICompatProvider(url, "k", "some/model").stream([{"role": "user", "content": "hi"}]))
        except Exception:                                   # noqa: BLE001 - it was only to be asked
            pass
    assert asked[0]["http-referer"] == "https://primnox.tech" and asked[0]["x-openrouter-title"] == "Primnox"
    assert len(asked) >= 3 and all("http-referer" not in h and "x-openrouter-title" not in h for h in asked if h is not asked[0])
    assert urllib.request
