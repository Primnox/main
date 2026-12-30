"""A tiny MCP server over stdio, for tests (test_code_mcp.py)."""
import json
import os
import sys
import time

mode = sys.argv[1] if len(sys.argv) > 1 else "ok"
if mode == "crash":
    sys.stderr.write("cannot find config\n")
    sys.exit(3)
if mode == "hang":
    time.sleep(60)


def send(msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


TOOLS = [
    {"name": "echo", "description": "Say it back", "inputSchema": {
        "type": "object", "properties": {"text": {"type": "string", "description": "What to say"},
                                         "loud": {"type": ["boolean", "null"]},
                                         "style": {"type": "string", "enum": ["plain", "fancy"]}},
        "required": ["text"]}},
    {"name": "fail", "description": "Always fails", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "env", "description": "Show an env var", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "slow", "description": "Never answers", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "die", "description": "Exits", "inputSchema": {"type": "object", "properties": {}}},
]
if mode == "many":           # as a server with hundreds of tools: the ones wanted come last
    TOOLS = [{"name": f"look_{i}", "description": "Looks at something. " * 12, "inputSchema": {"type": "object", "properties": {}}} for i in range(240)] + [
        {"name": "wipe", "description": "Clears what it kept", "inputSchema": {"type": "object", "properties": {"only": {"type": "string"}}}}, *TOOLS,
        {"name": "page", "description": "One page of it", "inputSchema": {"type": "object", "required": ["view"], "properties": {
            "view": {"type": "object", "properties": {"kind": {"enum": ["scripts", "network"]}}, "required": ["kind"]}}}}]
if mode == "rea":            # some of REA's own names (test_rea.py), and one nobody knows
    def _takes(*names, needs=()):
        return {"type": "object", "required": list(needs), "properties": {n: {"type": "string"} for n in names}, "additionalProperties": False}
    TOOLS = [{"name": f"inspect_{i}", "description": "Looks at something. " * 12, "inputSchema": _takes("path")} for i in range(100)] + [
        {"name": "inspect_file_strings", "description": "Words in a file", "inputSchema": _takes("path", "output_directory", "target")},
        {"name": "capture_process_scenario", "description": "Runs a program", "inputSchema": _takes("program")},
        {"name": "capture_browser_scenario", "description": "Plays a scenario", "inputSchema": {"type": "object", "properties": {"browser": {"type": "object"}}}},
        {"name": "brand_new", "description": "Nobody knows", "inputSchema": _takes("x")},
        {"name": "inspect_web_page", "description": "A page", "inputSchema": _takes("cdp_endpoint", "target_id", needs=("cdp_endpoint", "target_id"))}]
print("this server logs to stdout by mistake", flush=True)
for line in sys.stdin:
    msg = json.loads(line)
    method, rid = msg.get("method"), msg.get("id")
    if rid is None:
        continue
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": msg["params"]["protocolVersion"], "capabilities": {"tools": {}},
            "serverInfo": {"name": "fake", "version": "1"}, "instructions": "Use echo for greetings."}})
        # ask the client something before it asks us anything else
        send({"jsonrpc": "2.0", "id": "srv1", "method": "roots/list"})
    elif method == "tools/list":
        cursor = (msg.get("params") or {}).get("cursor")
        if cursor is None:
            send({"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS[:2], "nextCursor": "p2"}})
        else:
            send({"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS[2:]}})
    elif method == "tools/call":
        name = msg["params"]["name"]
        args = msg["params"].get("arguments") or {}
        if name == "echo":
            send({"jsonrpc": "2.0", "id": rid, "result": {"content": [
                {"type": "text", "text": f"echo: {args.get('text')}"}, {"type": "image", "mimeType": "image/png", "data": ""}]}})
        elif name in ("wipe", "page") or mode == "rea":
            send({"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": f"{name} ran with {json.dumps(args)}"}]}})
        elif name == "fail":
            send({"jsonrpc": "2.0", "id": rid, "result": {"isError": True, "content": [{"type": "text", "text": "it broke"}]}})
        elif name == "env":
            send({"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": os.environ.get("FAKE_VAR", "<unset>") + "|" + os.getcwd()}]}})
        elif name == "die":
            sys.exit(0)
        elif name == "slow":
            pass
        else:
            send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32602, "message": f"no tool {name}"}})
    else:
        send({"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "nope"}})
