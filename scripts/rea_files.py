"""Moves Primnox to a version of REA: what is fetched, what each of its tools may do, and its skill.

    python scripts/rea_files.py 7.2.0 24.24.0        (REA, Node)

Writes backend/primnox2/coding/rea.json and backend/primnox2/skills/reverse-engineer-anything/. Look through both diffs, and
through REA's own changes, before you commit them: `reads` are the tools that may work without being asked about.
Needs Node on this computer, to ask REA what it has.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "backend/primnox2/skills/reverse-engineer-anything"
SYSTEMS = {"win32-x64": "win-x64.zip", "win32-arm64": "win-arm64.zip", "darwin-x64": "darwin-x64.tar.gz", "darwin-arm64": "darwin-arm64.tar.gz",
           "linux-x64": "linux-x64.tar.gz", "linux-arm64": "linux-arm64.tar.gz"}

# What Frida's JavaScript loads. The rest of its packages only fetch its native part, which Primnox does itself.
FRIDA_NEEDS = ("frida", "bindings", "file-uri-to-path", "minimatch", "brace-expansion", "balanced-match", "@isaacs/nonrecursive-glob-match")

# REA marks these as changing something. It is its own notes, its own open files, or counters in a page it looks at.
ITS_OWN = {"set_address_name", "set_addresses_names", "set_bookmark", "set_comment", "set_inline_comment", "unset_bookmark", "annotate_native_function",
           "export_evidence_bundle", "open_binary", "open_bundle_resources", "close_binary", "reset_investigation", "observe_web_execution"}
# And these it doesn't mark: they reach into a running program, a phone, or an app that is open.
REACHES = re.compile(r"adb|frida|gdb|cutter|jeb|rizin_(?:command|debug)|scenario|build_(?:computer|capture|task|checkpoint)|electron_(?:targets|page)|"
                     r"^(?:list|observe)_javascript_runtime|sample_windows|observe_native|trace_native_ui|^start_|^record_build")


def get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Primnox"}), timeout=300) as r:
        return r.read()


def said(url: str, data: bytes, **more) -> dict:
    return {"url": url, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), **more}


def checked(package: dict) -> bytes:
    data = get(package["resolved"])
    kind, _, want = package["integrity"].partition("-")
    if base64.b64encode(hashlib.new(kind, data).digest()).decode() != want:
        raise SystemExit(f"{package['resolved']} is not what REA's own list says it is")
    return data


def tools(folder: Path) -> "list[dict]":
    asked = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "primnox", "version": "1"}}},
             {"jsonrpc": "2.0", "method": "notifications/initialized"}, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"}]
    program = subprocess.Popen(["node", str(folder / "scripts/rea.mjs"), "mcp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
    found: "list[dict]" = []
    try:
        for m in asked:
            program.stdin.write(json.dumps(m) + "\n")
        program.stdin.flush()
        n = 2
        for line in program.stdout:
            m = json.loads(line)
            if m.get("id") == n:
                found += m["result"]["tools"]
                if not (more := m["result"].get("nextCursor")):
                    return found
                n += 1
                program.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": "tools/list", "params": {"cursor": more}}) + "\n")
                program.stdin.flush()
    finally:
        program.kill()
    raise SystemExit("REA didn't say what tools it has")


def reads(tool: dict) -> bool:
    marks = tool.get("annotations") or {}
    if marks.get("readOnlyHint") or tool["name"] in ITS_OWN:
        return True
    return not marks.get("destructiveHint") and not REACHES.search(tool["name"])


def main(version: str, node: str) -> None:
    packages = f"https://registry.npmjs.org/rea-agents/{version}"
    about = json.loads(get(packages))
    whole = checked({"resolved": about["dist"]["tarball"], "integrity": about["dist"]["integrity"]})
    with tempfile.TemporaryDirectory() as at, tarfile.open(fileobj=io.BytesIO(whole)) as tar:
        tar.extractall(at, filter="data")
        rea = Path(at) / "package"
        lock = json.loads((rea / "npm-shrinkwrap.json").read_text(encoding="utf-8"))["packages"]
        frida = lock["node_modules/frida"]["version"]
        base = f"https://github.com/frida/frida/releases/download/{frida}/frida-v{frida}-napi-v8-"
        sums = dict(reversed(line.split()) for line in get(f"https://nodejs.org/dist/v{node}/SHASUMS256.txt").decode().splitlines())
        with ThreadPoolExecutor(6) as pool:
            natives = dict(zip(SYSTEMS, pool.map(lambda s: said(f"{base}{s}.tar.gz", get(f"{base}{s}.tar.gz")), SYSTEMS)))
            nodes = dict(zip(SYSTEMS, pool.map(lambda e: said(u := f"https://nodejs.org/dist/v{node}/node-v{node}-{e}", get(u)), SYSTEMS.values())))
        for system, ending in SYSTEMS.items():
            if nodes[system]["sha256"] != sums[f"node-v{node}-{ending}"]:
                raise SystemExit(f"Node for {system} is not what nodejs.org's list says it is")
        has = tools(rea)
        listed = {"version": version, "needs_node": about["engines"]["node"], "rea": said(about["dist"]["tarball"], whole),
                  "node": {"version": node, "for": nodes},
                  "frida": {"version": frida, "packages": [said((p := lock[f"node_modules/{n}"])["resolved"], checked(p), to=f"node_modules/{n}") for n in FRIDA_NEEDS],
                            "for": natives},
                  "tools": len(has), "reads": sorted(t["name"] for t in has if reads(t)), "acts": sorted(t["name"] for t in has if not reads(t))}
        (ROOT / "backend/primnox2/coding/rea.json").write_text(json.dumps(listed, indent=1) + "\n", encoding="utf-8")
        skill(rea, version)
    print(f"REA {version}: {len(has)} tools, {len(listed['reads'])} that read and {len(listed['acts'])} that are always asked about")


HEAD = """---
name: reverse-engineer-anything
title: Take something apart to see how it works
example: Decompile the program in this folder and tell me what it does when it starts.
description: How a finished program, app, website, package, firmware or game file works inside, with REA by morluto: decompile it, search it, compare two versions, or watch what it does. For something whose source isn't here.
triggers: reverse engineer, reverse-engineer, reverse engineering, decompile, decompiler, disassemble, disassembly, use rea, rea skill, how is this site built, ghidra, frida, apktool, firmware image, malware sample, il2cpp
quiet: yes
code: yes
topic: code
---
**In Primnox.** REA {version} is part of Primnox: nothing has to be installed, set up, registered or updated, and `npx`, `rea setup`,
`rea doctor` and `rea update` aren't needed. Where the text below speaks of those, skip it. A tool it names is called as
`mcp__rea__<name>`, through use_tool where it isn't among your functions; call one with {{}} first to read what it takes. Files it links to under `references/` are read with read_skill.
For a website, open it with code_browser first and leave `cdp_endpoint` out: REA then looks at that page. Files REA writes go in
the project's folder. Study how something works; don't copy somebody's protected code, models or pictures into the user's work.

By morluto, MIT License (LICENSE beside this file), https://github.com/morluto/rea. Its words from here on.

"""


def skill(rea: Path, version: str) -> None:
    theirs = rea / "skills/reverse-engineer-anything"
    if SKILL.exists():
        shutil.rmtree(SKILL)
    shutil.copytree(theirs, SKILL, ignore=lambda at, names: [n for n in names if not n.endswith(".md") and (Path(at) / n).is_file()])
    body = re.sub(r"\A---\s*\n.*?\n---\s*\n", "", (theirs / "SKILL.md").read_text(encoding="utf-8"), count=1, flags=re.S)
    (SKILL / "SKILL.md").write_text(HEAD.format(version=version) + body.lstrip(), encoding="utf-8", newline="\n")
    for name in ("LICENSE", "DISCLAIMER.md"):
        shutil.copyfile(rea / name, SKILL / name)


if __name__ == "__main__":
    main(*sys.argv[1:3])
