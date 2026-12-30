"""Brings the skills other people wrote into Primnox, or to a newer version of them.

    python scripts/outside_skills.py

Downloads the five collections below from GitHub and writes backend/primnox2/skills/others/: every skill as its author wrote it, the licence it
came under, and index.json, which says where each is from and how Primnox finds it. Look through the difference before you commit it: this is
text a model will follow, and scripts somebody may run. Primnox reads them where they are and changes nothing in them (skills/elsewhere.py
says what their words are called here, at the moment one is read).

What isn't brought: a skill that can't work here (`finder.fit`), anything that isn't text, its authors' own tests, and what LEFT_OUT names, each with its reason.
"""
from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend/primnox2/skills/others"
sys.path.insert(0, str(ROOT / "backend"))

# In this order: where two have a skill of one name, the later one's gets its collection's name behind it.
COLLECTIONS = [
    {"key": "anthropics", "repo": "anthropics/skills", "by": "Anthropic", "licence": "Apache 2.0", "text": "skills/mcp-builder/LICENSE.txt"},
    {"key": "superpowers", "repo": "obra/superpowers", "by": "Jesse Vincent", "licence": "MIT", "text": "LICENSE"},
    {"key": "mattpocock", "repo": "mattpocock/skills", "by": "Matt Pocock", "licence": "MIT", "text": "LICENSE"},
    {"key": "addyosmani", "repo": "addyosmani/agent-skills", "by": "Addy Osmani", "licence": "MIT", "text": "LICENSE"},
    {"key": "trailofbits", "repo": "trailofbits/skills", "by": "Trail of Bits", "licence": "CC BY-SA 4.0", "text": "LICENSE"},
]

_OWN = "Primnox has its own for this, made for the tools that are here. This one needs LibreOffice"
_ITSELF = "it is about using its own collection"
_CLAUDE = "it sets up or drives Claude Code"
_PART = "it is one step of a process whose other steps can't work here"
LEFT_OUT = {
    "anthropics": {"docx": _OWN, "pdf": _OWN, "pptx": _OWN, "xlsx": _OWN, "academy-guide": "it recommends Anthropic's courses",
                   "brand-guidelines": "it is Anthropic's own brand", "discernment-nudge": "it adds a note to every answer, and nobody asked for one",
                   "doc-coauthoring": "it came without a licence", "skill-creator": _CLAUDE + ". Primnox makes skills itself",
                   "canvas-design": "it draws with 5.5 MB of fonts, and without them it doesn't work"},
    "superpowers": {"using-superpowers": _ITSELF, "diagnosing-superpowers": _ITSELF},
    "mattpocock": {"ask-matt": _ITSELF, "setup-matt-pocock-skills": _ITSELF, "git-guardrails-claude-code": _CLAUDE, "scaffold-exercises": "it is for its author's own courses"},
    "addyosmani": {"using-agent-skills": _ITSELF, "browser-testing-with-devtools": "it needs a connector to Chrome. try-the-app does this with Primnox's browser"},
    "trailofbits": {"devcontainer-setup": _CLAUDE, "testing-handbook-generator": _CLAUDE, "let-fate-decide": "it plans work by drawing tarot cards",
                    "interpreting-culture-index": "it judges people by a personality test",
                    "second-opinion": "it starts other agents past Primnox's rules for them (coding/antigravity.py)",
                    "yara-rule-authoring": "it is full of what malware looks like, which a virus scanner may take for the thing itself",
                    "adjudicate-regression": _PART, "replay-regression": _PART, "reproduce-regression": _PART},
}

# What people say when they want one of these, for the ones whose subject nothing of Primnox's own covers. Every skill comes by its name too
# ("the grilling skill"), and through find_skill. A word that also means something else stays out: "hypothesis test" is statistics, a nurse writes a "handoff document" and a baker a
# "launch checklist".
SAY = {
    "algorithmic-art": "algorithmic art, p5.js", "slack-gif-creator": "gif for slack, slack gif, slack emoji", "internal-comms": "internal comms, internal announcement, company newsletter, 3p update",
    "using-git-worktrees": "git worktree", "receiving-code-review": "address the review comments, respond to the review comments, answer the review comments",
    "improve-codebase-architecture": "improve the architecture, improve my architecture, codebase architecture",
    "domain-modeling": "domain model, ubiquitous language", "codebase-design": "deep module", "pr": "pr description, pull request description, describe this pull request",
    "to-tickets": "into tickets", "writing-for-agents": "agents.md, claude.md", "migrate-to-shoehorn": "shoehorn",
    "ci-cd-and-automation": "ci/cd, ci pipeline, github actions workflow, deployment pipeline", "observability-and-instrumentation": "observability, opentelemetry, add logging, add metrics, add tracing",
    "deprecation-and-migration": "deprecate this, deprecate the, deprecate our", "documentation-and-adrs": "architecture decision record, write an adr",
    "security-and-hardening": "harden my, harden this, security hardening, security holes, secure my app, secure my api, vulnerabilities in my, sql injection in, xss in",
    "shipping-and-launch": "deploy checklist, deployment checklist, production ready, production-ready",
    "code-simplification": "simplify this code, simplify my code, simplify this function, clean up this code, clean up my code, refactor this, refactor my",
    "spec-driven-development": "write a spec, write the spec, write a prd", "planning-and-task-breakdown": "break this into tasks, break it into tasks, break this down into tasks",
    "idea-refine": "refine my idea, refine this idea, sharpen my idea", "git-workflow-and-versioning": "merge conflict, semantic versioning, branching strategy",
    "guidelines-advisor": "smart contract, solidity", "solana-vulnerability-scanner": "solana program, solana contract, anchor program", "algorand-vulnerability-scanner": "algorand",
    "cairo-vulnerability-scanner": "starknet, cairo contract", "cosmos-vulnerability-scanner": "cosmwasm, cosmos sdk", "substrate-vulnerability-scanner": "substrate pallet, polkadot pallet",
    "ton-vulnerability-scanner": "ton contract, ton smart contract", "token-integration-analyzer": "erc20, erc-20", "secure-workflow-guide": "run slither, slither scan",
    "burpsuite-project-parser": "burp suite, burpsuite", "constant-time-analysis": "timing side channel, timing attack, constant-time code", "cvss-scoring": "cvss",
    "dwarf-expert": "dwarf debug, dwarf info, debug_info", "firebase-apk-scanner": "firebase apk", "github-triage": "triage my issues, triage the issues, triage open issues, triage our issues, triage my pull requests",
    "migrate-orjson-to-meteorjson": "meteorjson", "modern-cpp": "modern c++, c++20, c++23, c++26", "modern-python": "migrate to uv, set up uv, set up ruff, pyproject.toml",
    "mutation-testing": "mutation testing", "open-sourcing": "open source this project, open source my, open-source my, open-source this, make my repo public, make this repo public, make this repository public",
    "property-based-testing": "property-based test, property based test, property-based testing, fast-check, proptest", "semgrep-rule-creator": "semgrep rule", "semgrep": "semgrep", "codeql": "codeql",
    "sarif-parsing": "sarif", "supply-chain-risk-auditor": "audit my dependencies, dependency audit, risky dependencies",
    "address-sanitizer": "addresssanitizer, address sanitizer", "aflpp": "afl++, aflplusplus", "atheris": "atheris, fuzz my python, fuzz this python, python fuzzing",
    "cargo-fuzz": "cargo fuzz, cargo-fuzz, fuzz my rust, rust fuzzing", "libafl": "libafl", "libfuzzer": "libfuzzer", "ossfuzz": "oss-fuzz, oss fuzz", "ruzzy": "ruzzy, fuzz my ruby, ruby fuzzing",
    "harness-writing": "fuzzing harness, fuzz harness, write a fuzzer", "wycheproof": "wycheproof", "mermaid-to-proverif": "proverif", "trailmark": "trailmark", "variant-analysis": "variant analysis",
    "vulnerability-triage-brocards": "vulnerability report, bug bounty report", "writing-lean-proofs": "lean 4, lean proof, mathlib", "zeroize-audit": "zeroize, zeroization",
}

_TESTS = re.compile(r"(?:^|/)(?:tests?|__tests__|evals?|node_modules|\.git)/")


def fetch(repo: str) -> "tuple[str, dict[str, bytes]]":
    """The commit, and every file. GitHub writes the commit into the archive itself."""
    with urllib.request.urlopen(urllib.request.Request(f"https://codeload.github.com/{repo}/zip/HEAD", headers={"User-Agent": "Primnox"}), timeout=120) as r:
        z = zipfile.ZipFile(io.BytesIO(r.read()))
    return z.comment.decode(), {i.filename.split("/", 1)[1]: z.read(i) for i in z.infolist() if not i.is_dir()}


def is_text(data: bytes) -> bool:
    try:
        return "\0" not in data.decode("utf-8")
    except UnicodeDecodeError:
        return False


def digest(folder: Path) -> str:
    """One number for all a skill holds, so that a test sees any change to somebody else's words."""
    h = hashlib.sha256()
    for f in sorted((p for p in folder.rglob("*") if p.is_file() and "__pycache__" not in p.parts), key=lambda p: p.relative_to(folder).as_posix()):
        h.update(f.relative_to(folder).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def main() -> None:
    from primnox2.skills import elsewhere, finder
    shutil.rmtree(OUT, ignore_errors=True)
    taken: set[str] = {p.parent.name for p in OUT.parent.glob("*/SKILL.md")}
    index, unused = [], set(SAY)
    for c in COLLECTIONS:
        commit, files = fetch(c["repo"])
        folders = sorted(p[:-len("/SKILL.md")] for p in files if p.endswith("/SKILL.md"))
        skills, left = [], dict(LEFT_OUT[c["key"]])
        for folder in folders:
            inside = {p[len(folder) + 1:]: data for p, data in files.items() if p.startswith(folder + "/")
                      and not any(p.startswith(f + "/") for f in folders if f.startswith(folder + "/"))}
            fields, body = finder.parse(inside["SKILL.md"].decode("utf-8", "replace"))
            theirs = (fields.get("name") or folder.rsplit("/", 1)[-1]).lower()
            if finder._NOT_OFFERED.search(folder + "/") or not finder.NAME_RE.match(theirs) or theirs in LEFT_OUT[c["key"]]:
                left.pop(theirs, None)
                continue
            if why := finder.fit(body, [f for f in inside if f != "SKILL.md"], folder):
                print(f"  can't work here: {theirs} ({'; '.join(why)})")
                continue
            name = f"{theirs}-{c['key']}" if theirs in taken else theirs
            taken.add(name)
            kept = {rel: data for rel, data in inside.items() if not _TESTS.search(rel) and Path(rel).suffix.lower() not in elsewhere.PACKED and is_text(data)}
            for rel, data in kept.items():
                dest = OUT / c["key"] / name / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data)
            say = [w.strip() for w in SAY.get(theirs, "").split(",") if w.strip()]
            unused.discard(theirs)
            skills.append({"name": name, "folder": folder, "files": len(kept), "sha256": digest(OUT / c["key"] / name), **({"say": say} if say else {})})
        (OUT / c["key"] / "LICENSE").write_bytes(files[c["text"]])
        if "THIRD_PARTY_NOTICES.md" in files:
            (OUT / c["key"] / "THIRD_PARTY_NOTICES.md").write_bytes(files["THIRD_PARTY_NOTICES.md"])
        index.append({k: c[k] for k in ("key", "repo", "by", "licence")} | {"commit": commit, "skills": skills})
        print(f"{c['repo']} at {commit[:7]}: {len(skills)} skills" + (f"; LEFT_OUT names what it hasn't got: {sorted(left)}" if left else ""))
    (OUT / "index.json").write_text(json.dumps({"collections": index}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(sum(len(c["skills"]) for c in index), "skills,", sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) // 1000, "KB",
          f"; SAY names no skill: {sorted(unused)}" if unused else "")


if __name__ == "__main__":
    main()
