"""Primnox with real models, on what people do most: run it before a release.

    OPENROUTER_API_KEY=… python -m scripts.real_models --yes                        # with the model behind Primnox's AI credits
    OPENROUTER_API_KEY=… python -m scripts.real_models --yes --only deck,pdf
    OPENROUTER_API_KEY=… python -m scripts.real_models --yes --all                  # and Claude, GPT and Gemini: some 15 times the price

A real engine in a data folder of its own for each model, asked what a person would ask. What counts is what is there at the end: the file
opened and looked into, the number that is in the answer, never how the model went about it. Costs money (what it came to is the last line), so it
wants --yes, and starts nothing more once --most dollars are spent. Ends with 1 when something failed."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from ..agent_bench.__main__ import KEY
from ..engine_bench.engine import Engine
from .checks import CHECKS, Failed, Skipped

OURS = "deepseek/deepseek-v4.1-flash-1214"         # what people with AI credits get (backend/primnox2/account/admin_proxy.py)
OTHERS = ("anthropic/claude-haiku-5.5", "openai/gpt-5.4-mini", "google/gemini-3.5-flash-lite")
LONGEST_S = 420
AT_ONCE = 4


class App:
    """Primnox as the window sees it, with one model."""

    def __init__(self, model: str, port: int) -> None:
        self.model, self.spent, self._conversations, self._lock = model, 0.0, [], threading.Lock()
        about = next((m for m in httpx.get("https://openrouter.ai/api/v1/models", timeout=60).json()["data"] if m["id"] == model), None)
        if about is None:
            raise ValueError(f"OpenRouter has no model called {model}")
        cost = about["pricing"]
        self.price = {"input": float(cost["prompt"]), "cached": float(cost.get("input_cache_read") or cost["prompt"]), "output": float(cost["completion"])}
        self.sees = "image" in about["architecture"]["input_modalities"]
        self.e = Engine("https://openrouter.ai/api/v1", port=port, PRIMNOX_MODEL=model, PRIMNOX_API_KEY=KEY, PRIMNOX_PROVIDER_KIND="gateway",
                        **{k: v for k, v in os.environ.items() if k.startswith("PRIMNOX2_")})
        self.e.start()
        self.http = httpx.Client(base_url=self.e.base, timeout=90, trust_env=False)
        self._over = threading.Event()
        threading.Thread(target=self._allow, daemon=True).start()

    def _allow(self) -> None:
        """The person, who says yes to everything that is asked."""
        seen = 0
        while not self._over.is_set():
            events = self.e.events[seen:]
            seen += len(events)
            for _, ev in events:
                if ev["kind"] in ("permission.request", "question.asked"):
                    answer = {"choice": "allow_once"} if ev["kind"] == "permission.request" else {"choice": "__text__", "text": "Use your own judgement and go on."}
                    self.http.post(f"/permissions/{ev['payload']['job_id']}", json=answer)
            time.sleep(0.1)

    def _listen_to(self, cid: str) -> str:
        with self._lock:
            self._conversations.append(cid)
            self.e.ws.send(json.dumps({"type": "hello", "last_event_seen": 0, "conversations": self._conversations}))
        return cid

    def chat(self) -> str:
        return self._listen_to(self.http.post("/conversations", json={"title": "check"}).raise_for_status().json()["id"])

    def code(self, folder: Path) -> str:
        return self._listen_to(self.http.post("/code/sessions", json={"folder": str(folder), "mode": "auto"}).raise_for_status().json()["id"])

    def attach(self, cid: str, path: Path) -> str:
        return self.http.post("/assets", files={"file": (path.name, path.read_bytes())}, data={"conversation_id": cid}).raise_for_status().json()["id"]

    def ask(self, cid: str, text: str, files: "tuple[Path, ...]" = ()) -> "Reply":
        ids = [self.attach(cid, f) for f in files]
        tid = self.http.post(f"/conversations/{cid}/turns", json={"text": text, "asset_ids": ids, "client_message_id": uuid.uuid4().hex}).raise_for_status().json()["turn_id"]
        ends = time.time() + LONGEST_S
        while time.time() < ends:
            turn = next((t for t in self.http.get(f"/conversations/{cid}/history").json()["turns"] if t["turn_id"] == tid), None)
            if turn and turn["status"] in ("completed", "failed", "cancelled"):
                return Reply(self, cid, tid, turn)
            time.sleep(0.5)
        raise Failed(f"no end to the reply within {LONGEST_S} s")

    def close(self) -> None:
        self._over.set()
        self.e.stop()


class Reply:
    def __init__(self, app: App, cid: str, tid: str, turn: dict) -> None:
        self.app, self.cid, self.turn_id, self.turn = app, cid, tid, turn
        self.words = (turn.get("assistant_message") or {}).get("text") or ""
        row = app.e.sql("SELECT usage FROM messages WHERE turn_id = ? AND role = 'assistant'", tid)
        used = json.loads(row[0][0] or "{}") if row else {}
        sent, cached = used.get("prompt_tokens_total") or used.get("input_tokens") or 0, used.get("cache_read_input_tokens") or 0
        with app._lock:
            app.spent += (sent - cached) * app.price["input"] + cached * app.price["cached"] + (used.get("output_tokens") or 0) * app.price["output"]
        self.tools = [ev["payload"].get("name") for _, ev in list(app.e.events) if ev.get("turn_id") == tid and ev["kind"] == "tool.call"]
        if turn["status"] != "completed":
            raise Failed(f"the reply ended as {turn['status']}: {json.dumps(turn.get('error') or self.words)[:200]}")

    def made(self, *endings: str) -> Path:
        """The newest file of this kind from the reply, saved where it can be opened."""
        files = [(a["id"], a["name"]) for a in self.turn.get("assets") or [] if not a.get("sent")]
        found = next(((a, n) for a, n in reversed(files) if n.lower().endswith(endings)), None)
        if not found:
            raise Failed(f"no {' or '.join(endings)} file was made (made: {[n for _, n in files]}; said: {self.words[:160]!r})")
        out = Path(tempfile.mkdtemp(prefix="real-models-")) / Path(found[1]).name
        out.write_bytes(self.app.http.get(f"/assets/{found[0]}/download").raise_for_status().content)
        return out


def run(model: str, port: int, only: "set[str]", most: float) -> list[dict]:
    short = model.split("/")[-1]
    rows: list[dict] = []
    try:
        app = App(model, port)
    except Exception as exc:                                    # noqa: BLE001 — the others go on
        return [{"model": short, "check": "start", "how": "FAILED", "why": str(exc)[-300:], "seconds": 0.0}]

    def one(name: str) -> dict:
        began = time.time()
        row = {"model": short, "check": name, "how": "ok", "why": ""}
        try:
            if app.spent >= most:
                raise Skipped(f"${most} are spent")
            row["why"] = CHECKS[name](app) or ""
        except Skipped as exc:
            row.update(how="skipped", why=str(exc))
        except (Failed, AssertionError) as exc:
            row.update(how="FAILED", why=str(exc) or traceback.format_exc()[-300:])
        except Exception as exc:                                # noqa: BLE001 — one broken check isn't the end of the run
            row.update(how="FAILED", why=f"{type(exc).__name__}: {exc}")
        row["seconds"] = round(time.time() - began, 1)
        print(f"{short:28} {name:11} {row['how']:8} {row['seconds']:6.1f} s  {row['why'][:220]}", flush=True)
        return row
    try:
        with ThreadPoolExecutor(AT_ONCE) as pool:
            rows = list(pool.map(one, [n for n in CHECKS if not only or n in only]))
    finally:
        rows.append({"model": short, "check": "cost", "how": "ok", "why": f"${app.spent:.3f}", "seconds": 0.0})
        app.close()
    return rows


def main() -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.real_models", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--yes", action="store_true", help="really run: it costs money")
    p.add_argument("--models", default=OURS)
    p.add_argument("--all", action="store_true", help="with " + ", ".join(OTHERS) + " as well")
    p.add_argument("--only", default="", help="of " + ", ".join(CHECKS))
    p.add_argument("--most", type=float, default=0.5, help="dollars a model may cost")
    p.add_argument("--port", type=int, default=4190)
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    only = {x for x in a.only.split(",") if x}
    if only - set(CHECKS):
        p.error(f"there is no check called {', '.join(sorted(only - set(CHECKS)))}")
    if not a.yes:
        p.error("this asks real models and costs money: add --yes")
    models = list(dict.fromkeys([m for m in a.models.split(",") if m] + (list(OTHERS) if a.all else [])))
    with ThreadPoolExecutor(len(models)) as pool:
        rows = [r for got in pool.map(lambda x: run(x[1], a.port + x[0], only, a.most), enumerate(models)) for r in got]
    print()
    names = [n for n in CHECKS if not only or n in only]
    for m in dict.fromkeys(r["model"] for r in rows):
        mine = {r["check"]: r for r in rows if r["model"] == m}
        print(f"{m:28} {sum(mine[n]['how'] == 'ok' for n in names if n in mine)} of {len(names)}  {mine.get('cost', {}).get('why', '')}"
              + "".join(f"  {n}: {mine[n]['how'].lower()}" for n in names if n in mine and mine[n]["how"] != "ok"))
    if a.out:
        a.out.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return int(any(r["how"] == "FAILED" for r in rows))


if __name__ == "__main__":
    sys.exit(main())
