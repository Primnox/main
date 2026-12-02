"""The Claude CLI as Study's model: a `call(messages, schema, **kw) -> JsonResult`.

Study's pipeline takes its model as a plain callable (`generate.generate_plan(call=...)`),
so anything that answers a structured request can stand in for Ollama. This one
shells out to `claude -p`, so a suite run spends the tokens of whichever account
the CLI is signed in to, not the account of the session that started the run.

Two things make that true rather than hoped for:

* The environment is scrubbed. A process started from a Claude desktop session
  inherits ANTHROPIC_* and CLAUDE_CODE_* variables that point the CLI at the
  session's own account (base URL, account and organisation ids, host auth).
  They are removed, so the CLI falls back to its own stored login.
* The call is lean: no tools, no skills, no MCP servers, no settings or project
  files, no saved session. Without that, every call carries about 28k tokens of
  the CLI's own prompt (measured: 12.6k cached on first use, 15k read after),
  which would drown the few hundred tokens a narration beat actually needs.

    python scripts/study_suite/run.py --cli                  # sonnet
    python scripts/study_suite/run.py --cli --cli-model haiku

Errors are values, as in `models.oneshot`: a failed call returns a JsonResult
with `error` set, and the pipeline treats it like any model that did not answer.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "backend"))

from primnox2.models.oneshot import JsonResult  # noqa: E402

# Variables that tie a child process to the session that spawned it.
_SCRUB_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_", "CLAUDE_AGENT_")
_SCRUB_NAMES = {"CLAUDE_PID", "CLAUDE_PREVIEW_CLASSIFIER_FLOOR"}


def clean_env(env: dict[str, str] | None = None) -> dict[str, str]:
    """`env` without anything that points the CLI at another session's account.
    CLAUDE_CONFIG_DIR is kept: it is how a second login is chosen on purpose."""
    env = dict(os.environ if env is None else env)
    return {k: v for k, v in env.items()
            if not k.upper().startswith(_SCRUB_PREFIXES) and k.upper() not in _SCRUB_NAMES}


def transcript(messages: list[dict]) -> tuple[str, str]:
    """(system prompt, prompt) from chat messages. `claude -p` takes one prompt,
    so a repair round, which sends the model its own earlier reply back, is
    written out as a short transcript."""
    system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system" and m.get("content"))
    parts = []
    for m in messages:
        if m.get("role") == "user":
            parts.append(m["content"])
        elif m.get("role") == "assistant":
            parts.append("Your earlier reply was:\n" + m["content"])
    return system, "\n\n".join(parts)


class CliModel:
    """Callable stand-in for `oneshot.complete_json_any`, with running totals."""

    def __init__(self, model: str = "sonnet", *, exe: str | None = None, timeout_s: float = 240.0):
        self.model = model
        self.exe = exe or shutil.which("claude") or "claude"
        self.timeout_s = timeout_s
        self.totals = {"calls": 0, "input": 0, "output": 0, "cache_create": 0, "cache_read": 0,
                       "cost_usd": 0.0}

    def _args(self, system: str, schema: dict) -> list[str]:
        return [self.exe, "-p", "--model", self.model, "--output-format", "json",
                "--json-schema", json.dumps(schema, separators=(",", ":")),
                "--system-prompt", system or "Reply with JSON only.",
                "--tools", "", "--disable-slash-commands", "--strict-mcp-config",
                "--setting-sources", "", "--no-session-persistence"]

    def __call__(self, messages: list[dict], schema: dict, *, timeout_s: float | None = None,
                 **_ignored) -> JsonResult:
        # max_tokens, base_url and the Ollama model name mean nothing to the CLI.
        started = time.monotonic()
        system, prompt = transcript(messages)

        def done(data, error, raw=""):
            return JsonResult(data, error, raw, 1, int((time.monotonic() - started) * 1000),
                              f"claude-cli:{self.model}")

        with tempfile.TemporaryDirectory(prefix="study-cli-", ignore_cleanup_errors=True) as cwd:
            try:
                proc = subprocess.run(self._args(system, schema), input=prompt, capture_output=True,
                                      text=True, encoding="utf-8", cwd=cwd, env=clean_env(),
                                      timeout=timeout_s or self.timeout_s)
            except FileNotFoundError:
                return done(None, "The claude CLI isn't installed or isn't on PATH.")
            except subprocess.TimeoutExpired:
                return done(None, "The claude CLI didn't answer in time.")
        if proc.returncode != 0:
            return done(None, f"The claude CLI failed ({proc.returncode}): {(proc.stderr or proc.stdout)[:300]}")
        try:
            out = json.loads(proc.stdout)
        except json.JSONDecodeError:
            return done(None, "The claude CLI's output wasn't JSON.", proc.stdout[:500])
        self._count(out)
        if out.get("is_error"):
            return done(None, f"The claude CLI reported an error: {str(out.get('result'))[:300]}")
        data = out.get("structured_output")
        raw = json.dumps(data) if data is not None else str(out.get("result") or "")
        if data is None:
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                return done(None, "The claude CLI's answer wasn't valid JSON.", raw[:500])
        if not isinstance(data, dict):
            return done(None, "The claude CLI's answer wasn't a JSON object.", raw[:500])
        return done(data, None, raw)

    def _count(self, out: dict) -> None:
        u = out.get("usage") or {}
        t = self.totals
        t["calls"] += 1
        t["input"] += int(u.get("input_tokens") or 0)
        t["output"] += int(u.get("output_tokens") or 0)
        t["cache_create"] += int(u.get("cache_creation_input_tokens") or 0)
        t["cache_read"] += int(u.get("cache_read_input_tokens") or 0)
        t["cost_usd"] += float(out.get("total_cost_usd") or 0.0)


def main(argv: list[str] | None = None) -> int:
    """One real call, to see what a call costs and which model answered."""
    import argparse
    ap = argparse.ArgumentParser(description=main.__doc__)
    ap.add_argument("--model", default="sonnet")
    args = ap.parse_args(argv)
    schema = {"type": "object", "properties": {"say": {"type": "string"}}, "required": ["say"]}
    model = CliModel(args.model)
    res = model([{"role": "system", "content": "You write one short caption."},
                 {"role": "user", "content": "Caption: a stack pops its newest value."}], schema)
    print("ok" if res.ok else f"error: {res.error}", res.data, f"{res.duration_ms} ms", res.model)
    print(json.dumps(model.totals))
    return 0 if res.ok else 1


if __name__ == "__main__":
    sys.exit(main())
