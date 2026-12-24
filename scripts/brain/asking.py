"""What Primnox sends a model for one message of a chat, built by the app itself: for the lessons and for the exam.

A window of about 8,000 tokens gets the short instructions and a dozen tools, one of 32,000 all of them
(tools/runtime.py), so both are asked for here. The app must have a home of its own first (`home`)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
SMALL, FULL = 6_144, 26_000                     # what a model with 8k and 32k has left beside its reply


def home() -> None:
    """An empty Primnox, thrown away with the process."""
    folder = tempfile.mkdtemp(prefix="primnox-brain-")
    os.environ.update(PRIMNOX2_HOME=folder, PRIMNOX_HOME=folder, HF_HUB_OFFLINE="1", TQDM_DISABLE="1")
    from primnox2.storage import db
    db.configure(Path(folder) / "brain.db")
    db.init()
    from primnox2.context import service as context
    from primnox2.memory import agent
    from primnox2.models import gateway
    from primnox2.tools import runtime  # noqa: F401 - its tools register themselves
    agent.submit = lambda *a, **k: None
    here = gateway.OpenAICompatProvider("http://127.0.0.1:11434/v1", "", "brain")       # nothing is sent there: it only says "on this PC"
    gateway.active_provider = lambda: (here, "brain")
    context.provider_for = lambda *a: (here, "brain")


def _empty() -> None:
    from primnox2.storage import db
    with db.tx() as c:
        c.execute("PRAGMA defer_foreign_keys = ON")
        for table in ("messages", "turns", "conversations", "memories", "memory_lately", "memory_lately_read"):
            c.execute(f"DELETE FROM {table}")   # noqa: S608 - the names above


def for_chat(known: "list[str]", said: "list[str]", window: int, incognito: bool = False, replies: "list[str] | None" = None) -> "list[dict]":
    """The messages for the last of `said`, with the ones before it answered."""
    from primnox2.chat import turns
    from primnox2.context import service as context
    from primnox2.memory import service as memory
    from primnox2.tools import runtime
    _empty()
    for fact in known:
        memory.remember(fact)
    cid = turns.create_conversation(incognito=True)["id"] if incognito else turns.create_conversation()["id"]
    for i, text in enumerate(said):
        turn = turns.create_turn(cid, text)["turn_id"]
        if i < len(said) - 1:
            turns.complete(turn, (replies or [])[i] if i < len(replies or []) else "Okay.")
    tools = runtime.system_prompt(incognito=incognito, conversation_id=cid, user_text=said[-1], budget=window)
    bundle = context.build(cid, said[-1], turn_id=turn, extra_system=tools, read_moment=True, budget=window)
    return [{"role": m["role"], "content": m["content"]} for m in bundle.messages]


def after(messages: "list[dict]", did: dict, request: str) -> "list[dict]":
    """The same, one step on: the tool was called, and this came back."""
    from primnox2.tools import registry, runtime
    result = {"tool": did["call"], **did["result"]}
    block = call_block(did["call"], did["arguments"])
    return [*messages, {"role": "assistant", "content": block},
            {"role": "user", "content": runtime.format_result(result, reading=did["call"] in registry.READING_TOOLS, request=request)}]


def call_block(name: str, arguments: dict) -> str:
    """A call as the instructions ask for it. Code goes in without JSON."""
    body = arguments["code"] if name in ("run_python", "run_node") else arguments["command"] if name == "run_shell" else json.dumps(arguments, ensure_ascii=False)
    return f'<tool name="{name}">\n{body}\n</tool>'


def first_move(reply: str) -> "tuple[str, dict]":
    """The tool that is called, or "answer"."""
    from primnox2.tools import runtime
    call = runtime.parse_call(reply)
    if call is None:
        return "answer", {}
    return call["name"], {"malformed": call["malformed"]} if call.get("malformed") else call.get("arguments") or {}
