"""An agent program that Primnox puts its own window round, over the Agent Client Protocol: JSON-RPC, one message a
line, on the program's stdin and stdout (agentclientprotocol.com). It is the same framing as an MCP server's, so the
process and the pipes are mcp/client.py's; what differs is that the program talks first, and asks.

What it says and asks is put in `inbox`, in the order it came, for the one thread that runs the turn. Nothing is
answered on the reading thread: a permission question waits for a person.
"""
from __future__ import annotations

import queue
import threading

from ..mcp.client import McpError, StdioClient

PROTOCOL_VERSION = 1
AUTH_REQUIRED = -32000
# A turn takes as long as it takes. The person stops it, or the program's end does.
TURN_TIMEOUT_S = 24 * 3600


class AcpClient(StdioClient):
    def __init__(self, name: str, command: str, args: list[str], *, cwd: str) -> None:
        self.inbox: "queue.Queue[tuple[str, object]]" = queue.Queue()
        self.agent: dict = {}
        super().__init__(name, command, args, cwd=cwd)

    def _asked(self, msg: dict) -> None:
        self.inbox.put(("asked", msg))

    def _told(self, msg: dict) -> None:
        if msg.get("method") == "session/update" and isinstance((msg.get("params") or {}).get("update"), dict):
            self.inbox.put(("update", msg["params"]["update"]))

    def _cancel(self, rid: int) -> None:
        """MCP's way of taking a request back. Here a turn is cancelled by name (`cancel`)."""

    def hello(self, timeout: float) -> dict:
        # `elicitation`: a question comes as a form with its options, not as text that somebody would have to answer
        # by number. No `fs` and no `terminal`: it reads, writes and runs with its own tools.
        self.agent = self.request("initialize", {
            "protocolVersion": PROTOCOL_VERSION,
            "clientCapabilities": {"fs": {"readTextFile": False, "writeTextFile": False}, "terminal": False,
                                   "elicitation": {"form": {}}},
            "clientInfo": {"name": "primnox", "title": "Primnox", "version": "2"}}, timeout=timeout)
        return self.agent

    def prompt(self, session: str, blocks: list[dict]) -> None:
        """Send a message. Its end comes to `inbox` as ("done", result) or ("done", the error)."""
        def wait() -> None:
            try:
                said: object = self.request("session/prompt", {"sessionId": session, "prompt": blocks}, timeout=TURN_TIMEOUT_S)
            except McpError as exc:
                said = exc
            self.inbox.put(("done", said))
        threading.Thread(target=wait, name=f"acp-{self.name}-turn", daemon=True).start()

    def cancel(self, session: str) -> None:
        self.notify("session/cancel", {"sessionId": session})

    def answer(self, msg: dict, result: dict) -> None:
        self._send({"jsonrpc": "2.0", "id": msg["id"], "result": result})

    def refuse(self, msg: dict) -> None:
        self._send({"jsonrpc": "2.0", "id": msg["id"],
                    "error": {"code": -32601, "message": f"Primnox does not support {msg.get('method')}"}})
