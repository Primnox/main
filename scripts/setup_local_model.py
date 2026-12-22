"""Run Primnox on Gemma 4 E2B through Ollama.

  python scripts/setup_local_model.py                    # pull gemma4:e2b, point Primnox at it
  python scripts/setup_local_model.py --configure-only   # model already in Ollama: just point Primnox at it
  python scripts/setup_local_model.py --keep-thinking    # leave Gemma's thinking on

Steps, each skipped if already done:
  1. `ollama pull gemma4:e2b` (Ollama must be running).
  2. Point Primnox at it, through the running app's own API (so an encrypted vault is no obstacle):
     the "Ollama (local)" profile's model, that profile made active, and thinking off (models.ollama_think=1,
     same accuracy and 1.6x faster on E2B: research/e2b README §21).

The weight-edited `gemma4-e2b-w2w3` (--with-edits) and the study behind it
(research/e2b) are on the branch shelved/repo-comb-2026-12-05: with a good
prompt the edits traded one thing for another (§25), so plain gemma4:e2b is it.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

import primnox_key  # noqa: F401,E402  - sends the app's key to it

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "gemma4:e2b"


def have(model: str) -> bool:
    out = subprocess.run(["ollama", "list"], capture_output=True, text=True).stdout
    names = {line.split()[0] for line in out.splitlines()[1:] if line.strip()}
    return model in names or f"{model}:latest" in names


def call(api: str, method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(f"{api}{path}", method=method,
                                 data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode() or "{}")


def configure(api: str, model: str, think_off: bool) -> dict:
    """Point the app's Ollama profile at `model`, make it active, set thinking. Returns what is now set."""
    profiles = call(api, "GET", "/models").get("profiles", [])
    profile = next((p for p in profiles if p.get("kind") == "ollama"), None)
    if profile is None:
        sys.exit("Primnox has no Ollama profile. Add 'Ollama (local)' in Settings > Models, then run this again.")
    name = urllib.parse.quote(profile["name"], safe="")
    call(api, "POST", f"/models/{name}/model", {"model": model})
    call(api, "POST", f"/models/{name}/activate")
    if think_off:
        result = call(api, "PATCH", "/tunables", {"tunables": {"models.ollama_think": 1}})
        if result.get("rejected"):
            sys.exit(f"Primnox refused the thinking setting: {result['rejected']} (is this an older build?)")
    now = call(api, "GET", "/models")
    active = next((p for p in now.get("profiles", []) if p.get("name") == profile["name"]), {})
    return {"profile": profile["name"], "model": active.get("model"), "active": now.get("active"),
            "thinking": "off" if think_off else "model default"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--configure-only", action="store_true", help="skip pull and build; the model must exist")
    ap.add_argument("--keep-thinking", action="store_true", help="leave the model's own thinking default")
    ap.add_argument("--api", default=os.getenv("PRIMNOX2_API", "http://127.0.0.1:4109"),
                    help="the running Primnox backend (default %(default)s)")
    a = ap.parse_args()

    try:
        subprocess.run(["ollama", "--version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        sys.exit("Ollama is not installed or not on PATH: https://ollama.com/download")
    model = BASE
    if not a.configure_only and not have(BASE):
        print(f"pulling {BASE} ...", flush=True)
        subprocess.run(["ollama", "pull", BASE], check=True)
    if not have(model):
        sys.exit(f"{model} is not in Ollama. Run without --configure-only to pull it.")

    try:
        print(json.dumps(configure(a.api, model, think_off=not a.keep_thinking)))
    except urllib.error.URLError as exc:
        sys.exit(f"{model} is ready in Ollama, but Primnox is not answering at {a.api} ({exc.reason}).\n"
                 f"Start Primnox, then run: python scripts/setup_local_model.py --configure-only")
    print(f"Primnox now uses {model} through Ollama.")


if __name__ == "__main__":
    main()
