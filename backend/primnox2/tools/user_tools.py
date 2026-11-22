"""Tools Primnox writes for itself.

A script that worked once is usually wanted again: "count words on a page",
"convert this CSV to a table", "sum a column". Today the model rewrites it every
time and sometimes rewrites it wrong. `save_tool` keeps a working script as a
named tool the model can call by name from then on.

Trust rules, because a tool the model wrote is code nobody reviewed:
  * Saving is gated like any code run: the user approves it (MEDIUM danger,
    the prompt shows the code).
  * The script must pass a test run in the sandbox with the example arguments
    before it is kept. A tool that never ran is not saved.
  * Every call runs in the same isolated sandbox as run_python (SAFE tier:
    no network, workspace-only files). A saved tool gains no access the
    model did not already have.
  * Saved tools live as plain JSON under <data root>/user_tools, one file per
    tool, so the user can read or delete them by hand.

A tool's code defines `run(**kwargs)` and returns a value; the wrapper prints
it, so the "printed nothing" trap of run_python cannot happen here.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .. import paths
from ..sandbox import permissions as sandbox_permissions
from .registry import LOW, MEDIUM, ToolContext, ToolSpec, register, _REGISTRY

PREFIX = "my_"
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,40}$")
TYPES = {"string", "number", "integer", "boolean", "array", "object"}
MAX_CODE_CHARS = 20_000
MAX_TOOLS = 100


def _dir() -> Path:
    d = paths.root() / "user_tools"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _wrapped(code: str, args: dict) -> str:
    # Arguments travel as a JSON literal, never by string formatting into the
    # code, so a value cannot break out into Python.
    return (code.rstrip() + "\n\n"
            "import json as _json\n"
            f"_args = _json.loads({json.dumps(json.dumps(args))})\n"
            "_out = run(**_args)\n"
            "print(_out if isinstance(_out, str) else _json.dumps(_out, ensure_ascii=False, default=str))\n")


def _execute(code: str, args: dict, ctx: ToolContext) -> dict:
    from .builtins import _execute_code
    return _execute_code("python", _wrapped(code, args), ctx, sandbox_permissions.SAFE)


def _spec_for(saved: dict) -> ToolSpec:
    code = saved["code"]

    def handler(args: dict, ctx: ToolContext) -> dict:
        return _execute(code, {k: v for k, v in args.items() if k in saved["parameters"]}, ctx)

    return ToolSpec(
        name=PREFIX + saved["name"],
        description=f"(your saved tool) {saved['description']}",
        parameters=saved["parameters"],
        danger=MEDIUM,
        manifest=sandbox_permissions.manifest_for("python", sandbox_permissions.SAFE),
        persistent=True,
        handler=handler,
    )


def _validate(args: dict) -> "tuple[dict | None, str | None]":
    name = (args.get("name") or "").strip().lower()
    if not NAME_RE.match(name):
        return None, "name must be 3-41 characters of a-z, 0-9 and _, starting with a letter."
    description = (args.get("description") or "").strip()
    if len(description) < 10:
        return None, "description must say what the tool does and when to use it (10+ characters)."
    code = args.get("code") or ""
    if "def run(" not in code:
        return None, "code must define run(**kwargs) and return the result."
    if len(code) > MAX_CODE_CHARS:
        return None, f"code is over {MAX_CODE_CHARS} characters."
    params = args.get("parameters") or {}
    if isinstance(params, str):
        try:
            params = json.loads(params)
        except json.JSONDecodeError:
            return None, "parameters must be a JSON object."
    if not isinstance(params, dict):
        return None, "parameters must be an object of name -> {type, description, required}."
    clean = {}
    for pname, p in params.items():
        if not isinstance(p, dict) or p.get("type") not in TYPES:
            return None, f"parameter {pname!r} needs a type, one of {sorted(TYPES)}."
        clean[pname] = {"type": p["type"], "required": bool(p.get("required", True)),
                        "description": str(p.get("description", ""))[:300]}
    test_args = args.get("test_args") or {}
    if isinstance(test_args, str):
        try:
            test_args = json.loads(test_args)
        except json.JSONDecodeError:
            return None, "test_args must be a JSON object."
    missing = [k for k, p in clean.items() if p["required"] and k not in test_args]
    if missing:
        return None, f"test_args is missing required parameters: {', '.join(missing)}."
    return {"name": name, "description": description, "code": code,
            "parameters": clean, "test_args": test_args}, None


def _save_tool(args: dict, ctx: ToolContext) -> dict:
    saved, error = _validate(args)
    if error:
        return {"status": "error", "summary": error, "output": error}
    if len(list(_dir().glob("*.json"))) >= MAX_TOOLS and not (_dir() / f"{saved['name']}.json").exists():
        msg = f"there are already {MAX_TOOLS} saved tools; delete one first."
        return {"status": "error", "summary": msg, "output": msg}

    test = _execute(saved["code"], saved["test_args"], ctx)
    if test.get("status") != "success" or "printed nothing" in (test.get("summary") or ""):
        msg = ("not saved: the test run failed, so this tool does not work yet. "
               f"Test result: {test.get('summary')}\n{test.get('output', '')}")
        return {"status": "error", "summary": "not saved: the test run failed", "output": msg}

    (_dir() / f"{saved['name']}.json").write_text(json.dumps(saved, indent=1), encoding="utf-8")
    register(_spec_for(saved))
    out = (f"Saved as {PREFIX}{saved['name']}. Test run with {json.dumps(saved['test_args'])} "
           f"returned:\n{test.get('output', '')}\n\nCall {PREFIX}{saved['name']} directly next time.")
    return {"status": "success", "summary": f"saved tool {PREFIX}{saved['name']} (test passed)",
            "output": out}


def _list_tools(args: dict, ctx: ToolContext) -> dict:
    tools = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(_dir().glob("*.json"))]
    if not tools:
        return {"status": "success", "summary": "no saved tools yet", "output": "No saved tools yet."}
    lines = [f"{PREFIX}{t['name']}({', '.join(t['parameters'])}): {t['description']}" for t in tools]
    return {"status": "success", "summary": f"{len(tools)} saved tool(s)", "output": "\n".join(lines)}


def _delete_tool(args: dict, ctx: ToolContext) -> dict:
    name = (args.get("name") or "").strip().lower().removeprefix(PREFIX)
    path = _dir() / f"{name}.json"
    if not NAME_RE.match(name) or not path.exists():
        msg = f"there is no saved tool called {PREFIX}{name}."
        return {"status": "error", "summary": msg, "output": msg}
    path.unlink()
    _REGISTRY.pop(PREFIX + name, None)
    return {"status": "success", "summary": f"deleted {PREFIX}{name}", "output": f"Deleted {PREFIX}{name}."}


def load_saved() -> int:
    """Register every saved tool. Called at import, so they exist from boot."""
    count = 0
    try:
        folder = _dir()
    except RuntimeError:
        return 0  # data root not configured yet; app startup calls this again
    for path in sorted(folder.glob("*.json")):
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
            if NAME_RE.match(saved.get("name", "")) and "def run(" in saved.get("code", ""):
                register(_spec_for(saved))
                count += 1
        except (OSError, json.JSONDecodeError, KeyError):
            continue
    return count


register(ToolSpec(
    name="save_tool",
    description=("Keep a working Python script as a reusable tool you can call by "
                 "name in later chats. Use it after run_python solved something the "
                 "user is likely to ask for again. code must define run(**kwargs) "
                 "and return the result. It is test-run in the sandbox with "
                 "test_args and only saved if that run works. The user approves it."),
    parameters={
        "name": {"type": "string", "required": True,
                 "description": "snake_case, e.g. word_count. Called as my_<name>."},
        "description": {"type": "string", "required": True,
                        "description": "What it does and when to use it."},
        "code": {"type": "string", "required": True,
                 "description": "Python defining run(**kwargs) that returns the result."},
        "parameters": {"type": "object", "required": True,
                       "description": "name -> {type, description, required} for each argument run() takes."},
        "test_args": {"type": "object", "required": True,
                      "description": "Example arguments for the test run."},
    },
    danger=MEDIUM,
    manifest=sandbox_permissions.manifest_for("python", sandbox_permissions.SAFE),
    persistent=True,
    handler=_save_tool,
))

register(ToolSpec(
    name="list_my_tools",
    description="List the tools you have saved with save_tool.",
    parameters={},
    danger=LOW,
    handler=_list_tools,
))

register(ToolSpec(
    name="delete_my_tool",
    description="Delete a tool saved with save_tool.",
    parameters={"name": {"type": "string", "required": True,
                         "description": "The tool's name, with or without my_."}},
    danger=MEDIUM,
    handler=_delete_tool,
))

load_saved()
