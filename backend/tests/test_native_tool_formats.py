"""A tool call written in the model's own format still runs, and never shows.

Primnox teaches one grammar, `<tool name="…">{…}</tool>`. Measured 2026-11-08,
two local models leave it:

- TwIL-8B (a Qwen fine-tune) asked to play a song wrote, 3 of 3 times,
      <tool_call>tool name="list_apps">
      {"query": "music"}
      </tool>
      </tool_call>
  Qwen's wrapper fused onto Primnox's block with the `<` missing. Nothing ran,
  and the user saw `</tool_call>` as the whole reply.

- The edited Gemma 4 E2B, after launch_app and list_windows, wrote its call in
  Gemma's native tokens. Ollama's gemma4 parser took them out of the text and,
  with no tools in the request, threw the call away: 49-51 tokens generated,
  nothing delivered, 5 of 5 at temperature 0 and 10 of 10 at 1. With the tool
  names attached the same prompt returned control_window on the Spotify window.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import primnox2.tools.runtime  # noqa: F401  (registers the tools)
from primnox2.models import gateway
from primnox2.tools import runtime as rt


def _shown(reply: str, step: int = 3) -> str:
    f = rt.StreamFilter()
    return "".join(f.feed(reply[i:i + step]) for i in range(0, len(reply), step)) + f.flush()


# ── TwIL: Qwen's wrapper around (or instead of) Primnox's block ─────────────

@pytest.mark.parametrize("reply,name,args", [
    # Exactly as measured.
    ('<tool_call>tool name="list_apps">\n{"query": "music"}\n</tool>\n</tool_call>',
     "list_apps", {"query": "music"}),
    # The wrapper around a well-formed block.
    ('<tool_call>\n<tool name="list_apps">\n{"query": "music"}\n</tool>\n</tool_call>',
     "list_apps", {"query": "music"}),
    # Qwen's own shape.
    ('<tool_call>\n{"name": "web_search", "arguments": {"query": "snow grass museum"}}\n</tool_call>',
     "web_search", {"query": "snow grass museum"}),
    # Qwen's own shape with the arguments as a JSON string.
    ('<tool_call>{"name": "web_search", "arguments": "{\\"query\\": \\"snow\\"}"}</tool_call>',
     "web_search", {"query": "snow"}),
])
def test_qwen_style_tool_calls_run_and_never_show(reply, name, args):
    assert rt.parse_call(reply) == {"name": name, "arguments": args}
    assert _shown(reply).strip() == ""
    assert rt.visible_text(reply) == ""


def test_prose_before_a_qwen_style_call_is_kept():
    reply = 'Let me look.\n<tool_call>tool name="list_apps">\n{"query": "music"}\n</tool>\n</tool_call>'
    assert _shown(reply).strip() == "Let me look."
    assert rt.visible_text(reply) == "Let me look."


def test_a_qwen_style_call_to_an_unknown_tool_is_not_a_call():
    reply = '<tool_call>{"name": "format_disk", "arguments": {}}</tool_call>'
    assert rt.parse_call(reply) is None


# ── Gemma on Ollama: native calls, and calls Ollama threw away ──────────────

SYSTEM_WITH_TOOLS = ('You are Primnox.\nTools:\n<tool name="list_windows">{}</tool>\n'
                     '<tool name="control_window">{"window": "…"}</tool>\n<tool name="launch_app">…')


def _call(name: str, arguments) -> dict:
    return {"function": {"name": name, "arguments": arguments}}


@pytest.fixture()
def fake_ollama():
    """An Ollama that answers each /api/chat with the next scripted reply.
    A reply is a list of stream chunks, or an int for an HTTP error status."""
    seen: list[dict] = []
    script: list = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
            seen.append(body)
            reply = script.pop(0)
            if isinstance(reply, int):
                self.send_response(reply)
                self.end_headers()
                self.wfile.write(b'{"error":"registry.ollama.ai/library/m does not support tools"}')
                return
            self.send_response(200)
            self.end_headers()
            for chunk in reply:
                self.wfile.write((json.dumps(chunk) + "\n").encode())

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/v1", seen, script
    server.shutdown()


def _done(eval_count: int, prompt: int = 7377) -> dict:
    return {"message": {"content": ""}, "done": True, "done_reason": "stop",
            "prompt_eval_count": prompt, "eval_count": eval_count}


SWALLOWED = [_done(51)]
RECOVERED = [{"message": {"content": "", "tool_calls": [
                 _call("control_window", {"window": "win_1", "mode": "control"})]}, "done": False},
             _done(52, prompt=8362)]


def _stream(url: str, system: str = SYSTEM_WITH_TOOLS, usage: dict | None = None) -> str:
    provider = gateway.OpenAICompatProvider(url, "", "gemma4-e2b-w2w3", True, False, kind="ollama")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": "open spotify"}]
    return "".join(provider.stream(messages, usage=usage))


def test_a_native_tool_call_reaches_the_runtime_as_a_tool_block(fake_ollama):
    url, seen, script = fake_ollama
    script.append([{"message": {"content": "", "tool_calls": [_call("launch_app", {"name": "Spotify"})]},
                    "done": False}, _done(15)])
    out = _stream(url)
    assert rt.parse_call(out) == {"name": "launch_app", "arguments": {"name": "Spotify"}}
    assert _shown(out).strip() == ""
    assert len(seen) == 1


def test_native_arguments_sent_as_a_json_string_still_parse(fake_ollama):
    url, _, script = fake_ollama
    script.append([{"message": {"content": "", "tool_calls": [_call("launch_app", '{"name": "Spotify"}')]},
                    "done": False}, _done(15)])
    assert rt.parse_call(_stream(url)) == {"name": "launch_app", "arguments": {"name": "Spotify"}}


def test_a_swallowed_call_is_asked_for_once_more_with_the_tool_names(fake_ollama):
    url, seen, script = fake_ollama
    script.extend([SWALLOWED, RECOVERED])
    out = _stream(url)
    assert rt.parse_call(out) == {"name": "control_window",
                                  "arguments": {"window": "win_1", "mode": "control"}}
    assert len(seen) == 2
    assert "tools" not in seen[0]
    names = {t["function"]["name"] for t in seen[1]["tools"]}
    assert {"list_windows", "control_window", "launch_app"} <= names
    # Names only: the text catalogue already carries the arguments, and full
    # schemas measured +6,900 prompt tokens against +985 for names.
    assert all(t["function"]["parameters"] == {"type": "object", "properties": {}}
               for t in seen[1]["tools"])
    assert seen[1]["messages"] == seen[0]["messages"]


def test_both_asks_are_counted(fake_ollama):
    url, _, script = fake_ollama
    script.extend([SWALLOWED, RECOVERED])
    usage: dict = {}
    _stream(url, usage=usage)
    assert usage["output_tokens"] == 51 + 52
    assert usage["input_tokens"] == 7377 + 8362


def test_no_second_ask_when_the_prompt_offers_no_tools(fake_ollama):
    """A judge or summariser asks for prose. Attaching tools there would change
    what it is being asked, so an empty reply stays empty."""
    url, seen, script = fake_ollama
    script.append(SWALLOWED)
    assert _stream(url, system="You judge whether two replies agree. Answer yes or no.") == ""
    assert len(seen) == 1


def test_no_second_ask_when_nothing_was_generated(fake_ollama):
    url, seen, script = fake_ollama
    script.append([_done(0)])
    assert _stream(url) == ""
    assert len(seen) == 1


def test_no_second_ask_after_a_reply_with_text(fake_ollama):
    url, seen, script = fake_ollama
    script.append([{"message": {"content": "Spotify is open."}, "done": False}, _done(5)])
    assert _stream(url) == "Spotify is open."
    assert len(seen) == 1


def test_a_model_without_tool_support_ends_quietly_on_the_second_ask(fake_ollama):
    """The second ask is a recovery attempt. A model that refuses `tools` must
    leave the turn where the first ask left it, not turn it into a crash."""
    url, seen, script = fake_ollama
    script.extend([SWALLOWED, 400])
    assert _stream(url) == ""
    assert len(seen) == 2
