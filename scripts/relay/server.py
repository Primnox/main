"""A stand-in model server that hands each request to an agent, file by file.

    python -m scripts.relay.server --dir /path/to/queue --port 4200

Primnox talks to it as to any OpenAI-compatible endpoint (PRIMNOX_BASE_URL).
Each chat request is written to the queue directory; whoever is playing the
model — an agent driving `scripts.relay.brain` — writes the reply, and the
relay streams it back. Nothing here calls a real model, so a whole test run
needs no API key: the point is to exercise Primnox end to end (history,
tools, memory, the sandbox) with a model it cannot tell apart from a slow
cloud route.

It also answers Ollama's native `/api/chat` (non-streaming, with a JSON
schema as `format`), which is how Study plans a lesson: `models.oneshot`
only ever calls a local model, so for a Study run Primnox is started with
PRIMNOX_PROVIDER_KIND=local and the schema is shown to the brain.

For token measurement it can also run without a brain:

    --auto     answer every request at once: the text after an "AUTO-REPLY:"
               line in the latest message (\n for newlines), else "ok". A test
               can script tool calls this way and drive 40-turn chats free.
    --usage    end each streamed reply with an OpenAI-style usage chunk
               (prompt/completion tokens, counted as characters / 4), so
               Primnox's own usage accounting can be checked against it.

Every request is logged to requests.jsonl in the queue: how big its system
prompt and its messages were, and what was reported as usage.

Timing is the one thing it has to get right. Primnox gives a cloud route
120 s between bytes and 180 s for the whole reply (gateway._timeouts), so the
relay sends an SSE comment every few seconds while it waits — Primnox skips
lines that are not `data:` — and gives up at REPLY_DEADLINE_S with an error
the turn reports, rather than letting the socket die mid-wait.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPLY_DEADLINE_S = 170.0
USAGE_CHARS_PER_TOKEN = 4.0
KEEPALIVE_S = 5.0
POLL_S = 0.25
CHUNK_CHARS = 160


def system_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _text(content) -> str:
    """OpenAI content is a string or a list of parts; the brain reads text."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                parts.append(part.get("text", ""))
            elif isinstance(part, dict):
                parts.append(f"[{part.get('type', 'part')} omitted]")
        return "\n".join(parts)
    return str(content)


def _auto_reply(record: dict) -> str:
    for m in reversed(record["messages"]):
        content = m.get("content") or ""
        for line in content.splitlines():
            if line.startswith("AUTO-REPLY:"):
                return line[len("AUTO-REPLY:"):].strip().replace("\\n", "\n")
        if m.get("role") == "user":
            break
    return "ok"


def log_request(queue: Path, record: dict, body: dict, route: str, extra: dict | None = None) -> dict:
    system = "\n\n".join(_text(m.get("content")) for m in body.get("messages", [])
                         if m.get("role") == "system")
    message_chars = sum(len(m["content"]) for m in record["messages"])
    users = [m for m in record["messages"] if m.get("role") == "user"]
    row = {"id": record["id"], "t": record["created"], "route": route,
           "n_messages": len(record["messages"]), "system_chars": len(system),
           "message_chars": message_chars, "total_chars": len(system) + message_chars,
           "last_user_chars": len(users[-1]["content"]) if users else 0,
           "first_user": (users[0]["content"][:60] if users else ""), **(extra or {})}
    with (queue / "requests.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    return row


def enqueue(queue: Path, body: dict) -> str:
    request_id = f"{int(time.time() * 1000)}_{secrets.token_hex(3)}"
    system = "\n\n".join(_text(m.get("content")) for m in body.get("messages", [])
                         if m.get("role") == "system")
    digest = system_hash(system)
    sys_file = queue / f"system_{digest}.txt"
    if system and not sys_file.exists():
        sys_file.write_text(system, encoding="utf-8")
    record = {
        "id": request_id,
        "created": time.time(),
        "model": body.get("model"),
        "system_hash": digest if system else None,
        "messages": [{"role": m.get("role"), "content": _text(m.get("content"))}
                     for m in body.get("messages", []) if m.get("role") != "system"],
    }
    if isinstance(body.get("format"), dict):
        record["format"] = body["format"]
    tmp = queue / f".req_{request_id}.json"
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.rename(queue / f"req_{request_id}.json")      # appears whole, never half-written
    if AUTO:
        (queue / f"res_{request_id}.txt").write_text(_auto_reply(record), encoding="utf-8")
    log_request(queue, record, body, "ollama" if "format" in body else "openai")
    return request_id


AUTO = False
USAGE = False


def take_reply(queue: Path, request_id: str) -> str | None:
    path = queue / f"res_{request_id}.txt"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8")
    (queue / f"req_{request_id}.json").rename(queue / f"done_{request_id}.json")
    return text


def make_handler(queue: Path):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):        # one line per request, not two
            pass

        def _json(self, status: int, payload: dict) -> None:
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path.rstrip("/").endswith("/models"):
                self._json(200, {"object": "list", "data": [
                    {"id": "relay", "object": "model", "owned_by": "relay"}]})
            else:
                self._json(404, {"error": {"message": "not found"}})

        def do_POST(self):
            path = self.path.rstrip("/")
            if path.endswith("/api/chat"):
                self._ollama_chat()
                return
            if not path.endswith("/chat/completions"):
                self._json(404, {"error": {"message": "not found"}})
                return
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            request_id = enqueue(queue, body)
            print(f"[relay] request {request_id} ({len(body.get('messages', []))} messages)", flush=True)
            if body.get("stream"):
                self._stream(request_id, body)
            else:
                reply = self._wait(request_id)
                if reply is None:
                    self._json(504, {"error": {"message": "the relay's model did not answer in time"}})
                    return
                self._json(200, {
                    "id": f"relay-{request_id}", "object": "chat.completion", "model": body.get("model"),
                    "choices": [{"index": 0, "finish_reason": "stop",
                                 "message": {"role": "assistant", "content": reply}}],
                })

        def _ollama_chat(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            request_id = enqueue(queue, body)
            print(f"[relay] request {request_id} (ollama /api/chat, "
                  f"{'json schema' if 'format' in body else 'text'})", flush=True)
            reply = self._wait(request_id)
            if reply is None:
                self._json(504, {"error": "the relay's model did not answer in time"})
                return
            self._json(200, {"model": body.get("model"), "done": True,
                             "message": {"role": "assistant", "content": reply}})

        def _wait(self, request_id: str, on_tick=None) -> str | None:
            deadline = time.time() + REPLY_DEADLINE_S
            next_tick = time.time() + KEEPALIVE_S
            while time.time() < deadline:
                reply = take_reply(queue, request_id)
                if reply is not None:
                    return reply
                if on_tick and time.time() >= next_tick:
                    on_tick()
                    next_tick = time.time() + KEEPALIVE_S
                time.sleep(POLL_S)
            stale = queue / f"req_{request_id}.json"
            if stale.exists():
                stale.rename(queue / f"expired_{request_id}.json")
            return None

        def _send_chunk(self, data: bytes) -> None:
            self.wfile.write(f"{len(data):X}\r\n".encode() + data + b"\r\n")
            self.wfile.flush()

        def _stream(self, request_id: str, body: dict) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            try:
                reply = self._wait(request_id, on_tick=lambda: self._send_chunk(b": waiting\n\n"))
                if reply is None:
                    err = {"error": {"message": "the relay's model did not answer in time"}}
                    self._send_chunk(f"data: {json.dumps(err)}\n\n".encode())
                else:
                    for i in range(0, len(reply), CHUNK_CHARS):
                        chunk = {"id": f"relay-{request_id}", "object": "chat.completion.chunk",
                                 "model": body.get("model"),
                                 "choices": [{"index": 0, "delta": {"content": reply[i:i + CHUNK_CHARS]}}]}
                        self._send_chunk(f"data: {json.dumps(chunk)}\n\n".encode())
                if USAGE and reply is not None:
                    prompt = sum(len(_text(m.get("content"))) for m in body.get("messages", []))
                    usage = {"prompt_tokens": int(prompt / USAGE_CHARS_PER_TOKEN),
                             "completion_tokens": max(1, int(len(reply) / USAGE_CHARS_PER_TOKEN))}
                    with (queue / "usage.jsonl").open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"id": request_id, **usage}) + "\n")
                    chunk = {"id": f"relay-{request_id}", "object": "chat.completion.chunk",
                             "model": body.get("model"), "choices": [], "usage": usage}
                    self._send_chunk(f"data: {json.dumps(chunk)}\n\n".encode())
                self._send_chunk(b"data: [DONE]\n\n")
                self._send_chunk(b"")
            except (BrokenPipeError, ConnectionResetError):
                print(f"[relay] {request_id}: Primnox hung up before the reply", flush=True)

    return Handler


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m scripts.relay.server")
    ap.add_argument("--dir", required=True, help="queue directory shared with the brain")
    ap.add_argument("--port", type=int, default=4200)
    ap.add_argument("--auto", action="store_true", help="answer at once, no brain (see module doc)")
    ap.add_argument("--usage", action="store_true", help="report token usage on each streamed reply")
    args = ap.parse_args(argv)
    global AUTO, USAGE
    AUTO, USAGE = args.auto, args.usage
    queue = Path(args.dir)
    queue.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(queue))
    print(f"[relay] http://127.0.0.1:{args.port}/v1 · queue {queue}", flush=True)
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
