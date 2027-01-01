"""Each tool is described once in a request, and always somewhere; a Code session's search shows the code.

2026-12-22, beside Claude Code on the same model: a Code request carried 46,600 characters before any code,
30,000 of them the same tools twice; and every search was followed by a call to read what it had found."""
from __future__ import annotations

import contextvars
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from primnox2.coding import sessions
from primnox2.coding import tools as code_tools
from primnox2.models import gateway
from primnox2.tools import registry, runtime
from primnox2.tools.registry import ToolContext


def prompt(folder, text="fix the bug"):
    conv = sessions.create(str(folder), mode="auto")["id"]

    def build():
        code_tools.ACTIVE.set(folder)
        # No `request`, as the scheduler calls it: that ranks the tools once a model has loaded.
        return runtime._system_prompt(conversation_id=conv, user_text=text, code_folder=folder)
    return contextvars.copy_context().run(build)


@pytest.fixture
def server():
    seen = []

    class H(BaseHTTPRequestHandler):
        refuse = 0

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            if H.refuse and "tools" in body:
                self.send_response(H.refuse)
                self.end_headers()
                self.wfile.write(b'{"error": "tools are not supported"}')
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n')

        def log_message(self, *_):
            pass
    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_port}/v1", seen, H
    s.shutdown()


class Hosted(gateway.OpenAICompatProvider):
    is_local = False                # the test's server is on this computer; what it stands in for isn't


def ask(url, text, kind=Hosted):
    p = kind(url, "k", "m")
    with gateway.offering(runtime.schemas_in(text)):
        assert "".join(p.stream([{"role": "system", "content": text}, {"role": "user", "content": "hi"}])) == "ok"


DESCRIBED = '<tool name="code_edit">{"path"'


def test_beside_the_list_the_prompt_does_not_repeat_it(server, tmp_path):
    url, seen, _H = server
    text = prompt(tmp_path)
    ask(url, text)
    sent = seen[-1]["messages"][0]["content"]
    offered = {t["function"]["name"]: t["function"] for t in seen[-1]["tools"]}
    assert DESCRIBED in text and DESCRIBED not in sent and len(sent) < 0.7 * len(text)
    # In full, since it is the only copy: they were cut at 200 characters.
    assert offered["remember"]["description"] == registry.get("remember").description
    assert len(registry.get("remember").description) > 200
    # Nothing but descriptions went: the rules, the ones by name only and the skills are all there.
    for kept in ("Do not invent:", "More tools, by name only", "Skills — extra instructions", "Always close the block"):
        assert kept in sent
    # One too long to send whole (OpenAI refuses over 1,024 characters) stays in the prompt, whole.
    for name, fn in offered.items():
        whole = registry.get(name).description
        assert len(fn["description"]) <= 1000
        assert (f'\n<tool name="{name}">{{' in sent) is (len(whole) >= 1000), name


def test_a_description_too_long_to_send_is_kept_in_the_prompt():
    long = "x" * 1000
    text = 'Available tools:\n<tool name="a">{}</tool>  — short\n<tool name="b">{}</tool>  — ' + long + "yz\nrest"
    offered = [{"function": {"name": "a", "description": "short"}}, {"function": {"name": "b", "description": long}}]
    sent = gateway._without_catalogue([{"role": "system", "content": text}], offered)[0]["content"]
    assert 'name="a"' not in sent and long + "yz\nrest" in sent


@pytest.mark.parametrize("on", [True, False])
def test_anthropics_api_gets_them_once_too(server, tmp_path, monkeypatch, on):
    url, seen, _H = server
    monkeypatch.setenv("PRIMNOX2_TOOLS_NATIVE_CALLS", "1" if on else "0")
    text = prompt(tmp_path)
    p = gateway.AnthropicProvider(url.removesuffix("/v1"), "k", "m")
    with gateway.offering(runtime.schemas_in(text)):
        try:
            list(p.stream([{"role": "system", "content": text}, {"role": "user", "content": "hi"}]))
        except Exception:                                   # the stand-in answers in OpenAI's format
            pass
    system = json.dumps(seen[0]["system"], ensure_ascii=False)
    assert ("tools" in seen[0]) is on
    assert ('<tool name=\\"code_edit\\">{' in system) is (not on) and "Do not invent:" in system


def test_every_tool_in_the_prompt_is_in_the_list_or_still_in_the_prompt(server, tmp_path):
    import re
    url, seen, _H = server
    text = prompt(tmp_path)
    ask(url, text)
    names = set(re.findall(r'^<tool name="([\w.-]+)">\{', text, re.M))
    assert len(names) > 15 and names == {t["function"]["name"] for t in seen[-1]["tools"]}


@pytest.mark.parametrize("status", [400, 404])
def test_a_model_that_refuses_the_list_gets_the_prompts_own_back(server, tmp_path, status):
    url, seen, H = server
    H.refuse = status
    text = prompt(tmp_path)
    ask(url, text)
    assert "tools" in seen[0] and "tools" not in seen[1]
    assert seen[1]["messages"][0]["content"] == text


def test_a_model_on_this_computer_reads_them_in_the_prompt(server, tmp_path):
    url, seen, _H = server
    text = prompt(tmp_path)
    ask(url, text, kind=gateway.OpenAICompatProvider)
    assert "tools" not in seen[-1] and seen[-1]["messages"][0]["content"] == text


@pytest.mark.parametrize("text,described", [
    ("fix the bug", set()), ("how full is the disk", {"system_info"}), ("plot sales.csv", set()), ("what does the attached pdf ask for?", {"read_asset"}),
    ("keep running the tests every 15 minutes", {"code_schedule", "code_add_folder"}), ("look in the other project too", {"code_schedule", "code_add_folder"}),
    ("is there a skill for this", {"find_skill"})])
def test_what_code_seldom_needs_is_named_until_it_is_asked_about(tmp_path, text, described):
    found = prompt(tmp_path, text)
    for name in ("system_info", "read_asset", "code_schedule", "code_add_folder", "find_skill"):
        assert (f'\n<tool name="{name}">{{' in found) is (name in described), name
        assert name in found                                    # by name at least, always


# ── Search ───────────────────────────────────────────────────────────────────

def search(folder, **args):
    conv = sessions.create(str(folder), mode="auto")["id"]

    def run():
        code_tools.ACTIVE.set(folder)
        return registry.get("code_search").handler(args, ToolContext(conversation_id=conv))
    return contextvars.copy_context().run(run)


def test_a_search_shows_a_small_file_whole_and_a_long_one_around_the_match(tmp_path):
    (tmp_path / "small.py").write_text("import x\n\n\ndef f():\n    return needle\n")
    (tmp_path / "long.py").write_text("".join(f"line_{n} = {n}\n" for n in range(1, 301)).replace("line_150 = 150", "needle = 150"))
    out = search(tmp_path, pattern="needle")
    text = out["output"]
    assert out["summary"] == "2 matches in 2 files"
    assert "small.py, the whole file:\n    1  import x" in text and "    5      return needle" in text
    assert "long.py, lines 142–158 of 300:" in text and "  150  needle = 150" in text and "line_141" not in text
    # As code_read writes them, so an edit can be copied from either.
    read = contextvars.copy_context()
    conv = sessions.create(str(tmp_path), mode="auto")["id"]
    read.run(code_tools.ACTIVE.set, tmp_path)
    assert read.run(registry.get("code_read").handler, {"path": "small.py"}, ToolContext(conversation_id=conv))["output"].rstrip().splitlines()[0] == "    1  import x"


def test_matches_close_together_are_shown_once(tmp_path):
    (tmp_path / "a.py").write_text("".join(f"x{n}\n" for n in range(1, 101)))
    text = search(tmp_path, pattern=r"^x(50|55|90)$")["output"]
    assert [ln for ln in text.splitlines() if ln.startswith("a.py")] == ["a.py, lines 42–63 of 100:", "a.py, lines 82–98 of 100:"]


def test_many_matches_are_a_list_and_what_has_no_room_is_named(tmp_path):
    (tmp_path / "many.py").write_text("hit\n" * 41)
    assert search(tmp_path, pattern="hit")["output"].splitlines()[0] == "many.py:1: hit"
    (tmp_path / "many.py").unlink()
    for n in range(6):
        (tmp_path / f"f{n}.py").write_text("target\n" + "pad\n" * 55)
    text = search(tmp_path, pattern="target")["output"]
    assert text.count("the whole file:") == 4 and "f5.py, not shown for length:\n  1: target" in text
    assert search(tmp_path, pattern="nowhere")["output"] == "no matches"
