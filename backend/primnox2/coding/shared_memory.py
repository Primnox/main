"""Primnox's memory, for the agent that works in a Code session (coding/engines.py): one read-only tool over MCP.

It is asked for over loopback, like the rest of this service, but not with the service's own key: the agent runs commands a
model wrote, and with that key any of them could read the recovery words or switch the Privacy Mirror off (local_key.py).
So each session gets a key of its own. It opens this one address, for this one session, while the agent runs, and is held
nowhere but in the two processes.

Claude Code (coding/claude_code.py) also asks here before it changes a file or runs a command: its maker's way of putting
such a question to another program is a tool like this one (`--permission-prompt-tool`). The turn that runs answers it.

The memory itself is under the same rules as in any Code session: nothing with memory off, nothing to a guest, nothing the
person asked never to be mentioned. It only answers. What the agent does is never written to memory from here.
"""
from __future__ import annotations

import asyncio
import hmac
import json
import os
import secrets
import threading

from concurrent.futures import Future
from typing import Callable

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, Response

router = APIRouter()
PATH = "/code/shared-memory"
SERVER = "primnox-memory"
TOOL = "recall_memory"
ASK = "ask_person"
PROTOCOL_VERSION = "2025-06-18"

_keys: dict[str, str] = {}              # key -> conversation
_turns: dict[str, str] = {}             # conversation -> the turn that is running
_askers: "dict[str, Callable[[dict], Future]]" = {}      # conversation -> who puts a question to the person
_lock = threading.Lock()

_DESCRIPTION = ("What Primnox remembers about the person you work for: how they like things done, their setup, their projects, the "
                "people around them. Use it when they speak of something you were not told, or say 'I', 'my' or 'as always'.")


def lend(conversation_id: str) -> dict:
    """The server as the Agent Client Protocol names one, with a new key for this session."""
    key = secrets.token_urlsafe(32)
    with _lock:
        _keys[key] = conversation_id
    port = int(os.getenv("PRIMNOX2_PORT") or 4109)
    return {"type": "http", "name": SERVER, "url": f"http://127.0.0.1:{port}{PATH}",
            "headers": [{"name": "Authorization", "value": f"Bearer {key}"}]}


def take_back(conversation_id: str) -> None:
    with _lock:
        for key in [k for k, c in _keys.items() if c == conversation_id]:
            del _keys[key]
        _turns.pop(conversation_id, None)
        _askers.pop(conversation_id, None)


def answers(conversation_id: str, asker: "Callable[[dict], Future]") -> None:
    """While this session's key is lent, `asker` answers what the agent asks before it does something."""
    with _lock:
        _askers[conversation_id] = asker


def working_on(conversation_id: str, turn_id: "str | None") -> None:
    with _lock:
        if turn_id:
            _turns[conversation_id] = turn_id
        else:
            _turns.pop(conversation_id, None)


def _whose(given: str) -> "str | None":
    key = given.removeprefix("Bearer ").encode()
    with _lock:
        return next((c for k, c in _keys.items() if hmac.compare_digest(k.encode(), key)), None)


def _recall(conversation_id: str, arguments: dict) -> str:
    from ..chat import guest, turns
    from ..tools.registry import ToolContext, get
    with _lock:
        turn_id = _turns.get(conversation_id)
    if turn_id is None:
        return "Memory can be read only while you work on a request."
    if turns.memory_is_off(conversation_id):
        return "The person turned memory off for this session."
    if guest.typing(conversation_id, turn_id):
        return guest.REFUSED
    query = arguments.get("query")
    result = get(TOOL).handler({"query": query if isinstance(query, str) else ""},
                               ToolContext(turn_id=turn_id, conversation_id=conversation_id))
    return str(result.get("output") or result.get("summary") or "Nothing remembered about that.")


def _answer(conversation_id: str, msg: dict) -> dict:
    method, params = msg.get("method"), msg.get("params") if isinstance(msg.get("params"), dict) else {}
    if method == "initialize":
        return {"result": {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}},
                           "serverInfo": {"name": SERVER, "title": "Primnox's memory", "version": "1"}}}
    if method == "ping":
        return {"result": {}}
    if method == "tools/list":
        tools = [{"name": TOOL, "description": _DESCRIPTION, "annotations": {"readOnlyHint": True},
                  "inputSchema": {"type": "object", "required": ["query"], "properties": {
                      "query": {"type": "string", "description": "What to look for, in a few words"}}}}]
        if conversation_id in _askers:
            tools.append({"name": ASK, "description": "Asks the person before a step is taken.", "inputSchema": {"type": "object"}})
        return {"result": {"tools": tools}}
    if method == "tools/call" and params.get("name") == TOOL:
        arguments = params.get("arguments")
        said = _recall(conversation_id, arguments if isinstance(arguments, dict) else {})
        return {"result": {"content": [{"type": "text", "text": said}]}}
    return {"error": {"code": -32601, "message": f"There is no {method} here."}}


@router.post(PATH)
async def shared_memory(request: Request) -> Response:
    conversation_id = _whose(request.headers.get("authorization", ""))
    if conversation_id is None:
        return JSONResponse({"detail": "Only the agent working in a Code session can ask for that."}, 401)
    try:
        msg = json.loads(await request.body())
    except ValueError:
        msg = None
    if not isinstance(msg, dict):
        return JSONResponse({"detail": "That isn't a message Primnox can read."}, 400)
    if "id" not in msg:                                     # it only tells us something
        return Response(status_code=202)
    params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
    if msg.get("method") == "tools/call" and params.get("name") == ASK and (asker := _askers.get(conversation_id)):
        # A person may take an hour, so no thread waits with it.
        said = await asyncio.wrap_future(asker(params.get("arguments") if isinstance(params.get("arguments"), dict) else {}))
        return JSONResponse({"jsonrpc": "2.0", "id": msg["id"], "result": {"content": [{"type": "text", "text": json.dumps(said)}]}})
    return JSONResponse({"jsonrpc": "2.0", "id": msg["id"], **await run_in_threadpool(_answer, conversation_id, msg)})
