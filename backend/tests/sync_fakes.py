"""The web's server and a browser, as far as syncing goes (tests/test_sync.py): the rules of web/server/src/records.ts, and the
shapes that frontend/src/web/store.ts writes."""
from __future__ import annotations

import json
import re
import time

import httpx

from primnox2.sync import seal, server

_ID = re.compile(r"^(conv|turn|set)_[A-Za-z0-9_-]{3,100}$")
_SEALED = re.compile(r"^[12]\.[A-Za-z0-9+/=]{16}\.[A-Za-z0-9+/=]+$")


class Account:
    """One account on the server: its vault and its records."""

    def __init__(self):
        self.vault, self.records, self.head = None, {}, 0
        self.room = None                    # bytes, as web/server/src/room.ts
        self.offline = self.unauthorised = False
        self.poison: "set[str]" = set()     # ids it won't take
        self.puts: "list[list[dict]]" = []
        self.asked = 0
        self.page = 500

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.asked += 1
        if self.offline:
            raise httpx.ConnectError("no network")
        if self.unauthorised or request.headers.get("authorization") != "Bearer good":
            return httpx.Response(401, json={"error": "unauthorised"})
        path, body = request.url.path, json.loads(request.content) if request.content else None
        if path == "/vault" and request.method == "GET":
            return httpx.Response(200, json=self.vault)
        if path == "/vault":
            if body.pop("create", False) and self.vault:         # the account's first is never written over (web/server/src/routes.ts)
                return httpx.Response(409, json={"error": "This account is set up already. Reload the page to open it."})
            self.vault = {**body, "keys_ct": body.get("keys_ct") or (self.vault or {}).get("keys_ct")}
            return httpx.Response(200, json={"ok": True})
        if path == "/records":
            return self.put(body["records"])
        after = int(request.url.params["after"])
        rows = sorted((r for r in self.records.values() if r["seq"] > after), key=lambda r: r["seq"])
        return httpx.Response(200, json={"records": rows[:self.page], "head": self.head, "more": len(rows) > self.page})

    def put(self, batch: "list[dict]") -> httpx.Response:
        self.puts.append(batch)
        if not 0 < len(batch) <= 200:
            return httpx.Response(400, json={"error": "Send at most 200 records at a time."})
        for r in batch:
            kind = r["id"].split("_")[0]
            ok = (_ID.match(r["id"]) and r["kind"] == kind and isinstance(r["ts"], int) and 0 < r["ts"] < 2**53 and r["id"] not in self.poison
                  and (kind != "turn" or re.match(r"^conv_[A-Za-z0-9_-]{3,100}$", str(r["conversation_id"])))
                  and (kind != "conv" or r["conversation_id"] in (None, r["id"]))
                  and (r["body"] is None if r["deleted"] else bool(_SEALED.match(r["body"] or "")) and len(r["body"]) <= 512 * 1024))
            if not ok:
                return httpx.Response(400, json={"error": f"A record is malformed: {r['id']}"})
        if self.room is not None and any(not r["deleted"] for r in batch) and self.used() + sum(len(r["body"] or "") for r in batch) > self.room:
            return httpx.Response(507, json={"error": "account_full"})
        for r in batch:
            self.head += 1
            self.records[r["id"]] = {**r, "seq": self.head, "conversation_id": r["id"] if r["kind"] == "conv" else r["conversation_id"]}
            if r["kind"] == "conv" and r["deleted"]:
                self.records = {k: v for k, v in self.records.items() if not (v["kind"] == "turn" and v["conversation_id"] == r["id"])}
        return httpx.Response(200, json={"head": self.head})

    def used(self) -> int:
        return sum(len(r["body"] or "") for r in self.records.values())

    def api(self) -> server.Server:
        return server.Server("https://web.invalid", lambda: "good", lambda _refused: "", transport=httpx.MockTransport(self.answer))


class Browser:
    """Primnox Web, signed in to that account."""

    def __init__(self, account: Account, passphrase: str = seal.STANDARD_PASSPHRASE):
        self.account = account
        if account.vault is None:
            _, account.vault = seal.new_vault()
        self.key = seal.open_vault(account.vault, passphrase)

    # what it sees
    def read(self, record_id: str):
        r = self.account.records.get(record_id)
        return None if r is None or r["deleted"] else seal.open_record(self.key, r["kind"], record_id, r["body"])

    def all(self, start: str) -> dict:
        return {i: self.read(i) for i, r in self.account.records.items() if i.startswith(start) and not r["deleted"]}

    def titles(self) -> "list[str]":
        return sorted(c["title"] for c in self.all("conv_").values())

    def facts(self) -> "list[str]":
        return sorted(f["text"] for f in self.all("set_mem_").values() if not f["deleted_at"] and not f["superseded_by"])

    def words(self) -> str:
        return json.dumps(self.all(""), ensure_ascii=False)

    # what it writes
    def write(self, record_id: str, said, cid: "str | None" = None, ts: "int | None" = None) -> None:
        kind = record_id.split("_")[0]
        row = {"id": record_id, "kind": kind, "conversation_id": cid, "ts": ts or int(time.time() * 1000), "deleted": said is None,
               "body": None if said is None else seal.seal_record(self.key, kind, record_id, said)}
        assert self.account.put([row]).status_code == 200

    def chat(self, cid: str, title: str = "From the web", ts: "int | None" = None, **more) -> str:
        at = ts or int(time.time() * 1000)
        self.write(cid, {"title": title, "created_at": at, "pinned_at": None, "archived_at": None, "folder_id": None, "memory_off": False, **more}, cid, at)
        return cid

    def turn(self, cid: str, seq: int, asked: str, reply: "str | None" = "Yes.", tid: "str | None" = None, ts: "int | None" = None, **more) -> str:
        tid, at = tid or f"turn_{cid[5:]}-{seq}", ts or int(time.time() * 1000)
        self.write(tid, {"turn_id": tid, "conversation_id": cid, "seq": seq, "status": "completed", "retry_of": None,
                         "user_message": {"text": asked, "partial": False, "blocks": [], "created_at": at},
                         "assistant_message": reply and {"text": reply, "partial": False, "blocks": [], "created_at": at + 1},
                         "error": None, "model": "openrouter/auto", "origin": "a-tab", **more}, cid, at + 1)
        return tid

    def fact(self, mid: str, text: str, ts: "int | None" = None, **more) -> str:
        at = ts or int(time.time() * 1000)
        self.write(f"set_{mid}", {"id": mid, "text": text, "provenance": "explicit", "conversation_id": None, "turn_id": None, "created_at": at,
                                  "updated_at": at, "deleted_at": None, "superseded_by": None, **more}, None, at)
        return mid
