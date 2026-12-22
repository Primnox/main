"""A stand-in for a hosted model that answers with exact timing, so what is left is Primnox's own time.

The newest question steers it: `[words=200,ms=5]` streams that many words, one every that many ms;
`[tool=run_python]` asks for that tool once; `[cut]` drops the connection half way; `[status=500]`."""
from __future__ import annotations

import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Model:
    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.connections = 0
        outer = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def setup(self):
                outer.connections += 1
                super().setup()

            def _chunk(self, data: bytes) -> None:
                self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data))
                self.wfile.flush()

            def _say(self, delta: dict, finish=None) -> None:
                self._chunk(b"data: " + json.dumps({"choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}).encode() + b"\n\n")

            def do_GET(self):
                body = b'{"data": [{"id": "bench"}]}'
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                raw = self.rfile.read(int(self.headers["Content-Length"]))
                body = json.loads(raw)
                rec = {"at": time.time(), "bytes": len(raw), "messages": body["messages"], "tools": len(body.get("tools") or [])}
                outer.requests.append(rec)
                users = [m for m in body["messages"] if m["role"] == "user"]
                last = json.dumps(users[-1]["content"]) if users else ""
                m = re.search(r"\[status=(\d+)\]", last)
                if m:
                    self.send_response(int(m[1]))
                    self.send_header("Content-Length", "2")
                    self.end_headers()
                    self.wfile.write(b"{}")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                tool = re.search(r"\[tool=(\w+)(?: (\{.*?\}))?\]", last)
                asked = tool and not any(m["role"] in ("tool",) or "<tool" in str(m.get("content")) and m["role"] == "assistant"
                                         for m in body["messages"][body["messages"].index(users[-1]):])
                try:
                    if "running summary" in str(body["messages"][0].get("content")):
                        self._say({"content": json.dumps({"summary": "They talked about the plan. " * 20})})
                    elif asked:
                        args = json.loads(json.loads('"' + tool[2] + '"')) if tool[2] else {}
                        self._say({"content": f'<tool name="{tool[1]}">{json.dumps(args)}</tool>'})
                    else:
                        spec = re.search(r"\[words=(\d+),ms=([\d.]+)\]", last)
                        n, ms = (int(spec[1]), float(spec[2])) if spec else (5, 0)
                        for i in range(n):
                            if "[cut]" in last and i == n // 2:
                                self.close_connection = True
                                self.connection.close()
                                return
                            self._say({"content": f"word{i} "})
                            if ms:
                                time.sleep(ms / 1000)
                    self._say({}, "stop")
                    self._chunk(b'data: {"choices": [], "usage": {"prompt_tokens": %d, "completion_tokens": 5}}\n\n' % (len(raw) // 4))
                    self._chunk(b"data: [DONE]\n\n")
                    self._chunk(b"")
                    rec["done"] = time.time()
                except OSError:
                    rec["dropped"] = time.time()

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
