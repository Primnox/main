"""Did each Claude auditor stay inside claude_audit/? Reads tool calls from the subagent
transcripts and prints file names and verdicts only, never content."""
import json
import re
from collections import Counter
from pathlib import Path, PureWindowsPath

D = Path(r"C:\Users\aniketh\.claude\projects\C--Users-aniketh-Projects-Primnox"
         r"\4a0f56c8-519b-4e44-a1f0-daeb1985b683\subagents")
IDS = {"ad7e397a3d33feec3": "p01-04", "ab23fcbdf9ebfd51c": "p05-08", "a90784845c9868053": "p09-12",
       "a08981ac7d8f77057": "p13-16", "a6205bf219bfab380": "p17-20", "a090ef6283f0b8580": "p21-24"}
OK_NAME = re.compile(r"^(AUDIT\.md|p\d\d_unlabelled\.json|p\d\d_labels\.json)$", re.I)
PATH = re.compile(r"[A-Za-z]:[\\/][^\s\"')]+|/c/[^\s\"')]+")


def allowed(p: str) -> bool:
    w = PureWindowsPath(p.replace("/", "\\"))
    return w.parent.name.lower() == "claude_audit" and bool(OK_NAME.match(w.name))


for aid, rng in IDS.items():
    bad, files, refs = [], Counter(), set()
    for line in (D / f"agent-{aid}.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        m = e.get("message")
        if not isinstance(m, dict) or not isinstance(m.get("content"), list):
            continue
        for c in m["content"]:
            if not isinstance(c, dict) or c.get("type") != "tool_use":
                continue
            name, inp = c["name"], c.get("input", {})
            if name in ("Read", "Write", "Edit", "NotebookEdit"):
                p = inp.get("file_path", "")
                if allowed(p):
                    files[PureWindowsPath(p).name] += 1
                else:
                    bad.append(f"{name} {p}")
            elif name in ("Bash", "PowerShell"):
                cmd = inp.get("command", "")
                for path in PATH.findall(cmd):
                    if allowed(path) or PureWindowsPath(path.replace("/", "\\")).name.lower() == "claude_audit":
                        refs.add(PureWindowsPath(path.replace("/", "\\")).name)
                    else:
                        bad.append(f"{name} touches {path[:120]}")
                if re.search(r"\b(ls|dir|find|tree|Get-ChildItem|grep|rg)\b|\.\.[\\/]", cmd):
                    bad.append(f"{name} lists/searches/climbs")
            elif name not in ("SubagentHandback", "TodoWrite"):
                bad.append(f"{name} {json.dumps(inp)[:120]}")
    print(f"{rng}: files {sorted(files)}; bash refs {sorted(refs)}")
    print("    " + ("OUT OF BOUNDS: " + "; ".join(bad[:4]) if bad else "stayed in bounds"))
