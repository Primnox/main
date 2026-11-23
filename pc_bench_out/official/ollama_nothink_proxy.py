"""Forward OpenAI-style requests to Ollama unchanged, except that chat requests get reasoning_effort="none"
unless they set it. Lets unmodified benchmark tools (lm-eval, bfcl-eval) run Gemma 4 with thinking off,
which Ollama has no Modelfile parameter for.

  python ollama_nothink_proxy.py            # listens on 127.0.0.1:11435, forwards to 127.0.0.1:11434
"""
import json
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAM = "http://127.0.0.1:11434"
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 11435


class Proxy(BaseHTTPRequestHandler):
    def _forward(self, body=None):
        if body is not None and self.path.rstrip("/").endswith("/chat/completions"):
            try:
                payload = json.loads(body)
                payload.setdefault("reasoning_effort", "none")
                body = json.dumps(payload).encode()
            except json.JSONDecodeError:
                pass
        headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "connection")}
        req = urllib.request.Request(UPSTREAM + self.path, data=body, headers=headers, method=self.command)
        try:
            resp = urllib.request.urlopen(req, timeout=900)
        except urllib.error.HTTPError as e:
            resp = e
        self.send_response(resp.status if hasattr(resp, "status") else resp.code)
        for k, v in resp.headers.items():
            if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                self.send_header(k, v)
        self.end_headers()
        while chunk := resp.read(1 << 14):     # HTTP/1.0: the closed connection ends the body, so streams pass through
            self.wfile.write(chunk)
            self.wfile.flush()

    def do_GET(self):
        self._forward()

    def do_POST(self):
        self._forward(self.rfile.read(int(self.headers.get("Content-Length", 0))))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    print(f"no-think proxy on 127.0.0.1:{PORT} -> {UPSTREAM}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), Proxy).serve_forever()
