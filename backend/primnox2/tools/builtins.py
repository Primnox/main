"""The builtin tool set.

None of these execute anything themselves. Code-running tools hand a manifest
to the Sandbox Manager and receive a result — that separation is why the
sandbox is a kernel service rather than a helper living in here.

Permission is NOT requested in this module. `runtime.execute` gates every call
before a handler runs, so a tool cannot forget to ask.
"""
from __future__ import annotations

import html
import json
import re
import time

from ..artifacts import review, service as artifacts
from ..assets import service as assets
from ..assets import versions as asset_versions
from ..knowledge import graph as knowledge, live as live_graph
from ..sandbox import manager, permissions as sandbox_permissions
from ..storage import db
from ..workspaces import service as workspaces
from . import results
from .registry import HIGH, LOW, MEDIUM, ToolContext, ToolSpec, register

# What the model is shown inline. The full output is stored as an asset and
# referenced (CRS §6.2.4) — a 200k-line log must not enter the context window.
def _inline_chars() -> int:
    from ..settings import tunables
    return tunables.get("tools.inline_output_chars")


INLINE_OUTPUT_CHARS = 2000   # default; the live value comes from _inline_chars()


def _store_output(text: str, name: str, ctx: ToolContext) -> str | None:
    """Promote large output to an asset and return its id."""
    if len(text) <= _inline_chars():
        return None
    try:
        asset = assets.ingest_bytes(
            text.encode("utf-8", "replace"), name,
            source="tool_output", conversation_id=ctx.conversation_id,
            turn_id=ctx.turn_id,
        )
        return asset["id"]
    except Exception:
        # Losing the archive copy must not fail a tool that already ran.
        return None


def _clip(text: str) -> str:
    cap = _inline_chars()
    if len(text) <= cap:
        return text
    return text[:cap] + f"\n… {len(text) - cap} more characters, stored as an asset …"


_NO_NETWORK_RE = re.compile(
    r"getaddrinfo failed|Name or service not known|Temporary failure in name resolution|ENOTFOUND|EAI_AGAIN"
    r"|fetch failed|urlopen error|ConnectionRefusedError|Failed to establish a new connection"
    r"|NewConnectionError|socket\.gaierror|WinError 10013|WinError 10051")


def _execute_code(runtime: str, code: str, ctx: ToolContext, tier: str,
                  siblings: "dict[str, str] | None" = None) -> dict:
    manifest = sandbox_permissions.manifest_for(runtime, tier)
    result = manager.execute(
        code=code, runtime=runtime, manifest=manifest,
        job_id=ctx.job_id, turn_id=ctx.turn_id, conversation_id=ctx.conversation_id,
        should_cancel=ctx.should_cancel, siblings=siblings,
    )

    stdout = result.get("stdout") or ""
    stderr = result.get("stderr") or ""
    combined = (stdout + ("\n" + stderr if stderr else "")).strip()
    ref = _store_output(combined, f"{runtime}-output.txt", ctx)
    changes = result.get("changes") or {}
    created = changes.get("created") or []

    if result["ok"]:
        summary = "ran successfully"
        changed = [n for n in changes.get("modified") or [] if n in (result.get("brought") or {})]
        if changed:
            summary += (f", and {', '.join(changed[:5])} is changed. The user opens the new version by clicking its name on "
                        "this run's card in the chat; say so. Their earlier one is kept")
        if created:
            # Said where, because the paths alone mislead: `~` does not expand
            # in the sandbox, so "~/Desktop/PrimnoxTest/alpha.txt" is a folder
            # named `~` in the sandbox's own directory. Measured through the
            # app: the reply told the user the folder was on their Desktop.
            # And where the user DOES find it: sandbox files are registered as
            # assets and shown as links on this run's card (manager.
            # _register_artifacts). Measured 2026-11-22: a chart and a deck were
            # reported by bare filename, which the user cannot locate.
            summary += (", created in the sandbox's own folder, not on the user's "
                        f"computer: {', '.join(created[:5])}. The user opens it by clicking its "
                        "name on this run's card in the chat; say so")
    else:
        code = result.get("exit_code")
        # Windows reports exit codes as unsigned DWORDs: -1 arrives as
        # 4294967295, which reads as a meaningful number rather than "failed".
        if isinstance(code, int) and code > 0x7FFFFFFF:
            code -= 1 << 32
        summary = result.get("error") or f"exited with code {code}"

    # A clean exit with nothing on stdout is the most dangerous result this
    # tool can return: it reads as success, so a model fills the silence with a
    # number it made up. Measured on qwen2.5:7b — code written REPL-style
    # (`result = 137 * 449; result`) printed nothing, and the reply confidently
    # reported 61,013 for a value that is 61,513. Saying `(no output)` was not
    # enough; it has to say why, and what to do instead.
    output = _clip(combined) or "(no output)"
    if not result["ok"] and _NO_NETWORK_RE.search(combined):
        # The sandbox has no internet by design. Measured 2026-11-24 (RV-003):
        # a weather lookup written with urllib died on getaddrinfo, and with
        # nothing saying why the model gave up on the request entirely.
        output += ("\n\nThis sandbox has no internet access, on purpose. Fetch the page or API with "
                   "fetch_url instead (it returns the response text), then compute with run_python "
                   "on that text if needed.")
    if result["ok"] and not combined:
        summary = "ran, but printed nothing"
        show = ("echo" if runtime == "shell"
                else "console.log()" if runtime == "node" else "print()")
        output = (
            "The code ran and exited cleanly, but produced no output.\n"
            f"This is a script, not a REPL: only what you pass to {show} is "
            "captured, and a bare expression on the last line shows nothing.\n"
            f"Run it again with {show} around the value you want. Do not state "
            "a result you have not seen."
        )

    if result.get("left_behind"):
        output += ("\n\nToo big to bring into this run from your earlier ones: " + ", ".join(result["left_behind"][:10])
                   + ". Make them smaller, or do that part in the run that makes them.")

    if result["ok"]:
        # A deck, sheet or document is looked over before the model says it is done.
        output += review.of_files(result.get("workspace"), created + (changes.get("modified") or []),
                                  result.get("brought"), ctx.turn_id, ctx.conversation_id)

    return {
        "status": "success" if result["ok"] else "error",
        "summary": summary,
        "output": output,
        "result_ref": ref,
        "execution_id": result.get("execution_id"),
        "changes": changes,
        "exit_code": result.get("exit_code"),
    }


# ── Code execution ───────────────────────────────────────────────────────────
register(ToolSpec(
    name="run_python",
    description="Execute Python code in an isolated sandbox and return its output. "
                "Files your earlier runs in this answer made are in the working folder.",
    parameters={"code": {"type": "string", "required": True,
                         "description": "The Python source to run."}},
    danger=MEDIUM,
    manifest=sandbox_permissions.manifest_for("python", sandbox_permissions.SAFE),
    persistent=True,
    handler=lambda args, ctx: _execute_code("python", args["code"], ctx, sandbox_permissions.SAFE),
))

def _script_workspace(args: dict, ctx: ToolContext) -> "tuple[str, str]":
    """(workspace id, problem) for a run: the id given, or the one that can only be meant.

    Left out, it is the chat's one workspace with a script in it, or the one this very turn wrote
    last. Measured 2026-12-22 (DeepSeek Flash): `{}` twice in a row for a deck written a moment
    before, and the turn ended with no deck, in a chat that had a single workspace."""
    given = str(args.get("workspace_id") or "").strip()
    if given and workspaces.get(given) is not None:
        return given, ""
    here = [w for w in (workspaces.in_chat(ctx.conversation_id) if ctx.conversation_id else [])
            if any(p.endswith((".py", ".js")) for p in w["paths"])]
    if not given:
        if len(here) == 1:
            return here[0]["id"], ""
        # Listed last changed first.
        if here and ctx.turn_id and here[0]["turn_id"] == ctx.turn_id:
            return here[0]["id"], ""
    if not here:
        return "", "There is no workspace with a script in this chat yet. Make one with create_workspace first."
    # Never a guess when an id was given: running another script than the one named is worse than asking.
    return "", ((f"There is no workspace {given}. " if given else "Say which workspace with workspace_id. ")
                + "This chat has: " + "; ".join(f'{w["id"]} "{w["title"]}" ({", ".join(w["paths"])})' for w in here[:6]) + ".")


def _run_workspace_script(args: dict, ctx: ToolContext) -> dict:
    """Run a Python or Node file kept in a workspace. A deck or chart script
    lives in a workspace so it can be edited and run again, instead of rebuilt
    from memory (measured 2026-11-22: a "change slide 3" turn rewrote two other
    slides). Node because the pptx skill builds decks with pptxgenjs."""
    wid, problem = _script_workspace(args, ctx)
    if problem:
        return {"status": "error", "summary": "which workspace?", "output": problem}
    ws = workspaces.get(wid)
    files = ws.get("files") or {}
    scripts = [p for p in files if p.endswith((".py", ".js"))]
    path = args.get("file") or (scripts[0] if len(scripts) == 1 else "")
    if path not in files:
        msg = (f"Say which file to run with file; this workspace has {', '.join(files) or 'no files'}."
               if not path else f"There is no {path!r} in this workspace; it has {', '.join(files)}.")
        return {"status": "error", "summary": "which file?", "output": msg}
    runtime = "node" if path.endswith(".js") else "python"
    # The whole workspace goes along, so one file can require or import another.
    result = _execute_code(runtime, files[path], ctx, sandbox_permissions.SAFE, siblings=files)
    result["summary"] = f"{path} (v{ws['version']}): {result['summary']}"
    return result


register(ToolSpec(
    name="run_workspace_script",
    description=("Run a Python (.py) or Node (.js) script you stored in a workspace, in the same sandbox as run_python. "
                 "Use it for a deck or chart you may change later: keep the script in a workspace, "
                 "run it with this, and after update_workspace edits run it again."),
    parameters={
        "workspace_id": {"type": "string", "required": False,
                         "description": "The workspace holding the script; can be left out when the chat has only one."},
        "file": {"type": "string", "required": False,
                 "description": "Which .py or .js file; can be left out when there is only one."},
    },
    danger=MEDIUM,
    manifest=sandbox_permissions.manifest_for("python", sandbox_permissions.SAFE),
    persistent=True,
    # Before the person is asked to allow a run: there must be something to run.
    precheck=lambda args, ctx: _script_workspace(args, ctx)[1] or None,
    handler=_run_workspace_script,
))

register(ToolSpec(
    name="run_node",
    description="Execute JavaScript with Node in an isolated sandbox.",
    parameters={"code": {"type": "string", "required": True,
                         "description": "The JavaScript source to run."}},
    danger=MEDIUM,
    manifest=sandbox_permissions.manifest_for("node", sandbox_permissions.SAFE),
    persistent=True,
    handler=lambda args, ctx: _execute_code("node", args["code"], ctx, sandbox_permissions.SAFE),
))

# Measured 2026-11-21/22: 6 of 6 run_shell calls failed, each after the user
# had approved it. tasklist / Get-Process (the sandbox cannot see processes),
# `echo 936 > C:\Users\…\Documents\…` (it cannot reach the user's folders) and
# PowerShell pipelines (it runs cmd.exe). Each has a tool that does the job, so
# these are refused before the approval prompt, naming that tool.
_SYSTEM_COMMANDS = re.compile(
    r"\b(tasklist|taskkill|wmic|systeminfo|get-process|get-ciminstance|get-wmiobject|"
    r"get-psdrive|get-volume|get-counter|typeperf|fsutil\s+volume)\b", re.I)
_POWERSHELL = re.compile(r"(^|[|;&]\s*)(get|set|new|remove|select|where|sort|format|invoke|"
                         r"start|stop|test|out|write)-[a-z]+|\$_|@\{", re.I)
_USER_FOLDERS = re.compile(r"\\users\\[^\\]+\\(desktop|documents|downloads|pictures|music|videos)"
                           r"|(^|[\s\"'])(%userprofile%|~)[\\/]", re.I)


def _shell_precheck(args: dict, ctx: ToolContext) -> str | None:
    command = str(args.get("command") or "")
    if _SYSTEM_COMMANDS.search(command):
        return ("The shell runs in a sandbox that cannot see this computer's processes, memory, "
                "disks or services. Use system_info: it reads memory, CPU, disk space, battery "
                "and the programs using the most memory.")
    if _USER_FOLDERS.search(command):
        return ("The shell runs in a sandbox that cannot reach the user's folders. To write, "
                "copy, move or delete files there use change_files; to look use list_folder "
                "or read_file.")
    if _POWERSHELL.search(command):
        return ("run_shell runs cmd.exe, not PowerShell, so this syntax fails. Use cmd syntax, "
                "or do it in Python with run_python.")
    return None


register(ToolSpec(
    name="run_shell",
    description=("Run a cmd.exe command (not PowerShell) in the sandbox, which cannot see the "
                 "user's folders, processes or other apps. Use only when Python cannot do the job: "
                 "system_info for memory/CPU/disk/processes, change_files for the user's files."),
    precheck=_shell_precheck,
    parameters={"command": {"type": "string", "required": True,
                            "description": "The command line to run."}},
    # Shell reaches the wider machine, so it sits in the limited tier and its
    # approval is never reusable — every invocation is asked separately.
    danger=HIGH,
    manifest=sandbox_permissions.manifest_for("shell", sandbox_permissions.LIMITED),
    persistent=True,
    handler=lambda args, ctx: _execute_code("shell", args["command"], ctx, sandbox_permissions.LIMITED),
))


# ── Assets ───────────────────────────────────────────────────────────────────
def _search_assets(args: dict, ctx: ToolContext) -> dict:
    hits = assets.search(args["query"], limit=int(args.get("limit") or 6))
    if not hits:
        return {"status": "success", "summary": "no matches", "output": "No documents matched."}
    lines = [f'[{h["original_name"]} #{h["ordinal"]}] {h["text"][:400]}' for h in hits]
    return {
        "status": "success",
        "summary": f"{len(hits)} match{'es' if len(hits) != 1 else ''}",
        "output": _clip("\n\n".join(lines)),
    }


register(ToolSpec(
    name="search_assets",
    # Five words was not enough for a small model to choose it: measured on
    # qwen2.5:0.5b, "find the invoice in my documents" called run_node.
    # Naming read_asset here was an over-correction: measured on
    # qwen2.5:0.5b, mentioning it made "find the invoice in my documents"
    # call read_asset instead. A sibling named inside a description
    # competes with the tool the description belongs to, so the boundary
    # is drawn by what the caller HAS — words, or an id — not by name.
    description=("Find documents by their words. Searches everything the "
                 "user has given you — PDFs, decks, spreadsheets. Use "
                 "this when you do not have a document id yet. It does "
                 "not search code — graph_query does."),
    parameters={
        "query": {"type": "string", "required": True, "description": "What to look for."},
        "limit": {"type": "integer", "required": False, "description": "Max results."},
    },
    danger=LOW,
    handler=_search_assets,
))


def _asset_named(name: str, ctx: ToolContext) -> dict | None:
    """The newest asset in this conversation stored under `name`.

    Large tool output is archived as an asset called e.g.
    "read_workspace-output.txt", and models ask for it by that name. Measured
    2026-11-22: read_asset and read_result were both called with the filename
    and both answered "no such …", so the output was lost to the turn.
    """
    if not name or not ctx.conversation_id:
        return None
    row = db.connect().execute(
        "SELECT a.id FROM assets a JOIN turn_assets ta ON ta.asset_id = a.id"
        " JOIN turns t ON t.id = ta.turn_id"
        " WHERE t.conversation_id = ? AND a.original_name = ?"
        " ORDER BY a.created_at DESC LIMIT 1", (ctx.conversation_id, name)).fetchone()
    return assets.get(row[0]) if row else None


READ_WAIT_S = 100.0


def _read_asset(args: dict, ctx: ToolContext) -> dict:
    asset = assets.get(args["asset_id"]) or _asset_named(str(args["asset_id"]).strip(), ctx)
    if asset is not None:
        # Changed since (by the person, or by a later turn): the newest is the file now. As this chat has it: the same file
        # attached in another one was read in the French that had been made of it there (2026-12-30).
        here = asset_versions.chat_files(ctx.conversation_id).get(asset["original_name"])
        head = asset_versions.head(asset["id"])
        asset = here if here and asset_versions.head(here["id"]) == head else assets.get(head) or asset
    if asset is None:
        return {"status": "error", "summary": "no such asset",
                "output": "Pass the asset id (asset_…) or the exact file name shown in this chat."}
    # One that a tool has just fetched. A scan takes a while, and "not ready yet" ended the answer there.
    ends = time.monotonic() + READ_WAIT_S
    while asset["status"] == "ingesting" and time.monotonic() < ends and not ctx.should_cancel():
        time.sleep(0.3)
        asset = assets.get(asset["id"]) or {**asset, "status": "failed"}
    if asset["status"] != "ready":
        # §2.6 — never proceed with empty content for an unready asset.
        return {"status": "error",
                "summary": f'asset is {asset["status"]}',
                "output": f'The document "{asset["original_name"]}" is not ready yet.'}
    text = asset.get("extracted_text") or ""
    if args.get("page") not in (None, "") or asset["kind"] in ("image", "screenshot", "docx", "pptx") or not text:
        if (seen := _looked_at(asset, text, args, ctx)) is not None:
            return seen
    if not text:
        # A picture here is one the model doesn't get: _looked_at showed it otherwise.
        why = assets.UNSEEN if asset["kind"] in ("image", "screenshot") else assets.why_no_text(asset["metadata"], asset["kind"])
        return {"status": "error", "summary": why.split(":")[0],
                "output": f'"{asset["original_name"]}" ' + (f"is {why}." if why is assets.UNSEEN else f"has no text ({why}).")}
    return _document_page(text, asset["original_name"], args)


def _looked_at(asset: dict, text: str, args: dict, ctx: ToolContext) -> "dict | None":
    """One page of a PDF or a slide, with its picture; a picture itself; a document with the pictures in it. None: read as text."""
    from ..chat import turns
    from ..context import images, service as context

    name, kind = asset["original_name"], asset["kind"]
    profile = turns.model_profile_of_turn(ctx.turn_id) if ctx.turn_id else None
    looks = images.may_look(*context.provider_for(profile or turns.model_profile_of(ctx.conversation_id)), ctx.conversation_id)
    try:
        page = int(args.get("page") or 0)
    except (TypeError, ValueError):
        page = 0

    def answer(what: str, words: str, seen: "list[dict]") -> dict:
        follows = f"\n\n{'The picture follows' if len(seen) == 1 else 'The pictures follow'}: {'; '.join(p['says'] for p in seen)}." if seen else ""
        return {"status": "success", "summary": what, "output": f"{what}\n{words}{follows}", "pictures": [[p["says"], p] for p in seen]}

    if kind in ("image", "screenshot"):
        shown = [{**p, "says": name} for p in images.for_assets([asset])] if looks else []
        return answer(name, f"The words in it:\n{text}" if text else "", shown) if shown else None
    if kind == "pdf" and (page or not text):
        from ..assets import page_drawer, pdf_text
        read = images.page_texts(text)
        try:
            words, total = (read[page], 0) if page in read else pdf_text.of_page(asset["path"], page or 1)
        except Exception:                                   # noqa: BLE001 - locked or damaged: why_no_text says which
            if not text:
                return None
            words, total = "", 0
        # A scan nobody could read is looked at a few pages at a time.
        wanted = [page] if page and (words or text) else list(range(page or 1, (page or 1) + images.MAX_PAGES))
        got = page_drawer.draw(asset["path"], only=wanted) if looks else page_drawer.Pages()
        total = got.total or total or max(read, default=0)
        if page and total and page > total:
            return {"status": "error", "summary": f"{name} has {total} page(s)", "output": f"{name} has {total} page(s), so there is no page {page}."}
        if not page and not got.shown:
            return None
        seen = [{**p, "says": images._page(n, got.total, name)} for n, p in sorted(got.shown.items())]
        more = (f"\nGo on with \"page\": {wanted[-1] + 1}." if len(wanted) > 1 and wanted[-1] < total else "")
        why = "" if seen or words else " Its page is a picture, and this model can't be shown it. Tell the person so."
        return answer(f"{name}, page {page or 1}" + (f" of {total}" if total else ""), (words or "(no words on it that could be taken out)") + why + more, seen)
    if kind == "pptx" and page:
        marks = {int(n): said.strip() for n, said in zip(*[iter(re.split(r"(?m)^--- Slide (\d+) ---$", text)[1:])] * 2)}
        shown = images.in_document(asset, slide=page) if looks else []
        if page in marks or shown:
            return answer(f"{name}, slide {page}", marks.get(page) or "(no words on it)", shown)
        return {"status": "error", "summary": f"nothing on slide {page}", "output": f"{name} has no slide {page} with anything on it that can be read."}
    if kind in ("docx", "pptx") and looks and not args.get("find") and int(args.get("start_line") or 1) <= 1:
        shown = images.in_document(asset)
        if shown:
            out = _document_page(text, name, args) if text else {"output": f"{name}: no words in it", "summary": name}
            return answer(out["summary"], out["output"], shown)
    return None


# A document is read in pages like read_file's, not clipped like tool output.
# Measured 2026-12-20: an 84-slide lecture deck (76,000 characters) came back as
# its first 2,000 and "stored as an asset", with no way on, so the model wrote 30
# python-pptx scripts, each followed by read_result, hit the step limit after 10
# minutes and answered from part of the deck.
_DOC_LINES = 400
_DOC_CHARS = 24_000
_FIND_HITS = 40


def _document_page(text: str, name: str, args: dict) -> dict:
    lines = text.splitlines()
    needle = str(args.get("find") or "").strip().lower()
    if needle:
        hits = [n for n, line in enumerate(lines, 1) if needle in line.lower()]
        out, last = [], 0
        for n in hits[:_FIND_HITS]:
            for k in range(max(n - 2, last + 1), min(n + 2, len(lines)) + 1):
                out.append(f"{k:>5}| {lines[k - 1]}")
                last = k
        head = f"{name}: {len(hits)} line(s) mention {needle!r}" + (
            f", the first {_FIND_HITS} shown" if len(hits) > _FIND_HITS else "")
        return {"status": "success", "summary": head,
                "output": head + " (each line starts with its number and '| ')\n" + ("\n".join(out) or "(none)")
                + ("\nRead around one with start_line." if hits else "")}
    start = max(1, int(args.get("start_line") or 1))
    chunk, used = [], 0
    for n in range(start, len(lines) + 1):
        line = f"{n:>5}| {lines[n - 1]}"
        if len(chunk) >= _DOC_LINES or used + len(line) > _DOC_CHARS:
            break
        chunk.append(line)
        used += len(line) + 1
    end = start + len(chunk) - 1
    more = ""
    if end < len(lines):
        more = (f"\n\nNOT READ YET: lines {end + 1}-{len(lines)} of {len(lines)}. Before saying the document "
                f"does not contain something, read on with read_asset and \"start_line\": {end + 1}, or jump to it "
                f"with \"find\" and a word to look for.")
    head = (f"{name}: {len(text)} characters, {len(lines)} line(s)"
            + (f", showing {start}-{end}" if more or start > 1 else "")
            + " (each line starts with its number and '| ', which is not part of the document)")
    return {"status": "success", "summary": head.split(" (each line")[0],
            "output": head + "\n" + ("\n".join(chunk) or "(empty)") + more}


register(ToolSpec(
    name="read_asset",
    description=("Read the text of one document by its asset id: an upload or a file Primnox saved. "
                 "Decks come with every slide's text and speaker notes, marked by slide number, and a PDF's pages by theirs. "
                 "Long ones come in pages: go on with start_line, or use find to jump to a word. With page you get one page of a PDF "
                 "or one slide, and see it if you can see pictures: its charts, photos and handwriting. A picture the user sent is shown again."),
    parameters={"asset_id": {"type": "string", "required": True, "description": "The asset id."},
                "start_line": {"type": "integer", "required": False,
                               "description": "Line to start from, for a long document."},
                "find": {"type": "string", "required": False,
                         "description": "Show only the lines that mention this, with the lines around them."},
                "page": {"type": "integer", "required": False,
                         "description": "The number of a PDF's page or a deck's slide to read and look at."}},
    danger=LOW,
    handler=_read_asset,
))


def _read_result(args: dict, ctx: ToolContext) -> dict:
    """Fetch back a tool result the transcript only carries an observation of.

    This is the half of compaction that makes it compaction: a large result
    is replaced with a summary and a `res_…` handle, and that trade is only
    honest if the handle can be redeemed — without this tool the detail is not
    deferred, it is gone, and the model is left reasoning about a summary it
    cannot check.

    Three ways in, because "read it all back" is the worst of them. `find`
    pulls the matching lines and their neighbours, `lines` takes the head, and
    only a bare call returns the whole body. A model that read every result
    back in full would pay for each one twice and land above where it started.
    """
    result_id = (args.get("result_id") or "").strip()
    if not result_id:
        return {"status": "error", "summary": "a result id is required",
                "output": "Pass the res_… id from the observation."}

    text = results.whole(ctx.turn_id, result_id)
    if text is None and _asset_named(result_id, ctx) is not None:
        # A saved output's file name, not a res_ handle: read the file.
        return _read_asset({"asset_id": result_id}, ctx)
    if text is None:
        return {"status": "error", "summary": "no such result",
                "output": f"{result_id} isn't a result of this reply. Results are kept until the "
                          f"reply they were read for is finished: run the tool again."}

    count = text.count("\n") + 1
    query = (args.get("find") or "").strip()
    if query:
        matches, found = results.matching(text, query)
        if not matches:
            return {"status": "success",
                    "summary": f"no lines matching {query!r}",
                    "output": f"{result_id} has no line matching {query!r}. "
                              f"It holds {count} lines; call "
                              f"without `find` to read it."}
        return {"status": "success",
                "summary": f"{matches} matching lines",
                "output": _clip(found)}

    if args.get("lines"):
        try:
            wanted = int(args["lines"])
        except (TypeError, ValueError):
            return {"status": "error", "summary": "lines must be a number",
                    "output": ""}
        return {"status": "success", "summary": f"first {wanted} lines",
                "output": _clip("\n".join(text.splitlines()[:wanted]))}

    return {"status": "success",
            "summary": f"{results.estimate_tokens(text)} tokens, "
                       f"{count} lines",
            "output": _clip(text)}


register(ToolSpec(
    name="read_result",
    description=("Read back the full output of an earlier tool result that "
                 "was summarised. Use the res_… id from an observation. "
                 "Prefer `find` to pull only the lines you need."),
    parameters={
        "result_id": {"type": "string", "required": True,
                      "description": "The res_… id from the observation."},
        "find": {"type": "string", "required": False,
                 "description": "Return only lines matching this text or "
                                "pattern, with their neighbours."},
        "lines": {"type": "integer", "required": False,
                  "description": "Return only the first N lines."},
    },
    danger=LOW,
    handler=_read_result,
))


# ── Memory ───────────────────────────────────────────────────────────────────
# The user's own message opening with one of these is an unambiguous "keep
# this", so the stored row should read "you said" regardless of what flag the
# model passed. "remember to …" is deliberately excluded — that is a task, not
# a request to file a fact.
_REMEMBER_IMPERATIVE = re.compile(
    r"^\s*(?:please\s+)?"
    r"(?:remember\s+(?:that|this)|note\s+(?:that|this)|don'?t\s+forget|"
    r"keep\s+in\s+mind|make\s+(?:a\s+)?note|for\s+the\s+record|save\s+this)\b",
    re.I,
)


def _of_the_person(text: str, ctx: ToolContext) -> str:
    """ "My girlfriend Riya" was kept as "His girlfriend Riya": whoever has a girlfriend isn't a he for that."""
    m = re.match(r"(?:His|Her) ([a-z]+)", text)
    if m is None or not ctx.turn_id:
        return text
    from ..chat.turns import _user_text_of
    return "Their" + text[3:] if re.search(rf"\bmy (?:\w+ )?{m.group(1)}", _user_text_of(ctx.turn_id), re.I) else text


def _remember(args: dict, ctx: ToolContext) -> dict:
    """Save a durable fact about the user, from the conversation.

    This is where memory should be created. A settings screen with a textarea
    asks the user to leave the conversation, restate something they just said,
    and file it themselves — so nobody does it, and the store stays empty while
    the assistant keeps forgetting. The moment a fact is worth keeping is the
    moment it is said.

    `provenance` records who decided. A fact the user asked to be kept and a
    fact the model thought was worth keeping are different claims, and the
    Memory tab shows which is which so a wrong inference can be found and
    removed rather than quietly becoming true.
    """
    from ..memory import service as memory

    text = (args.get("text") or "").strip()
    if not text:
        return {"status": "error", "summary": "nothing to remember",
                "output": "A memory needs text."}

    # This write never leaves the device, so it does not need to stay behind
    # the Privacy Mirror the way the model's own reasoning does. If the fact
    # carries one of THIS step's placeholders (the model saw only §FIRSTNAME_1§,
    # never the real name, so that is the honest thing for it to have written),
    # restore the real value before it is filed — otherwise the fact is
    # permanently unresolvable on every future recall, in every future
    # conversation, even to the user it is about. `ctx.rehydrate` is a no-op
    # on text with no placeholder in it, so this is safe to call unconditionally.
    if ctx.rehydrate is not None:
        text = ctx.rehydrate(text)
    from ..memory.right_year import right_year
    # Typed as "riya", a name comes back from the Mirror as "riya", and kept so it isn't known for one: "forget riya"
    # looks for the words a fact writes with a capital.
    from ..memory.capitals import with_capitals
    text = with_capitals(_of_the_person(right_year(text), ctx), [n for n in ctx.names if n.islower()])

    # Incognito exists to leave no trace. Writing a permanent fact out of a
    # conversation that is never written to disk would be the one thing it
    # promises not to do.
    from ..chat import ephemeral
    if ephemeral.is_incognito(ctx.conversation_id):
        return {"status": "error", "summary": "incognito",
                "output": "This is an incognito chat — nothing here is saved, "
                          "including memories."}
    from ..memory import never_save
    from ..settings import tunables as _tunables
    topic = never_save.sensitive_topic(text)
    if topic and not _tunables.get("memory.sensitive"):
        return {"status": "error", "summary": "sensitive topic",
                "output": f"That is about {topic}, which memory does not save unless the "
                          "person turns on \"Remember sensitive topics\" in Memory. "
                          "Nothing was saved. Tell them that, and carry on."}
    from ..chat import turns as chat_turns
    if chat_turns.memory_is_off(ctx.conversation_id):
        return {"status": "error", "summary": "memory off",
                "output": "Memory is off for this chat, so nothing from it is saved "
                          "to memory."}

    # `asked_by_user` decides whether the Memory tab shows "you said" or
    # "inferred", and a small model gets it wrong in both directions — it
    # flags a passing mention as explicit, and files a literal "remember
    # that …" as an inference. When the user's own message for this turn
    # opens with a remember-imperative, that is not a judgement call: trust
    # the message over the model's flag.
    asked = bool(args.get("asked_by_user"))
    if not asked and ctx.turn_id:
        try:
            from ..chat.turns import _user_text_of
            if _REMEMBER_IMPERATIVE.match(_user_text_of(ctx.turn_id)):
                asked = True
        except Exception:
            pass

    from ..memory import whose_words
    answer = whose_words.answered(text, ctx)
    if answer:
        asked = True                                 # they said yes to it, which is asking
    elif answer is False:                            # "nahi" is no English, and what isn't gets the benefit of the doubt below
        return {"status": "error", "code": whose_words.ASK_FIRST, "summary": "you said no", "output": whose_words.SAID_NO}
    elif whose_words.not_theirs(text, ctx):
        return {"status": "error", "code": whose_words.ASK_FIRST, "summary": "you haven't told Primnox this yourself", "output": whose_words.REFUSED}
    try:
        result = memory.remember(
            text,
            category=(args.get("category") or memory.DEFAULT_CATEGORY),
            provenance=(memory.EXPLICIT if asked else memory.INFERRED),
            conversation_id=ctx.conversation_id,
            turn_id=ctx.turn_id,
        )
    except memory.MemoryTooLong as exc:
        # Returned as a tool error, not raised: the loop feeds this back to the
        # model, which can shorten and call again. A raised exception would
        # fail the turn over a fact that only needed distilling.
        return {"status": "error", "summary": "too long to be one fact",
                "output": str(exc)}
    except memory.MemoryRejected as exc:
        # The store refused an imperative dressed as a fact. Hand the reason
        # back so the model stops trying to file it and moves on.
        return {"status": "error", "summary": "not a fact about the user",
                "output": str(exc)}
    from ..memory import lasting, likes
    if ctx.turn_id:
        from ..chat.turns import _user_text_of
        lasting.hear_name(text, _user_text_of(ctx.turn_id) or "")
    likes.notice_fact(text)                          # "Prefers short replies" is also how to answer from now on
    if not result["stored"]:
        return {"status": "success", "summary": "already known",
                "output": f"Already remembered something equivalent: {text}"}
    return {"status": "success", "summary": "saved to memory",
            "output": f"Remembered: {text}"}


register(ToolSpec(
    name="remember",
    description=("Save a lasting fact about the user — a preference, a name, a "
                 "recurring project, how they like to work. Use it when they "
                 "say to remember something, and when a durable fact about "
                 "THEM comes up. Not for facts about the task at hand."),
    parameters={
        "text": {"type": "string", "required": True,
                 "description": "ONE fact, as a single short standalone "
                                "sentence — 'Prefers concise answers.', not a "
                                "paragraph and not the message it came from. "
                                "Longer text is refused, not truncated. If the "
                                "fact includes something you only saw as a "
                                "placeholder like §FIRSTNAME_1§, write the "
                                "placeholder token itself, exactly as it "
                                "appeared — do NOT paraphrase around it (e.g. "
                                "'name redacted'). This save never reaches the "
                                "cloud, so the real value is restored before "
                                "it is filed; a paraphrase throws that value "
                                "away permanently instead."},
        "category": {"type": "string", "required": False,
                     "description": "personal, work, project or session."},
        "asked_by_user": {"type": "boolean", "required": False,
                          "description": "True when they explicitly asked."},
    },
    danger=LOW,
    # A memory outlives the conversation, so an incognito chat is never
    # offered this. Offered anyway, the refusal read as a failure and a small
    # model retried it eight times, until the step limit ended the turn.
    persistent=True,
    handler=_remember,
))


def _recall_memory(args: dict, ctx: ToolContext) -> dict:
    """Search what is already known. Memory is injected into every prompt, but
    the injection is capped — this reaches past the cap for an older fact."""
    from datetime import datetime

    from ..memory import kept_out, service as memory, when as time_words

    # The user's own words in `when` are turned into a date here, not by the model,
    # which got relative phrases wrong (memory/when.py).
    as_of = time_words.as_of_for(
        when=args.get("when"), as_of=args.get("as_of") or None, query=args.get("query") or "",
        today=datetime.fromtimestamp(memory.now_ms() / 1000).date())
    if as_of is not None and memory.parse_as_of(as_of) is None:
        return {"status": "error", "summary": "unreadable date",
                "output": f"as_of {as_of!r} is not a date. Use YYYY-MM or YYYY-MM-DD."}
    hits = memory.search(args.get("query") or "", limit=int(args.get("limit") or 10),
                         as_of=as_of)
    if hits and (quiet := kept_out.silenced(_speaking_of(ctx) or ("" if ctx is not None and ctx.turn_id else args.get("query") or ""))):
        # The prompt left him out, and "gifts for the family" found him here.
        left = [h for h in hits if memory._is_safety_fact(h["text"]) or not kept_out.about(h["text"], quiet)]
        if not left:
            return _LEFT_ALONE
        hits = left
    if not hits:
        # "Who is Divya?", an hour after "my sister Divya is getting married": nothing was in memory, and the model
        # said so without a look at the chat that has it (2026-12-23). So the look comes with the answer.
        n, said = (0, "") if as_of else _past_chats(args.get("query") or "", ctx, most=3)
        if n == -2:
            return _LEFT_ALONE
        return {"status": "success", "summary": "nothing known" + (f", {n} earlier chat(s)" if n > 0 else ""),
                "output": ("Nothing remembered about that as of " + str(as_of) + "."
                           if as_of else "Nothing remembered about that." + (f" It came up before, though. {said}" if n > 0 else ""))}
    from ..memory import agent, ages
    hits = [{**h, "text": h["text"] + (ages.now(h["text"]) or ages.since(h["text"], h.get("updated_at") or h["created_at"]))} for h in hits]
    if agent.enabled():
        # The day each was said and where it is filed, so a model can tell which
        # of two answers is the newer one, and whose it is.
        from ..memory import folders
        from ..memory.head import _day
        where = folders.labels(h["id"] for h in hits)
        lines = [f"- {_day(h['created_at'])} " + (f"[{where[h['id']]}] " if h["id"] in where else "") + h["text"]
                 for h in hits]
    else:
        lines = [f"- {h['text']}" for h in hits]
    return {"status": "success", "summary": f"{len(hits)} remembered", "output": "\n".join(lines)}


register(ToolSpec(
    name="recall_memory",
    # Descriptions are how a model routes, and these two were described only by
    # what they hold, never by what they are FOR. Asked "what do I prefer",
    # a small model read `graph_query`'s "far cheaper than reading whole files"
    # as a recommendation and called it — getting back twenty-four lines of
    # Primnox's own source and answering the user's question from them, with
    # every appearance of having looked something up. Measured.
    #
    # Nothing was broken underneath: these are separate stores and separate
    # code paths, and `recall_memory` would have searched memories alone. The
    # model simply had no sentence telling it which question belongs where.
    # So each description now names its own subject AND points at the other
    # tool by name, because "this is for X" is weaker guidance than "this is
    # for X, that is for Y" when the choice is what's being got wrong.
    # The time arguments are the ones a small model gets wrong in a way that costs an
    # answer. Told today's date, the local 9B put it (or the month) in as_of on 79%
    # of questions about NOW, and every such call asks memory how things stood on a
    # day the user did not mean. Saying "only for the past" once, after the
    # description, did not move it; putting the rule FIRST and naming the present-
    # tense wording ("these days", "currently") and the two things it must not hold
    # (today, this month) took it to 3% (1 of 36 now-questions) while all 15
    # questions about the past still carried a date. Measured on the dev split with
    # `bench_memory_blind.py --query model` (on shelved/repo-comb-2026-12-05).
    #
    # Dating the past was the other failure: asked to turn "back in October" into a
    # date, it wrote 2026-10 on 20 September 2026, a year off. So it now copies the
    # user's words into `when` (all 15 dev past questions) and memory/when.py does
    # the calendar.
    description=("RULE: fill `when` only when the user asks about a time in the "
                 "PAST, with their own words copied, not converted: 'back in "
                 "March', 'last summer', 'around Christmas', 'two months ago'. A "
                 "question about now — 'currently', 'these days', 'nowadays', "
                 "'still', 'at the moment', 'right now', or one with no time in "
                 "it — never gets `when` or as_of, not today's date and not this "
                 "month, even though you know them. THE tool for questions about "
                 "the user — preferences, habits, their setup, anything they told "
                 "you before. Use it whenever the question says 'I', 'my' or 'me'. "
                 "It does not search code; graph_query does, and cannot answer for "
                 "the user. If the fact is already stated in a message visible "
                 "above, just answer from it — do not call this to look up "
                 "something you can already see. Without `when` it returns what is "
                 "true now; with `when` ('what did I use back in March') it returns "
                 "how things stood then."),
    parameters={
        "query": {"type": "string", "required": False,
                  "description": "What to look for. Omit for everything."},
        "limit": {"type": "integer", "required": False, "description": "Max results."},
        "when": {"type": "string", "required": False,
                 "description": ("Leave empty unless the question is about a PAST "
                                 "time; then the user's own words for it, copied "
                                 "exactly, e.g. 'last summer', 'back in March', "
                                 "'around Christmas', 'two months ago'. Never a date, "
                                 "never today, never this month.")},
        "as_of": {"type": "string", "required": False,
                  "description": ("Leave empty. Only when the user gave an exact date "
                                  "(YYYY-MM or YYYY-MM-DD); otherwise use `when`.")},
    },
    danger=LOW,
    handler=_recall_memory,
))


_FORGET_STOP = frozenset(
    "the a an and or of to in on at for with about what that this those these my me i you your "
    "said told say tell forget remove delete drop fact facts memory memories saved stored "
    "remember thing things anything everything is are was were be it its".split())


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9][a-z0-9'-]*", text.lower())
            if w not in _FORGET_STOP and (len(w) > 2 or w.isdigit())}


def _shares_words(query: str, fact: str) -> bool:
    """True when the fact holds at least two thirds of the query's own words (so both
    of two: "hostel room" does not take "hostel locker 17"). A word also matches a
    longer form of itself: "colour" and "colours"."""
    wanted = _content_words(query)
    if not wanted:
        return False
    have = _content_words(fact)

    def found(w: str) -> bool:
        stem = w[:5] if len(w) >= 5 else w
        return w in have or (len(w) >= 5 and any(h.startswith(stem) for h in have))

    return sum(found(w) for w in wanted) * 3 >= len(wanted) * 2


def _kept_elsewhere(query: str) -> str:
    """What of that name is on the to-do list or the calendar. "Forget the van, Meera's lending us hers" was looked for in
    memory, and the answer was that nothing was stored about a van, with "Book the van" on the list (2026-12-25)."""
    from ..agenda import service as agenda
    from ..todos import service as todos

    try:
        found = [f"- {todos.lines([t])[2:]} (to-do list: todo drops it)" for t in todos.open_() if _shares_words(query, t["text"])]
        found += [f"- {e['title']}, {e['start'][:10]} (calendar: calendar_delete)" for e in agenda.called(query)]
    except Exception:                                         # noqa: BLE001: a hint, not the answer
        return ""
    return "\nBut kept elsewhere, if that is what they mean, which you decide:\n" + "\n".join(found[:5]) if found else ""


def _forget_their_name(said: str) -> str:
    """"Forget my name" is also the one they gave on the first screens (Settings > General): it stands in every prompt, and
    would be used again in the next reply. What to tell the model, or nothing."""
    from ..settings import service as settings_service

    if not re.search(r"\bmy (?:own |first |last |full |real |nick)?name\b", said, re.I) or not settings_service.get("person.name", ""):
        return ""
    settings_service.set_many({"person.name": ""})
    return " The name they gave in Settings is gone too: don't use it."


def _forget_memory(args: dict, ctx: ToolContext) -> dict:
    """Remove stored facts about the user, from the conversation.

    `remember` had no counterpart: the model could write memory from a chat
    but never retract it, so "forget what I told you about X" could only be
    answered with "I can't" and the user had to go to the Memory tab. This
    closes that. It is a soft delete like the tab's own — the row is kept so
    a re-import cannot resurrect it, and it can be restored there.
    """
    from ..memory import service as memory

    query = (args.get("query") or "").strip()
    if not query:
        return {"status": "error", "summary": "nothing specified",
                "output": "Say what to forget — a word or phrase from the "
                          "fact. To clear everything, the user does that from "
                          "the Memory tab."}
    # Retired versions too: "forget what I said about coffee" means every
    # version of it, not just the current one.
    hits = memory.search(query, limit=int(args.get("limit") or 5), include_superseded=True)
    # Whatever memory holds: it isn't brought up from what is going on lately, nor from an old chat.
    from ..memory import forgetting, kept_out
    from ..chat.turns import _user_text_of
    said = (_user_text_of(ctx.turn_id) or "") if ctx.turn_id else ""
    asked = kept_out.wants_gone(said)
    # Asked for by the person: all that is known of whoever or whatever they mean (memory/forgetting.py), and not the five
    # nearest that share a word. A model that tidies up by itself gets no further than those.
    matching, people = forgetting.meant(query, said, memory.live(limit=5_000)) if asked else ([h for h in hits if _shares_words(query, h.get("text") or "")], set())
    names = kept_out.forgotten(query, [h["text"] for h in matching], people) if asked else []
    unnamed = _forget_their_name(said) if asked else ""
    elsewhere = _kept_elsewhere(query) + unnamed
    if not hits and not matching:
        return {"status": "success", "summary": f"forgot {query}" if names or unnamed else "nothing matched",
                "output": f"No stored fact matches {query!r}." + (" It won't be brought up from earlier chats either." if names else "") + elsewhere}
    # Measured 2026-11-24 (ST-013, EV-028 twice): "forget my hostel room" also
    # removed the locker number, and another forget took "Favourite colour is
    # teal". search() ranks by meaning and always returns its top few, so every
    # near neighbour was deleted. Only facts that share the query's own words go.
    if not matching:
        closest = "\n".join(f"- {h['text']}" for h in hits[:3])
        return {"status": "success", "summary": "nothing clearly matched",
                "output": (f"No stored fact clearly matches {query!r}, so nothing was forgotten. "
                           f"Closest saved facts:\n{closest}\nIf one of these is meant, call forget_memory "
                           "again with words from that fact; otherwise tell the user nothing matched." + elsewhere)}
    forgotten = [h["text"] for h in matching if (kept := forgetting.without(h["text"], people)) and not h.get("superseded_by") and memory.update(h["id"], kept) or memory.forget(h["id"])]
    if forgotten and not asked and all(kept_out.wish(t) for t in forgotten):
        kept_out.no_longer_wished(" ".join(forgotten))          # "you can talk about dad again", in any language
    if not forgotten:
        return {"status": "success", "summary": "nothing matched",
                "output": f"No stored fact matches {query!r}."}
    listed = "\n".join(f"- {t}" for t in forgotten)
    return {"status": "success", "summary": f"forgot {len(forgotten)}",
            "output": f"Forgotten (for a month it can be put back, on the Memory screen under Forgotten; then it is erased):\n{listed}{unnamed}"}


register(ToolSpec(
    name="forget_memory",
    description=("Remove a stored fact about the user when they ask you to "
                "forget something — 'forget what I said about X', 'drop that'. "
                "Give a word or phrase from the fact as the query. Soft "
                "delete: recoverable from the Memory tab. Not for clearing "
                "the whole store."),
    parameters={
        "query": {"type": "string", "required": True,
                  "description": "A word or phrase from the fact to forget."},
        "limit": {"type": "integer", "required": False,
                  "description": "Max facts to forget in one call (default 5)."},
    },
    danger=LOW,
    persistent=True,
    handler=_forget_memory,
    shown_risk="medium",
    risk_note="Removes saved memories (recoverable from the Memory page).",
))


# ── Session context ──────────────────────────────────────────────────────────
_SESSION_KINDS = {"goal", "question", "assumption", "fact", "task_state"}


def _session_note(args: dict, ctx: ToolContext) -> dict:
    """Track something about THIS task, as opposed to `remember` (a lasting
    fact about the user, kept across every future conversation). See
    cognition/session.py's module docstring for the full distinction —
    the short version: `remember` outlives this chat, `session_note` does
    not, unless something later calls SessionContext.promote() on it, and
    that is never automatic.
    """
    from ..chat import ephemeral, turns as chat_turns
    from ..cognition import session as session_context

    if not ctx.conversation_id:
        return {"status": "error", "summary": "no conversation",
                "output": "Session context needs an active conversation."}

    kind = (args.get("kind") or "").strip().lower()
    if kind not in _SESSION_KINDS:
        return {"status": "error", "summary": "unknown kind",
                "output": f"kind must be one of: {', '.join(sorted(_SESSION_KINDS))}"}

    text = (args.get("text") or "").strip()
    if ctx.rehydrate is not None:
        text = ctx.rehydrate(text)
    if kind != "task_state" and not text:
        return {"status": "error", "summary": "nothing to note",
                "output": f"A {kind} needs text."}

    turn = chat_turns.current_turn_number(ctx.conversation_id)
    incognito = ephemeral.is_incognito(ctx.conversation_id)
    session_ctx = session_context.for_conversation(
        ctx.conversation_id, persistent=not incognito)

    if kind == "goal":
        session_ctx.set_goal(text, turn=turn)
        output = f"Goal set: {text}"
    elif kind == "question":
        session_ctx.ask(text, turn=turn)
        output = f"Open question noted: {text}"
    elif kind == "assumption":
        confidence = args.get("confidence")
        try:
            confidence = 0.5 if confidence is None else float(confidence)
        except (TypeError, ValueError):
            confidence = 0.5
        session_ctx.assume(text, turn=turn, confidence=confidence)
        output = f"Assumption noted (unconfirmed): {text}"
    elif kind == "fact":
        scope = args.get("scope") or session_context.TASK
        if scope not in session_context.SCOPES:
            scope = session_context.TASK
        session_ctx.note_fact(text, turn=turn, scope=scope)
        output = f"Noted for this session ({scope}): {text}"
    else:  # task_state
        state = (args.get("state") or "").strip().lower()
        if not session_ctx.set_task_state(state):
            return {"status": "error", "summary": "unknown state",
                     "output": f"state must be one of: "
                               f"{', '.join(sorted(session_context.TASK_STATES))}"}
        output = f"Task state set to {state}"

    session_ctx.save()
    return {"status": "success", "summary": f"session {kind} noted", "output": output}


register(ToolSpec(
    name="session_note",
    description=("Track something about the CURRENT task — a goal, a question "
                 "you have not gotten an answer to yet, an assumption you are "
                 "making but have not confirmed, or a fact that matters for "
                 "this session but is not a lasting fact about the user. Use "
                 "this instead of `remember` for anything that stops mattering "
                 "once the task is done — 'the deploy is scheduled for Friday' "
                 "belongs here, 'prefers concise answers' belongs in `remember`. "
                 # Relay run: "make a note of my groceries" went here, the reply
                 # said "Noted", and nothing reached Notes — the user assumed saved.
                 "Not for a note or list the user asks you to make — that is "
                 "create_workspace, which they can open later in Notes."),
    parameters={
        "kind": {"type": "string", "required": True,
                 "description": "goal, question, assumption, fact, or task_state."},
        "text": {"type": "string", "required": False,
                 "description": "The goal/question/assumption/fact text. "
                                "Required for every kind except task_state."},
        "confidence": {"type": "number", "required": False,
                       "description": "0.0-1.0. Only used for kind=assumption; "
                                      "defaults to 0.5."},
        "scope": {"type": "string", "required": False,
                  "description": "global, task, subtask, or temporary. Only "
                                 "used for kind=fact; defaults to task."},
        "state": {"type": "string", "required": False,
                  "description": "not_started, in_progress, blocked, or done. "
                                 "Only used for kind=task_state."},
    },
    danger=LOW,
    handler=_session_note,
))


# ── Knowledge graph ──────────────────────────────────────────────────────────
def _graph_query(args: dict, ctx: ToolContext) -> dict:
    """Answer from the graph rather than from the corpus.

    Returns citation lines, not source. `NODE ingest_bytes() [function
    src=primnox2/assets/service.py loc=L58]` costs a handful of tokens and tells
    the model exactly which file to read next if it needs the body — which is
    cheaper than inlining a body it may not need.
    """
    question = args["question"]
    budget = int(args.get("token_budget") or 2000)
    text = knowledge.query(
        question,
        scope=args.get("scope") or None,
        depth=min(int(args.get("depth") or 2), 4),
        token_budget=budget,
        relation=args.get("relation") or None,
    )
    if not text:
        return {"status": "success", "summary": "no matches",
                "output": "Nothing in the knowledge graph matched. "
                          "The corpus may not be indexed yet."}

    # A wrong tool that returns nothing corrects itself; the model tries again.
    # A wrong tool that returns something plausible does not — and this one
    # always returns something, because a codebase contains a line about
    # roughly any word you can put to it. Asked what the user prefers, it
    # answered out of Primnox's own source and the reply read like recall.
    #
    # The result is still handed over rather than withheld: the guess is
    # keyword-shaped and will misfire on a legitimate question ("why did I
    # write this?"), where suppressing a real answer would be the worse error.
    # It is prepended, not appended, because the note has to be read before the
    # citations it is a warning about — after two thousand tokens of graph, the
    # answer is already forming.
    if _about_the_user(question):
        text = ("NOTE: this reads indexed code and documents, and the question "
                "looks like it is about the user. Nothing below is evidence of "
                "what they said, prefer, or decided — call recall_memory for "
                "that. Use these lines only if the question really was about "
                "the code.\n\n") + text
    return {"status": "success",
            "summary": f"{len(text.splitlines())} graph lines",
            "output": text}


# Whole words only: "my" must not fire on "mypy", and "i" not on every
# identifier containing the letter. Deliberately a small, boring list — the
# note it triggers is a caveat, so a false positive costs one sentence, while
# a clever matcher that fired on prose would cost trust in the caveat itself.
_FIRST_PERSON = re.compile(
    r"\b(i|me|my|mine|myself|we|us|our|ours)\b", re.IGNORECASE)


def _about_the_user(question: str) -> bool:
    return bool(_FIRST_PERSON.search(question or ""))


register(ToolSpec(
    name="graph_query",
    description=("Search indexed CODE AND DOCUMENTS — files, symbols, how a "
                 "system works. Returns nodes and relationships with file:line "
                 "citations, far cheaper than reading whole files. It holds "
                 "nothing about the user: for what they prefer or told you "
                 "earlier, use recall_memory instead."),
    parameters={
        "question": {"type": "string", "required": True,
                     "description": "A symbol, concept, or natural-language question."},
        "depth": {"type": "integer", "required": False,
                  "description": "Hops to traverse, 1-4. Default 2."},
        "relation": {"type": "string", "required": False,
                     "description": "Filter to one relation, e.g. calls, imports, rationale_for."},
        "scope": {"type": "string", "required": False,
                  "description": "Restrict to one indexed scope."},
        "token_budget": {"type": "integer", "required": False,
                         "description": "Max tokens of output. Default 2000."},
    },
    danger=LOW,
    handler=_graph_query,
))


# ── Asking ───────────────────────────────────────────────────────────────────
# A question nobody answered is not licence to guess: the action that depended
# on it must wait, or the guess is indistinguishable from an instruction.
_NO_ANSWER = ("No answer was given. Do not perform the action that depended on "
              "it; tell the user what you need to know and stop.")


def _ask_user(args: dict, ctx: ToolContext) -> dict:
    """Put a question to the user and wait for the answer.

    The alternative to asking is guessing, and a guess from a small model does
    not arrive labelled as one — it arrives as a confident sentence. Asked which
    of two databases to migrate, a 7B picks one and writes the migration.
    Nothing downstream can tell that choice apart from an instruction.

    So this is as much a correctness feature as a courtesy: it converts the most
    expensive kind of hallucination — an invented premise the whole rest of the
    answer is built on — into a question that costs one click.

    Bounded to a short list of concrete options rather than open text. A model
    that is already unsure writes vague open questions ("what would you like me
    to do?"), which move the work back to the user without narrowing anything.
    Being made to enumerate the actual alternatives is what forces the
    ambiguity to become explicit.
    """
    from ..ids import new_id
    from .permissions import (ANSWER_CANCELLED, ANSWER_TEXT, ANSWER_TIMEOUT,
                              ANSWER_UNCLEAR, broker)

    question = (args.get("question") or "").strip()
    if not question:
        return {"status": "error", "summary": "no question",
                "output": "A question needs text."}

    raw = args.get("options") or []
    if isinstance(raw, str):                       # a model may send "a, b, c"
        raw = [p.strip() for p in raw.split(",")]
    labels = [str(o).strip() for o in raw if str(o).strip()][:4]
    if len(labels) < 2:
        return {"status": "error", "summary": "needs options",
                "output": "Give 2-4 concrete options the user can choose "
                          "between. If you cannot name the alternatives, you "
                          "do not yet know what you are asking."}

    options = [{"id": f"opt{i}", "label": l} for i, l in enumerate(labels)]
    # Always available: the user may reject the framing itself, and a question
    # with no way to say "none of these" forces a wrong answer into the record.
    options.append({"id": ANSWER_UNCLEAR, "label": "None of these"})

    request_id = new_id("ask")
    choice = broker.ask(
        request_id=request_id, question=question, options=options,
        turn_id=ctx.turn_id, conversation_id=ctx.conversation_id,
        should_cancel=ctx.should_cancel,
    )
    from ..chat import told

    if choice == ANSWER_CANCELLED:
        return {"status": "error", "summary": "cancelled",
                "output": "The turn was cancelled while waiting."}
    if choice == ANSWER_TIMEOUT:
        return {"status": "error", "summary": "no answer",
                "output": _NO_ANSWER}
    if choice == ANSWER_TEXT:
        words = broker.answer_text(request_id)
        if words:
            told.answered(ctx.turn_id, question, words)
            from ..memory import hears
            hears.person(ctx.conversation_id, ctx.turn_id, words)
            # Their words, quoted, and nothing added: the model reads what they
            # said, not a paraphrase that could already be a guess.
            return {"status": "success", "summary": "answered in their own words",
                    "output": "None of the options fit. The user answered in their own "
                              f"words: \"{words}\". Go by this; if it is still unclear, "
                              "ask again rather than guess."}
    if choice in (ANSWER_UNCLEAR, ANSWER_TEXT):
        told.answered(ctx.turn_id, question, f"None of these ({', '.join(labels)})")
        return {"status": "success", "summary": "none of these",
                "output": "The user rejected all the options. Do not pick one "
                          "anyway — ask a different question or say what is "
                          "unclear."}

    picked = next((o["label"] for o in options if o["id"] == choice), None)
    if picked is None:
        return {"status": "error", "summary": "no usable answer",
                "output": _NO_ANSWER}
    told.answered(ctx.turn_id, question, picked)
    return {"status": "success", "summary": f"answered: {picked}",
            "output": f"The user chose: {picked}"}


register(ToolSpec(
    name="ask_user",
    description=("Ask the user a question when you genuinely do not know "
                 "something you need — which file they meant, which of two "
                 "readings of the request is right, whether to overwrite. "
                 "Prefer this over guessing: a guess you write down is "
                 "indistinguishable from an instruction they gave you. Do NOT "
                 "use it for things you can find out with another tool. Put "
                 "the question in a reply of its own: if one answer would "
                 "change another question, ask separately, and any action "
                 "that depends on the answer goes in a LATER reply, after "
                 "you have it. Prefer deciding low-stakes questions "
                 "yourself."),
    parameters={
        "question": {"type": "string", "required": True,
                     "description": "One specific question, in plain words."},
        "options": {"type": "array", "required": True,
                    "description": "2-4 concrete choices. Name the real "
                                   "alternatives, not 'yes'/'no' unless the "
                                   "question is genuinely binary."},
    },
    danger=LOW,
    handler=_ask_user,
))


# "No earlier chat mentions the name" was untrue: they had asked for it not to be brought up.
_LEFT_ALONE = {"status": "success", "summary": "nothing to bring up",
               "output": "Nothing that may be brought up: the person asked for this to be forgotten or left alone. Say only that you have "
                         "nothing on it. Don't claim that no chat mentions it, and don't ask who it is."}


def _no_past_chats(ctx: ToolContext) -> "dict | None":
    """Why earlier chats may not be looked into from here, or None."""
    from ..chat import ephemeral
    # Incognito is a chat with no connection to the others, in both directions.
    if ctx.conversation_id and ephemeral.is_incognito(ctx.conversation_id):
        return {"status": "error", "summary": "off in incognito",
                "output": "Past chats are not searched from an incognito chat."}
    from ..settings import tunables as _tunables
    if not _tunables.get("chats.search_past"):
        return {"status": "error", "summary": "search of past chats is off",
                "output": "Searching earlier chats is switched off. Tell the person it can be "
                          "turned on in Memory (\"Search and reference chats\"), and answer from "
                          "this conversation."}
    return None


def _speaking_of(ctx: ToolContext) -> str:
    """What the person speaks of, in their words and not in the model's: who is never to be mentioned may be looked up
    when they name him, not for "suggest gifts for the family"."""
    from ..chat.turns import _user_text_of
    from ..memory import kept_out
    return kept_out.speaking_of(ctx.conversation_id, ctx.turn_id, _user_text_of(ctx.turn_id)) if ctx is not None and ctx.turn_id else ""


def _past_chats(query: str, ctx: ToolContext, **kw) -> "tuple[int, str]":
    """Inside a project, only that project's chats; outside one, only plain chats. And first the part of this very
    chat that no longer fits: moved to a small model, it was looked for in memory, in other chats and in files, and
    "nothing mentions a caterer" was the answer to somebody who had given her number (2026-12-24)."""
    from ..chat import past, turns
    from ..context.service import first_sent
    before = first_sent(ctx.conversation_id)
    mine = past.in_this_chat(ctx.conversation_id, query, before) if before is not None else ""
    n, said = (0, "") if _no_past_chats(ctx) is not None else past.look(
        query, scope=turns.folder_of(ctx.conversation_id), here=ctx.conversation_id, speaking_of=_speaking_of(ctx), **kw)
    if not mine:
        return n, said
    return 1 + max(0, n), _SAID_HERE + mine + (f"\n\n{said}" if n > 0 else "")


_SAID_HERE = "From earlier in this very chat, no longer shown above, in the order it was said; where they differ, the last one holds:\n"


def _search_past_chats(args: dict, ctx: ToolContext) -> dict:
    """Find earlier conversations about something, with the lines that say most of it."""
    query = (args.get("query") or "").strip()
    n, text = _past_chats(query, ctx)
    if n <= 0 and (no := _no_past_chats(ctx)) is not None:
        return no
    if n == -2:
        return _LEFT_ALONE
    if n < 0:
        return {"status": "error", "summary": "nothing to search for",
                "output": "Pass a few words naming the topic, such as 'budget laptop', or a day, such as 'yesterday'."}
    if not n:
        return {"status": "success", "summary": "no matches",
                "output": f"No earlier chat mentions {query!r}."}
    return {"status": "success", "summary": f"{n} chat(s)", "output": text}


register(ToolSpec(
    name="search_past_chats",
    description=("Search the user's OTHER, earlier chats by topic. Use when they refer to a "
                 "previous conversation ('like we discussed last week', 'that recipe you gave me'). "
                 "Not for this chat, and not for facts about the user (that is recall_memory)."),
    parameters={"query": {"type": "string", "required": True,
                          "description": "A few words naming the topic, and the day if they name one: "
                                         "'payments table name yesterday'. A day alone lists its chats."}},
    danger=LOW,
    handler=_search_past_chats,
))


def _recall_conversation(args: dict, ctx: ToolContext) -> dict:
    """Query the live conversation graph — what THIS chat has established.

    Separate from graph_query because the two answer different questions:
    graph_query knows the codebase, this knows what we decided ten turns ago.
    """
    if not ctx.conversation_id:
        return {"status": "error", "summary": "no conversation",
                "output": "There is no active conversation to recall from."}
    g = live_graph.for_conversation(ctx.conversation_id)
    query = (args.get("query") or "").strip()

    if not query:
        text = g.render()
        return {"status": "success", "summary": f"{len(g.nodes)} tracked",
                "output": text or "Nothing tracked in this conversation yet."}

    from ..chat import past
    from ..context.service import first_sent
    said = past.in_this_chat(ctx.conversation_id, query, first_sent(ctx.conversation_id))
    hits = g.recall(query)
    if not hits and not said:
        return {"status": "success", "summary": "no matches",
                "output": f"Nothing with these words was said earlier in this conversation: {query!r}. Other words may find it."}
    lines = [f"{h['label']} ({h['kind']}, mentioned {h['mentions']}x, "
             f"turns {h['first_turn']}-{h['last_turn']})" for h in hits]
    return {"status": "success", "summary": f"{len(hits) or said.count(chr(10)) + 1} match(es)",
            "output": "\n\n".join(x for x in (
                said and _SAID_HERE + said,
                hits and "What it was about:\n" + "\n".join(lines)) if x)}


register(ToolSpec(
    name="recall_conversation",
    # Its sibling `recall_memory` already says "use it whenever the question
    # says 'I', 'my' or 'me'", and that rule was still losing: measured on
    # qwen2.5:0.5b, "what do you already know about me?" called this one. A
    # rule stated on only one side of a confusable pair is a rule the model
    # reads after it has already chosen, so the exclusion is stated here too.
    #
    # "Already visible above" caveat added 2026-09-13: qwen3.5:9b's own
    # reasoning trace would state the correct fact from a message two turns
    # up, then call this tool anyway instead of just answering — 9/16 correct
    # across two runs with the full catalogue advertised, vs 32/32 on
    # qwen2.5:0.5b (which has no reasoning trace and never reaches for the
    # tool at all). Not a recall failure; a self-correction that doesn't
    # always finish before the model commits to a tool call. See
    # .primnox/construction/predictions.md, 2026-09-13.
    description=("Recall what THIS CONVERSATION has established — what was "
                 "said, decisions taken, entities and files discussed. Not for facts about "
                 "the user themselves; recall_memory holds those. Use for "
                 "'the option we picked earlier' or 'that file from before' "
                 "when it is NOT already visible above. If a message you can "
                 "already see states the answer, just answer from it directly "
                 "— this tool is for what scrolled out of view, not a check "
                 "on what is still in front of you."),
    parameters={
        "query": {"type": "string", "required": False,
                  "description": "What to look for. Omit for the full working set."},
    },
    danger=LOW,
    handler=_recall_conversation,
))


def _json_arg(text: str):
    """A JSON value a model sent as text, forgiving stray closing brackets after it.

    2026-12-20, DeepSeek Flash building a deck: a 21,000-character `files`
    string ended "...})();\\n"}}}" -- one brace too many -- and the whole call was
    refused, costing a retry of all 21,000 characters. Anything else after the
    value is still an error. Raises json.JSONDecodeError like json.loads."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        value, end = json.JSONDecoder().raw_decode(text.strip())
        rest = text.strip()[end:]
        if rest.strip(" \t\r\n}]"):
            raise
        return value


_EDIT_PATH_KEYS = ("path", "file", "filename", "file_path", "name")


def _edit_path(edit: dict, current: dict, files: dict) -> str:
    """Which workspace file one edit is for.

    2026-12-20, DeepSeek Flash fixing a deck: its edits said `"file": "deck.js"`,
    then nothing at all, and each was refused as "no file ''" until it guessed
    `path` on the third try. Other names for the key are taken, and with none,
    the one file whose text holds the edit's `old` is."""
    for key in _EDIT_PATH_KEYS:
        value = edit.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if len(current) == 1:
        return next(iter(current))
    old = str(edit.get("old") or "")
    if old:
        holding = [p for p in current if old in files.get(p, current[p])]
        if len(holding) == 1:
            return holding[0]
    return ""


# ── Workspaces ───────────────────────────────────────────────────────────────
def _create_workspace(args: dict, ctx: ToolContext) -> dict:
    files = args["files"]
    if isinstance(files, str):
        try:
            files = _json_arg(files)
        except json.JSONDecodeError:
            return {"status": "error", "summary": "files must be a JSON object of path → content",
                    "output": ""}
    if not isinstance(files, dict) or not files:
        return {"status": "error", "summary": "files must be a non-empty object", "output": ""}

    try:
        ws = workspaces.create(
            args["kind"], _plain_title(args["title"]), files,
            origin_turn_id=ctx.turn_id, conversation_id=ctx.conversation_id,
        )
    except ValueError as exc:
        return {"status": "error", "summary": str(exc), "output": ""}
    # The "files are stored, nothing ran" note used to be appended right
    # here. It now comes from cognition/validator.py instead — the same
    # note, applied generically after any tool's handler returns, which is
    # what let update_workspace start carrying it too (see that module's
    # docstring for why it had been missing there).
    return {"status": "success",
            "summary": f'created workspace "{ws["title"]}" with {len(files)} file(s)',
            "output": f'workspace {ws["workspace_id"]} v1: {", ".join(ws["paths"])}',
            "workspace_id": ws["workspace_id"]}


register(ToolSpec(
    name="create_workspace",
    # The pair create/update is the one a small model inverts most often —
    # measured on qwen2.5:0.5b, "build me a todo app" called update_workspace
    # and "add dark mode to that app" called create_workspace, exactly the
    # wrong way round. What distinguishes them is not the verb, it is whether
    # a workspace already exists, so that is what the description leads with.
    description=("Make a NEW versioned workspace for generated work — code, "
                 "docs, apps. Use this when nothing exists yet and you have "
                 "no workspace id. To change something you already made, use "
                 "update_workspace. To read back what is in one, use "
                 "read_workspace — read_asset is for the user's own uploads. "
                 "A note or list the user asks you to make or keep ('make a note "
                 "of…', 'jot down…') is one too: kind markdown. It is saved and "
                 "shows in Notes, where they can open it later."),
    parameters={
        "kind": {"type": "string", "required": True,
                 "description": "react | python | node | markdown | html | notebook | doc | shell"},
        "title": {"type": "string", "required": True, "description": "A short name."},
        "files": {"type": "object", "required": True,
                  "description": 'JSON object mapping path to file content.'},
    },
    danger=LOW,
    persistent=True,
    handler=_create_workspace,
))


def _read_workspace(args: dict, ctx: ToolContext) -> dict:
    """Read back the current content of a workspace by its id.

    Measured live: asked to write a 1500-word essay, the model called
    create_workspace, then reflexively called read_asset on the workspace id
    it had just been given — read_asset only knows about the user's own
    uploads, so that failed with "no such asset", and the essay it had just
    written was never confirmed. Worse, on a LATER turn asking a question
    about that essay, nothing in the transcript let the model look the
    content back up, so it answered from a guess instead of the real text.
    create_workspace and update_workspace both return a workspace_id for
    exactly this reason — this is the tool that redeems it.
    """
    ws = workspaces.get(args["workspace_id"])
    if ws is None:
        return {"status": "error", "summary": "no such workspace", "output": ""}
    files = ws.get("files") or {}
    if not files:
        return {"status": "error", "summary": "empty",
                "output": "This workspace has no files."}
    path = (args.get("path") or "").strip()
    if path and path not in files:
        msg = f"There is no {path!r}; this workspace has {', '.join(files)}."
        return {"status": "error", "summary": "no such file", "output": msg}
    # Paged like Hermes Agent's read_file, not clipped. Clipped at 2,000
    # characters with a note pointing at an asset that was never stored, an
    # 18,000-character slide deck could not be edited: the model saw only the
    # top of it, searched four times for the "asset", and gave up (2026-11-22).
    find = (args.get("find") or "").strip().lower()
    start = max(1, int(args.get("start_line") or 1))
    parts, used, more = [], 0, ""
    for name in ([path] if path else list(files)):
        lines = files[name].splitlines()
        head = f"--- {name} --- v{ws['version']}, {len(lines)} lines (the numbers are not part of the file)"
        if find:
            hits = [i for i, line in enumerate(lines) if find in line.lower()]
            if not hits:
                parts.append(f"{head}\nno line contains {args.get('find')!r}")
                continue
            show = sorted({j for i in hits[:6] for j in range(max(0, i - _WS_BEFORE), min(len(lines), i + _WS_AFTER))})
            rows, last = [], None
            for j in show:
                if last is not None and j != last + 1:
                    rows.append("  …")
                rows.append(f"{j + 1:>5}| {lines[j]}")
                last = j
            parts.append(head + "\n" + "\n".join(rows))
            continue
        first = start if path else 1
        rows = []
        for n in range(first, len(lines) + 1):
            row = f"{n:>5}| {lines[n - 1]}"
            if used + len(row) > _WS_READ_CHARS:
                more = (f"\n… stopped at line {n - 1} of {name}; read on with path={name!r} "
                        f"start_line={n}, or jump to a part with find.")
                break
            rows.append(row)
            used += len(row) + 1
        parts.append(head + "\n" + "\n".join(rows))
        if more:
            break
    scripts = [p for p in files if p.endswith((".py", ".js"))]
    if scripts:
        # Measured 2026-11-24 (RV-032, Haiku): asked to add speaker notes, the
        # model read deck.js and answered "I can't add speaker notes to the
        # existing deck from here", then asked permission for the very thing
        # the user had just asked for. The built file is never edited directly;
        # the script that builds it is. Saying so here, where it reads, is what
        # turns "I can't" into the two calls that do it.
        more += (f"\n\nThis workspace holds a script ({', '.join(scripts)}). What it builds (a deck, chart "
                 "or file) is changed by editing the script with update_workspace and then running it "
                 "again with run_workspace_script; do not ask the user whether to, since Primnox asks "
                 "them itself before code runs. If nothing in it needs to change, run it as it is.")
    return {"status": "success",
            "summary": f'v{ws["version"]}: {len(files)} file(s)',
            "output": "\n\n".join(parts) + more}


_WS_READ_CHARS = 24_000
_WS_BEFORE, _WS_AFTER = 8, 40


register(ToolSpec(
    name="read_workspace",
    description=("Read back the current content of a workspace YOU created "
                 "or edited, by the workspace id you were given, as numbered "
                 "lines. Use this to check what you wrote, or before editing "
                 "part of it — do not rely on remembering it. For one part of "
                 "a long file (a slide, a function), pass path and find. "
                 "read_asset is a different tool, for documents the USER uploaded."),
    parameters={
        "workspace_id": {"type": "string", "required": True,
                         "description": "The workspace id, from create_workspace or update_workspace."},
        "path": {"type": "string", "required": False, "description": "One file, e.g. index.html."},
        "find": {"type": "string", "required": False,
                 "description": "Show only the lines around this text, e.g. a slide's title."},
        "start_line": {"type": "integer", "required": False,
                       "description": "Line to start from, to read on in a long file."},
    },
    danger=LOW,
    handler=_read_workspace,
))


def _update_workspace(args: dict, ctx: ToolContext) -> dict:
    from . import patching

    files = args.get("files") or {}
    if isinstance(files, str):
        try:
            files = _json_arg(files)
        except json.JSONDecodeError:
            return {"status": "error", "summary": "files must be a JSON object", "output": ""}
    edits = args.get("edits") or []
    if isinstance(edits, str):
        try:
            edits = _json_arg(edits)
        except json.JSONDecodeError:
            return {"status": "error", "summary": "edits must be a JSON array", "output": ""}
    if isinstance(edits, dict):
        edits = [edits]
    if not files and not edits:
        return {"status": "error", "summary": "nothing to change",
                "output": "Send edits (find-and-replace on one part) or files (whole new content)."}
    if edits:
        # Applied to the CURRENT version, in order, so a later edit sees an
        # earlier one; a file also sent whole in `files` is edited on top of it.
        current = (workspaces.get(args["workspace_id"]) or {}).get("files")
        if current is None:
            return {"status": "error", "summary": "no such workspace", "output": ""}
        files = dict(files)
        skip = patching.noops(edits)
        for i, edit in enumerate(edits, 1):
            if i - 1 in skip:
                continue
            if not isinstance(edit, dict):
                return {"status": "error", "summary": f"edit {i} is not an object", "output": ""}
            path = _edit_path(edit, current, files)
            text = files.get(path, current.get(path))
            if text is None:
                msg = (f"edit {i}: no file {path!r} in this workspace; it has {', '.join(current)}." if path else
                       f"edit {i} names no file, and its old text isn't in exactly one of them. "
                       f'Add "path", one of: {", ".join(current)}.')
                return {"status": "error", "summary": msg, "output": msg}
            try:
                files[path], _ = patching.apply(text, str(edit.get("old") or ""), str(edit.get("new") or ""),
                                                bool(edit.get("replace_all")))
            except patching.EditError as exc:
                msg = f"edit {i} on {path}: {exc} Nothing was changed."
                return {"status": "error", "summary": f"edit {i} did not apply", "output": msg}
    try:
        res = workspaces.update(
            args["workspace_id"], files, turn_id=ctx.turn_id,
            conversation_id=ctx.conversation_id, summary=args.get("summary"),
        )
    except KeyError as exc:
        return {"status": "error", "summary": str(exc), "output": ""}
    if res.get("unchanged"):
        # "Content was identical." alone was read as "try again": measured
        # 2026-11-24 (RV-032, Haiku), seven whole-file rewrites of deck.js in a
        # row, each byte-for-byte the same, until the turn timed out without the
        # deck ever being built. The scheduler ends the turn on a third one.
        return {"status": "success", "summary": "no changes",
                "output": ("Content was identical: the workspace is already exactly this, and writing it "
                           "again changes nothing. If it is right, move on (run it with "
                           "run_workspace_script, or answer). If something must change, send an edit "
                           "whose new text differs from the current text.")}
    output = f'workspace {args["workspace_id"]} is now v{res["version"]}'
    scripts = [p for p in res["changed_paths"] if p.endswith((".py", ".js"))]
    if scripts:
        # Editing a deck or chart script changes the source, not what it built.
        # Measured 2026-11-24 (RV-032, Haiku over the Claude Code bridge): "add
        # speaker notes" edited deck.js, got back only "v2: deck.js", and the
        # turn ended telling the user deck.pptx still had the old notes. The
        # run stays a separate call on purpose: running code asks permission.
        output += (f". {', '.join(scripts)} changed, but what it built before (the deck, chart "
                   f"or file) is still the old version. Run it again now, before you reply: "
                   f'<tool name="run_workspace_script">{{"workspace_id": "{args["workspace_id"]}", '
                   f'"file": "{scripts[0]}"}}</tool>')
    return {"status": "success",
            "summary": f'v{res["version"]}: {", ".join(res["changed_paths"])}',
            "output": output,
            "workspace_id": args["workspace_id"]}


register(ToolSpec(
    name="update_workspace",
    description=("Change a workspace that ALREADY exists, by the id you were "
                 "given. To change one part (a slide, a paragraph, a function), "
                 "send edits: each replaces an exact piece of the current text, "
                 "so everything else stays as it was. Send whole files only for "
                 "a rewrite. If you have no workspace id, there is nothing to "
                 "update: use create_workspace. Read it first with "
                 "read_workspace so old is copied exactly."),
    parameters={
        "workspace_id": {"type": "string", "required": True, "description": "Workspace to edit."},
        "edits": {"type": "array", "required": False,
                  "description": ('Find-and-replace edits, in order: [{"path": "index.html", '
                                  '"old": "exact current text", "new": "replacement"}]. old must '
                                  'match one place; add surrounding lines if it is not unique.')},
        "files": {"type": "object", "required": False,
                  "description": "JSON object of path → whole new content, for rewritten files only."},
        "summary": {"type": "string", "required": False, "description": "What changed."},
    },
    danger=LOW,
    persistent=True,
    handler=_update_workspace,
))


# ── Artifacts ────────────────────────────────────────────────────────────────
# A page, a document, a diagram or a file the user will keep and reuse, opened in
# a panel beside the chat. artifacts/service.py owns the rules (kinds, the 2 MB
# cap, versions); these three handlers only translate its refusals into a
# result the model can act on.
def _artifact_refusal(exc: Exception) -> dict:
    msg = exc.args[0] if isinstance(exc, KeyError) and exc.args else str(exc)
    return {"status": "error", "summary": msg.split(". ")[0][:160], "output": msg}


def _plain_title(title) -> str:
    """A name as words. A model writing a page writes its title as HTML too: the card and the tab said
    "Kettle &amp; Leaf" (2026-12-22). Only what a model names; a name a person types is theirs."""
    return html.unescape(str(title or ""))


def _artifact_create(args: dict, ctx: ToolContext) -> dict:
    if not ctx.conversation_id:
        return {"status": "error", "summary": "no conversation",
                "output": "An artifact belongs to a conversation, and this call has none."}
    from ..chat import ephemeral
    if ephemeral.is_incognito(ctx.conversation_id):
        # An artifact is saved for good, and an incognito chat saves nothing.
        # Said plainly, with what to do instead, rather than "no conversation".
        return {"status": "error", "summary": "not in incognito",
                "output": ("Artifacts aren't saved in an incognito chat, because an incognito chat "
                           "keeps nothing. Put the content in your reply instead: a code block for "
                           "a page or code, or the text itself for a document. If the person wants "
                           "to keep it as an artifact, they can ask again in an ordinary chat.")}
    try:
        art = artifacts.create(ctx.conversation_id, _plain_title(args.get("title")), args.get("kind"),
                               args.get("content"), language=args.get("language"),
                               turn_id=ctx.turn_id)
    except (ValueError, KeyError) as exc:
        return _artifact_refusal(exc)
    return {"status": "success",
            "summary": f'created {art["kind"]} artifact "{art["title"]}"',
            "output": (f'artifact {art["id"]} v1 ({art["kind"]}, {art["bytes"]} bytes) is open beside '
                       "the chat for the user. Do not paste its content into your reply; say in a "
                       "sentence what you made. To change it later, use artifact_update with this id."
                       + review.of_artifact(art["kind"], args.get("content") or "")),
            "artifact_id": art["id"]}


register(ToolSpec(
    name="artifact_create",
    description=("Make an ARTIFACT: a substantial, self-contained piece the user will keep, "
                 "reuse or run, shown in a panel beside the chat. Use it for a web page or "
                 "small app (html), a document, report or essay (markdown), a diagram "
                 "(mermaid) or image (svg), a spreadsheet (sheet), slides (slides), a whiteboard (board) or a design (design) the user can work in, or a whole file of code (code). Do NOT use it for "
                 "a short answer, an explanation, a list, a snippet of a few lines or anything "
                 "that only makes sense inside the conversation: answer in the reply. To change "
                 "an artifact you already made, use artifact_update, not this. html must be one "
                 "self-contained page (inline CSS and JavaScript) that needs no network: it runs "
                 "offline and cannot load fonts, images or other scripts from the internet. "
                 "Design it for its subject: no purple gradients, rows of identical cards or emoji "
                 "icons, and every control works. Unless the ui-design skill is already in your "
                 "instructions, read it first for a page people will look at or use. "
                 "The one exception is these libraries: add the usual <script src> tag and "
                 "Primnox swaps it for an offline copy. Tailwind: https://cdn.tailwindcss.com . "
                 "Chart.js: https://cdn.jsdelivr.net/npm/chart.js . D3: "
                 "https://cdn.jsdelivr.net/npm/d3@7 . React: https://unpkg.com/react@18/umd/"
                 "react.production.min.js, https://unpkg.com/react-dom@18/umd/"
                 "react-dom.production.min.js and https://unpkg.com/@babel/standalone/babel.min.js, "
                 "then write JSX in <script type=\"text/babel\">. Primnox's motion kit (videos): "
                 "https://primnox.tech/kit/motion.js (read the motion-graphics skill). Its looks kit (skies, glass, pixel art, "
                 "drawn lines): https://primnox.tech/kit/looks.js (read the standout-looks skill). localStorage is kept between "
                 "visits (up to 5 MB), so trackers and tools can save their data there, and a "
                 "download link or button (an <a download> with a blob: or data: URL) saves the "
                 "file for the user when they click it. "
                 'A spreadsheet is kind="sheet", and it is the answer to any request for a CSV, an Excel file or a table of data to keep: the user edits it beside the chat and downloads it as .xlsx or .csv from its menu, so put the rows themselves in it, never a page that generates them. It is a JSON object, {"sheets":[{"name":"Budget","rows":[["Item","Cost"],["Bus","₹1,200"],["Total","=SUM(B2:B2)"]]}]}. Use Excel formulas for anything worked out, never the answer typed in. A cell may be an object to style it: {"t":"Total","s":{"b":1,"bg":"#d9dbf7","f":"#,##0.00"}}; {"t":"FALSE","k":"check"} is a box to tick, {"t":"Doing","k":"list","o":["To do","Doing"]} a dropdown. "freeze":1 keeps the first row in view; "charts":[{"kind":"column","range":"A1:B9","title":"Cost"}] draws one (column, bar, line, area, pie), placed clear of the table. '
                 'slides, board (a whiteboard) and design (screens, posters) are JSON too: {"theme":"Paper","pages":[{"name":"Title","notes":"what to say","items":[{"k":"text","x":92,"y":72,"w":1090,"t":"Key points","fs":48,"b":1}]}]}. A slide is 1280 by 720: keep everything inside it with about 90 to spare at the sides, and nothing over anything else. Themes: Paper, Night, Sand, Forest, Ocean, Ink. k is text, rect, ellipse, diamond, tri, note (a sticky note), frame (a section of a board or an artboard of a design, its name in t; what is placed over it is on it), line (an arrow; "from" and "to" the ids of two things join them) or stamp (one emoji in t). Each has x, y, w, h, and if wanted t words, fs their size, b bold, a l|c|r, c fill, s outline, ink word colour, rd corners, id. Colours: #hex, yellow, orange, red, pink, purple, blue, teal, green, grey, white, black, none, and in slides and designs ink, soft, accent, accent2, bg, which follow the theme. Start a line with "• " for a bullet. Change one with edits to the lines of the things that change.'),
    parameters={
        "title": {"type": "string", "required": True, "description": "A short name, e.g. 'Budget tracker'."},
        "kind": {"type": "string", "required": True,
                 "description": "html | markdown | svg | mermaid | sheet | slides | board | design | code"},
        "content": {"type": "string", "required": True,
                    "description": "The whole thing: the page's HTML, the document's markdown, the "
                                   "<svg> markup, the mermaid source or the file's code. At most 2 MB."},
        "language": {"type": "string", "required": False,
                     "description": "For kind code only: python, typescript, rust, …"},
    },
    danger=LOW,
    persistent=True,
    handler=_artifact_create,
))


def _open_study(args: dict, ctx: ToolContext) -> dict:
    from ..study import chat_offers
    topic = " ".join(str(args.get("topic") or "").split())[:120]
    if not topic:
        return {"status": "error", "summary": "no topic", "output": "Give the topic to teach."}
    if not ctx.conversation_id or not chat_offers.open_lesson(ctx.conversation_id, ctx.turn_id, topic):
        return {"status": "error", "summary": "Study is not available here",
                "output": "Study cannot open in this chat. Teach it in your reply instead."}
    return {"status": "success", "summary": f'opened a lesson on "{topic}"',
            "output": (f'Study is now open with a lesson on "{topic}". Do not write the lesson '
                       "in your reply; say in a sentence that it is open.")}


register(ToolSpec(
    name="open_study",
    description=("Open STUDY: an interactive lesson with steps and checkpoint questions, shown to "
                 "the user straight away. You decide when it helps: they want to learn, understand "
                 "or revise a subject (\"teach me recursion\", \"I have a DBMS exam tomorrow\", "
                 "\"quiz me on normalization\"). Do NOT use it for a quick fact, a short "
                 "explanation, fixing an error, or a task they want done for them."),
    parameters={
        "topic": {"type": "string", "required": True,
                  "description": "What to teach, e.g. 'DBMS normalization'."},
    },
    danger=LOW,
    persistent=True,
    handler=_open_study,
))


def _artifact_update(args: dict, ctx: ToolContext) -> dict:
    try:
        before = (artifacts.get(args["id"]) or {}).get("content") or ""
    except (KeyError, TypeError):
        before = ""
    try:
        res = artifacts.update(args["id"], content=args.get("content"), edits=args.get("edits"),
                               turn_id=ctx.turn_id, summary=args.get("summary"),
                               conversation_id=ctx.conversation_id)
    except (ValueError, KeyError) as exc:
        return _artifact_refusal(exc)
    if res.get("unchanged"):
        return {"status": "success", "summary": "no changes",
                "output": ("The artifact is already exactly this, so no new version was made. If it is "
                           "right, move on and answer; if something must change, send an edit whose "
                           "new text differs from the current text."),
                "artifact_id": res["id"]}
    # Told only what this change broke (review.of_change).
    now = artifacts.get(res["id"]) or {}
    return {"status": "success", "summary": f'{res["title"]} is now v{res["version"]}',
            "output": (f'artifact {res["id"]} is now v{res["version"]}; the panel beside the chat shows it.'
                       + review.of_change(now.get("kind") or "", before, now.get("content") or "")),
            "artifact_id": res["id"]}


register(ToolSpec(
    name="artifact_update",
    description=("Change an artifact that ALREADY exists, by the id artifact_create gave you. "
                 "To change one part, send edits: each replaces an exact piece of the current "
                 "text and everything else stays as it was, so a small change stays small. If an "
                 "edit does not match, nothing is changed and you are told why. Send content (the "
                 "whole new text) only for a real rewrite. With no id there is nothing to update: "
                 "use artifact_create. Call artifact_read first if you need the exact current text."),
    parameters={
        "id": {"type": "string", "required": True, "description": "The artifact id."},
        "edits": {"type": "array", "required": False,
                  "description": ('Find-and-replace edits, in order: [{"old": "exact current text", '
                                  '"new": "replacement"}]. old must match one place; add '
                                  'surrounding lines if it is not unique, or set replace_all.')},
        "content": {"type": "string", "required": False,
                    "description": "The whole new content, for a rewrite only."},
        "summary": {"type": "string", "required": False, "description": "What changed, in a few words."},
    },
    danger=LOW,
    persistent=True,
    handler=_artifact_update,
))

_ARTIFACT_READ_CHARS = 24_000


def _artifact_read(args: dict, ctx: ToolContext) -> dict:
    art = artifacts.get(args["id"])
    if art is None or (ctx.conversation_id and art["conversation_id"] != ctx.conversation_id):
        return {"status": "error", "summary": "no such artifact",
                "output": f'There is no artifact {args["id"]} in this conversation.'}
    lines = art["content"].splitlines()
    start = max(1, int(args.get("start_line") or 1))
    rows, used, more = [], 0, ""
    for n in range(start, len(lines) + 1):
        row = f"{n:>5}| {lines[n - 1]}"
        if used + len(row) > _ARTIFACT_READ_CHARS:
            more = f"\n… stopped at line {n - 1} of {len(lines)}; read on with start_line={n}."
            break
        rows.append(row)
        used += len(row) + 1
    head = (f'--- {art["title"]} ({art["kind"]}) --- v{art["version"]}, {len(lines)} lines '
            "(the numbers are not part of the artifact)")
    return {"status": "success", "summary": f'v{art["version"]}: {len(lines)} lines',
            "output": head + "\n" + "\n".join(rows) + more}


register(ToolSpec(
    name="artifact_read",
    description=("Read back the current content of an artifact YOU made, by its id, as numbered "
                 "lines. Use it before artifact_update so old is copied exactly. read_asset is for "
                 "files the user uploaded."),
    parameters={
        "id": {"type": "string", "required": True, "description": "The artifact id."},
        "start_line": {"type": "integer", "required": False,
                       "description": "Line to start from, to read on in a long artifact."},
    },
    danger=LOW,
    handler=_artifact_read,
))


# ── Skills ───────────────────────────────────────────────────────────────────
def _near_skill(name: str, active: dict):
    """The one skill a misspelt name plainly means, or None.

    Measured 2026-12-21: DeepSeek V4.1 Flash read "primnox-help" in the list and
    wrote "prinox-help" twice (its tokens for the word drop the m). The second
    identical call tripped the repeat guard and the turn ended with nothing made.
    A name within two letters of exactly one skill is that skill; two close
    matches stay an error, since guessing between them could load the wrong one."""
    import difflib

    wanted = (name or "").strip().lower()
    if not wanted:
        return None
    close = [n for n in active
             if difflib.SequenceMatcher(None, wanted, n.lower()).ratio() >= 0.85
             or wanted.replace("-", "").replace("_", "").replace(" ", "")
             == n.lower().replace("-", "").replace("_", "")]
    return active[close[0]] if len(close) == 1 else None


def _read_skill(args: dict, ctx: ToolContext) -> dict:
    from ..skills import loader as skills

    skill = skills.get(args["name"])
    if skill is None:
        skill = _near_skill(args["name"], skills.active_skills())
    if skill is None:
        known = ", ".join(n for n, s in skills.active_skills().items() if not s.by) or "none"
        return {"status": "error",
                "summary": f'no skill called {args["name"]!r}',
                "output": f"Available skills: {known}."}

    brought = ""
    # A skill is a directory, not one file. `frontend-slides` instructs the
    # model to include the whole of viewport-base.css in every deck and to read
    # a template's design.md before using it — so without this the skill's own
    # instructions name files nothing can open, and it quietly produces decks
    # missing the stylesheet that makes them work.
    wanted = (args.get("file") or "").strip()
    if wanted:
        content = skill.read_asset(wanted)
        if content is None:
            available = skill.assets()
            return {"status": "error",
                    "summary": f"no file {wanted!r} in {skill.name}",
                    "output": ("Files in this skill:\n"
                               + "\n".join(available[:80]) if available
                               else "This skill has no supporting files.")}
        return {"status": "success",
                "summary": f"{skill.name}/{wanted} ({len(content)} chars)",
                "output": _no_sandbox_note(content, ctx) + content}

    if skill.code:
        from ..coding import rea, sessions as code_sessions
        if code_sessions.folder_for(ctx.conversation_id) is None:
            return {"status": "success", "summary": f"{skill.name} is for Code sessions", "output": skills.IN_CODE_ONLY.format(skill=skill)}
        if skill.name == rea.SKILL:
            brought = rea.arrive(ctx)
    if skill.source:
        from ..coding import sessions as code_sessions
        skill = skills.here(skill, code_sessions.folder_for(ctx.conversation_id) is not None)

    assets = skill.assets()
    listing = ""
    if assets:
        shown = assets[:40]
        listing = ("\n\n---\nSupporting files — read one with "
                   '<tool name="read_skill">{"name": "%s", "file": "…"}</tool>:\n'
                   % skill.name) + "\n".join(shown)
        if len(assets) > len(shown):
            listing += f"\n… and {len(assets) - len(shown)} more"
    return {"status": "success", "summary": f"loaded {skill.name}",
            "output": (_no_sandbox_note(skill.body, ctx) if not skill.source else "") + skill.body + listing + brought}


def _no_sandbox_note(text: str, ctx: ToolContext) -> str:
    """Above what Primnox's own skills say about run_python, in a Code session, which has none."""
    from ..coding import own_python, sessions as code_sessions
    if not any(name in text for name in own_python.SANDBOX_TOOLS) or code_sessions.folder_for(ctx.conversation_id) is None:
        return ""
    return f"[{own_python.recipe()}]\n\n"


register(ToolSpec(
    name="read_skill",
    description="Read a skill's instructions, or one of its supporting files.",
    parameters={
        "name": {"type": "string", "required": True,
                 "description": "The skill's name."},
        "file": {"type": "string", "required": False,
                 "description": "Optional supporting file, e.g. 'viewport-base.css'."},
    },
    # Reads a file that ships with the app. Nothing to sandbox, nothing to ask
    # about — prompting here would train the user to click through prompts.
    danger=LOW,
    handler=_read_skill,
))


# ── Design system ────────────────────────────────────────────────────────────
def _render_slide_json(args: dict, ctx: ToolContext) -> dict:
    """Render a layout request JSON to PPTX via the design system."""
    import json
    from ..ppt_design.renderer import render_layout_json

    try:
        spec = args.get("spec")
        if isinstance(spec, str):
            spec = json.loads(spec)
        if not isinstance(spec, dict):
            return {"status": "error", "summary": "spec must be a JSON object",
                    "output": ""}

        # Named after the deck, not "deck.pptx": the Library showed a column of
        # identical deck.pptx files that could only be told apart by date.
        filename = args.get("filename")
        if not filename:
            import re as _re
            stem = _re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", str(spec.get("title") or "")).strip()[:60]
            filename = f"{stem or 'deck'}.pptx"
        theme = args.get("theme") or "light"

        ok, msg = render_layout_json(spec, filename, theme=theme)
        if ok:
            return {"status": "success", "summary": f"created {filename}",
                    "output": msg}
        else:
            return {"status": "error", "summary": "layout error",
                    "output": msg}
    except Exception as e:
        return {"status": "error", "summary": "render failed",
                "output": str(e)}


register(ToolSpec(
    name="render_slide_json",
    description=("Render a layout request JSON to a PPTX file. The JSON "
                 "routes through the design system: no code generation, just "
                 "layout selection and deterministic rendering."),
    parameters={
        "spec": {"type": "object", "required": True,
                 "description": "Layout request: {slide_type, title, bullets, ...}"},
        "filename": {"type": "string", "required": False,
                     "description": "Output filename; defaults to the deck's title, e.g. 'Q3 review.pptx'."},
        "theme": {"type": "string", "required": False,
                  "description": "light | dark | brand"},
    },
    danger=LOW,
    persistent=True,
    handler=_render_slide_json,
))
