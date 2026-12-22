"""A real Primnox engine in a data folder of its own, driven over HTTP and its socket like the window does."""
from __future__ import annotations

import atexit
import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

import psutil
from websockets.sync.client import connect

BACKEND = Path(__file__).resolve().parents[2] / "backend"
FINAL = {"turn.completed", "turn.failed", "turn.cancelled"}


class Engine:
    def __init__(self, model_url: str, port: int = 4177, home: str | None = None, **env: str) -> None:
        self.port, self.base = port, f"http://127.0.0.1:{port}"
        self.home = Path(home or tempfile.mkdtemp(prefix="primnox-bench-"))
        self.env = {**os.environ, "PRIMNOX2_HOME": str(self.home), "PRIMNOX2_PORT": str(port), "PRIMNOX2_KEYRING": "memory",
                    "PRIMNOX_BASE_URL": model_url, "PRIMNOX_MODEL": "bench", "PRIMNOX_API_KEY": "bench", "PRIMNOX_API_TYPE": "openai",
                    "PRIMNOX2_CHAT_SMART_TITLES": "0", "PRIMNOX2_MEMORY_AGENT": "0", "PRIMNOX2_DRIFT_CHAT_CHECKS": "0", "PRIMNOX2_MEMORY_PROBE": "0",
                    "OLLAMA_HOST": "http://127.0.0.1:9", "NO_PROXY": "127.0.0.1,localhost", **env}
        self.events: list[tuple[float, dict]] = []
        self._new = threading.Condition()
        self.proc = None

    def start(self) -> float:
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", self.port)) == 0:
                raise RuntimeError(f"Port {self.port} is taken: another engine would be measured. Stop it, or choose one with --port.")
        began = time.perf_counter()
        self.log = open(self.home / "bench.log", "ab")
        self.proc = subprocess.Popen([sys.executable, "run.py"], cwd=BACKEND, env=self.env, stdout=self.log, stderr=self.log)
        self.ps = psutil.Process(self.proc.pid)
        atexit.register(self.proc.kill)
        while True:
            try:
                urllib.request.urlopen(self.base + "/health", timeout=2).read()
                break
            except OSError:
                if self.proc.poll() is not None:
                    raise RuntimeError((self.home / "bench.log").read_text()[-2000:])
                time.sleep(0.02)
        took = time.perf_counter() - began
        self._listening = threading.Event()
        threading.Thread(target=self._listen, daemon=True).start()
        self._listening.wait(10)
        return took

    def _listen(self) -> None:
        try:
            with connect(self.base.replace("http", "ws") + "/ws", origin="http://127.0.0.1:5273", max_size=None) as ws:
                self.ws = ws
                self._listening.set()
                ws.send(json.dumps({"type": "hello", "last_event_seen": 0, "conversations": []}))
                for raw in ws:
                    e = json.loads(raw)
                    with self._new:
                        self.events.append((time.time(), e))
                        self._new.notify_all()
        except Exception:                                      # noqa: BLE001 - the engine went away
            pass

    def call(self, method: str, path: str, body: dict | None = None) -> dict:
        req = urllib.request.Request(self.base + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read() or b"{}")

    def chat(self) -> str:
        cid = self.call("POST", "/conversations", {"title": "bench"})["id"]
        self.ws.send(json.dumps({"type": "hello", "last_event_seen": self.call("GET", f"/conversations/{cid}/history").get("head", 0),
                                 "conversations": [cid]}))
        return cid

    def send(self, cid: str, text: str) -> tuple[str, float]:
        at = time.time()
        return self.call("POST", f"/conversations/{cid}/turns", {"text": text})["turn_id"], at

    def cancel(self, tid: str) -> None:
        self.call("DELETE", f"/turns/{tid}")

    def wait(self, tid: str, kinds=FINAL, timeout: float = 60) -> tuple[float, dict]:
        end = time.time() + timeout
        seen = 0
        with self._new:
            while True:
                for at, e in self.events[seen:]:
                    if e.get("turn_id") == tid and e["kind"] in kinds:
                        return at, e
                seen = len(self.events)
                left = end - time.time()
                if left <= 0:
                    raise TimeoutError(f"{kinds} for {tid}")
                self._new.wait(left)

    def ask(self, cid: str, text: str, timeout: float = 60) -> dict:
        tid, at = self.send(cid, text)
        done, last = self.wait(tid, timeout=timeout)
        tokens = [t for t, e in self.events if e.get("turn_id") == tid and e["kind"] == "token"]
        return {"turn": tid, "sent": at, "first": tokens[0] if tokens else None, "done": done, "how": last["kind"], "events": len(tokens)}

    def sql(self, q: str, *a) -> list:
        c = sqlite3.connect(self.home / "primnox.db")
        try:
            return c.execute(q, a).fetchall()
        finally:
            c.close()

    def usage(self) -> dict:
        with self.ps.oneshot():
            m = self.ps.memory_info()
            return {"rss": m.rss / 1e6, "threads": self.ps.num_threads(), "fds": self.ps.num_fds() if hasattr(self.ps, "num_fds") else 0,
                    "cpu": sum(self.ps.cpu_times()[:2]), "wakeups": sum(self.ps.num_ctx_switches())}

    def stop(self) -> float:
        t = time.perf_counter()
        self.proc.terminate()
        self.proc.wait(30)
        return time.perf_counter() - t
