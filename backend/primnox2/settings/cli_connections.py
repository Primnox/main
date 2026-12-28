"""The subscription CLI Primnox can connect, and what state it is in.

Codex keeps its own login on this machine. Primnox never stores a vendor
credential; it only asks the CLI whether it is signed in, and shows the answer
as one state:

  not_installed  -> the card offers the install command
  needs_sign_in  -> the card offers to open the CLI's login
  ready          -> the card offers Use
  problem        -> the card says why, in words

Claude Code and Antigravity were here too until 2026-12-26. Each was run with its
own tools off, as a plain model behind Primnox's requests, and that is what their
makers rule out: Anthropic does not let another app route requests through a
Claude plan (code.claude.com/docs/en/legal-and-compliance), Google does not let
Antigravity be "a raw model proxy" (antigravity.google/terms). Running either as
itself, with Primnox round it, is another matter: coding/antigravity.py does that.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from ..child_env import child_env

log = logging.getLogger("primnox2.cli_connections")

# A status call that takes longer than this is a CLI that is hung, not slow.
STATUS_TIMEOUT_S = 20.0

CLIS = [
    {
        "id": "codex",
        "name": "Codex",
        "vendor": "ChatGPT",
        "exe": "codex",
        "install_command": "npm i -g @openai/codex",
        "sign_in_command": "codex login",
    },
]


def _run(argv: list[str], **kwargs):
    return subprocess.run(
        argv, capture_output=True, text=True, timeout=STATUS_TIMEOUT_S, env=child_env(), **kwargs
    )


def find(cli: dict) -> str | None:
    return shutil.which(cli["exe"])


def _version(exe: str) -> str | None:
    try:
        out = _run([exe, "--version"]).stdout.strip()
    except (OSError, subprocess.SubprocessError, TimeoutError):
        return None
    return out.split()[0] if out else None


def _signed_in(exe: str) -> bool:
    """Raises on a CLI that cannot be asked."""
    return _run([exe, "login", "status"]).returncode == 0


def detect(cli: dict) -> dict:
    base = {
        "id": cli["id"], "name": cli["name"], "vendor": cli["vendor"],
        "install_command": cli["install_command"], "sign_in_command": cli["sign_in_command"],
        "version": None, "problem": None, "profile": profile_for(cli["id"])["name"],
    }
    exe = find(cli)
    if not exe:
        return {**base, "state": "not_installed"}
    base["version"] = _version(exe)
    try:
        signed_in = _signed_in(exe)
    except (TimeoutError, subprocess.TimeoutExpired):
        return {**base, "state": "problem",
                "problem": {"kind": "timeout", "message": f"{cli['name']} didn't answer. Try again."}}
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("%s status failed: %s", cli["id"], exc)
        return {**base, "state": "problem",
                "problem": {"kind": "unknown", "message": f"{cli['name']} couldn't be started."}}
    return {**base, "state": "ready" if signed_in else "needs_sign_in"}


def _chosen_model(profile_name: str) -> str:
    from . import models as store
    try:
        row = next((p for p in store.profiles() if p["name"] == profile_name), {})
    except Exception as exc:
        log.warning("could not read profile %s: %s", profile_name, exc)
        return ""
    return row.get("model", "")


def list_models(cli_id: str) -> list[str]:
    """What the model dropdown offers."""
    return list(_DEFAULT_MODELS[cli_id])


def _active_profile() -> str | None:
    from . import models as store
    try:
        return store.active_name()
    except Exception as exc:  # settings store unavailable: show states without "in use"
        log.warning("could not read the active model profile: %s", exc)
        return None


def detect_all() -> list[dict]:
    active = _active_profile()
    found = [detect(cli) for cli in CLIS]
    for entry in found:
        if entry["state"] == "ready" and active and active == profile_for(entry["id"])["name"]:
            entry["state"] = "in_use"
            entry["models"] = list_models(entry["id"])
            entry["model"] = _chosen_model(active) or profile_for(entry["id"])["model"]
    return found


# ── Running a CLI as a model ─────────────────────────────────────────────────
class CliError(Exception):
    """A CLI turn that failed, with the kind a person can act on."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind, self.message = kind, message


# Checked in order: a billing message often also says "limit", and a signed-out
# one often says "error", so the narrowest wording goes first.
_FAILURE_KINDS = [
    ("not_eligible", ("not eligible", "eligibility check")),
    ("billing", ("past due", "payment", "billing")),
    ("signed_out", ("not logged in", "please run /login", "run /login", "authentication required",
                    "not authenticated", "invalid api key", "sign in")),
    ("usage_limit", ("usage limit", "rate limit", "limit reached", "quota", "429", "resets")),
    ("cli_too_old", ("unknown option", "unknown flag", "unrecognized", "unexpected argument")),
]


def classify_failure(name: str, text: str) -> tuple[str, str]:
    low = (text or "").lower()
    for kind, needles in _FAILURE_KINDS:
        if any(n in low for n in needles):
            return kind, {
                "billing": f"{name} says there is a payment problem on your account. Fix it with the vendor, then try again.",
                "signed_out": f"{name} is not signed in. Sign in from Settings → Models.",
                "usage_limit": f"{name} says you have hit your usage limit. Try again later, or use another model.",
                "not_eligible": f"{name} will not serve this account right now. Verify the account in your browser, or sign in with another personal account.",
                "cli_too_old": f"{name} did not understand a command. Update it, then try again.",
            }[kind]
    return "unknown", f"{name} failed: {(text or 'no details').strip()[:300]}"


_NAMES = {c["id"]: c["name"] for c in CLIS}


def build_argv(cli_id: str, exe: str, model: str) -> list[str]:
    """The command for one headless turn. The prompt always goes on stdin: a
    Windows command line stops at 32K and Primnox's prompts run well past it."""
    if cli_id == "codex":
        argv = [exe, "exec", "-", "--json", "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral"]
        return argv + (["-m", model] if model and model != DEFAULT_MODEL else [])
    raise ValueError(f"Primnox doesn't know a command-line tool called \"{cli_id}\".")


def stdin_for(system: str, prompt: str) -> str:
    """What goes on stdin: Codex has no system-prompt flag, so the instructions
    stand at the top of the prompt."""
    return f"{system}\n\n{prompt}" if system else prompt


def _lines(out: str) -> list[dict]:
    found = []
    for line in (out or "").splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                found.append(obj)
    return found


def parse_output(cli_id: str, out: str) -> str:
    """The reply text from what the CLI printed. Raises CliError on a failure."""
    name = _NAMES.get(cli_id, cli_id)
    events = _lines(out)
    if not events:
        raise CliError(*classify_failure(name, out))
    for e in events:
        if e.get("type") in ("turn.failed", "error"):
            err = e.get("error")
            text = err.get("message") if isinstance(err, dict) else (err or e.get("message"))
            raise CliError(*classify_failure(name, str(text or "")))
    replies = [e["item"]["text"] for e in events
               if e.get("type") == "item.completed" and isinstance(e.get("item"), dict)
               and e["item"].get("type") == "agent_message" and e["item"].get("text")]
    if not replies:
        raise CliError("unknown", f"{name} finished without a reply.")
    return replies[-1]


# ── Use: the bridge, the profile, the test message ───────────────────────────
BRIDGE_PORT = int(os.environ.get("CLAUDE_BRIDGE_PORT", "4119"))
BRIDGE_START_WAIT_S = 15.0
# A CLI starts a process per reply, so the first answer is slow on purpose.
TEST_MESSAGE_TIMEOUT_S = 180.0
_BRIDGE_SCRIPT = Path(__file__).resolve().parents[2] / "cli_bridge.py"
# The bridge goes when the Primnox that started it does. It used to outlive it: an old one went on answering after an
# update, and in the installed app it would hold on to the very files an update replaces.
OWNER_ENV = "PRIMNOX2_BRIDGE_FOR"


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bridge_code() -> str:
    """Which copy of the bridge this is: when its file was last changed. In the installed app there is no such file, and
    the program it is a part of stands for it."""
    return str((Path(sys.executable) if _frozen() else _BRIDGE_SCRIPT).stat().st_mtime_ns)


def _bridge_argv() -> "list[str] | None":
    """The command that starts one, or None when this copy of Primnox has none. The installed app has no Python to run a
    script with: `sys.executable` is the app, which is its own bridge when asked (pyinstaller_entry.py)."""
    if _frozen():
        return [sys.executable, "--bridge"]
    return [sys.executable, str(_BRIDGE_SCRIPT)] if _BRIDGE_SCRIPT.is_file() else None

_PROFILE_NAMES = {"codex": "Codex"}
# "default" = no model flag, the CLI uses the one the account is set to. It is a
# name, not an empty string, because the gateway reads an empty model as "no provider".
DEFAULT_MODEL = "default"
_DEFAULT_MODELS = {"codex": [DEFAULT_MODEL]}


KEY_FILE = "bridge-key"


def bridge_key() -> str:
    """What a request to the bridge must carry. Made once and kept in a file only this person can read.

    The bridge listens on loopback, where every program and every web page a browser has open can reach it. Until
    2026-12-27 it asked for nothing: a page could spend the person's plan, or tell the bridge to stop. A file, and not
    a key for each launch, because the bridge outlives Primnox and the next Primnox has to be able to talk to it.
    """
    path = Path(os.getenv("PRIMNOX2_HOME") or Path.home() / "Documents" / "Primnox2") / KEY_FILE
    for _ in range(3):
        try:
            if key := path.read_text(encoding="ascii").strip():
                return key
            path.unlink()                           # cut off while it was written
        except (OSError, ValueError):
            pass
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            # O_EXCL: Primnox and the bridge may both be the first to ask, and must end with the same one.
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="ascii") as fh:
                fh.write(secrets.token_urlsafe(32))
        except FileExistsError:
            time.sleep(0.05)
        except OSError as exc:
            log.warning("the bridge's key could not be kept (%s)", type(exc).__name__)
            break
    # Never "": a bridge that compared with nothing would let everyone in. This one only lets nobody in.
    return secrets.token_urlsafe(32)


def key_for(base_url: str | None) -> str:
    """The bridge's key when that is where a request goes, else "": it is sent nowhere else."""
    try:
        at = urllib.parse.urlsplit(str(base_url or ""))
        ours = at.scheme == "http" and at.port == BRIDGE_PORT and at.hostname in ("127.0.0.1", "localhost", "::1")
    except ValueError:
        return ""
    return bridge_key() if ours and at.path.strip("/").split("/")[0] in _PROFILE_NAMES else ""


def _bridge_headers() -> dict[str, str]:
    return {"Content-Type": "application/json", "Authorization": f"Bearer {bridge_key()}"}


def _bridge_base() -> str:
    return f"http://127.0.0.1:{BRIDGE_PORT}"


def profile_for(cli_id: str) -> dict:
    if cli_id not in _PROFILE_NAMES:
        raise ValueError(f"Primnox doesn't know a command-line tool called \"{cli_id}\".")
    models = _DEFAULT_MODELS[cli_id]
    return {
        "name": _PROFILE_NAMES[cli_id], "base_url": _bridge_base() + f"/{cli_id}/v1", "api_type": "openai",
        # Gateway, not local: the text leaves this machine, so the Privacy Mirror applies.
        "kind": "gateway", "model": models[0] if models else "", "models": models,
    }


def bridge_healthy() -> bool:
    try:
        with urllib.request.urlopen(_bridge_base() + "/health", timeout=1.5) as r:
            return r.status == 200
    except (OSError, urllib.error.URLError):
        return False


def _bridge_code() -> str | None:
    """Which copy of the bridge's code is answering, and for which Primnox where it says so, or None."""
    try:
        with urllib.request.urlopen(_bridge_base() + "/health", timeout=1.5) as r:
            said = json.loads(r.read())
    except (OSError, urllib.error.URLError, ValueError):
        return None
    # Asked at every launch, so another program on this port must not be taken for the bridge and told to quit.
    if not isinstance(said, dict) or not said.get("code") or "clis" not in said:
        return None
    # One that goes with another Primnox is about to go, and the first message after a restart would go with it.
    return str(said["code"]) if said.get("for") in (None, os.getpid()) else f"{said['code']} for {said['for']}"


def _retire_stale_bridge() -> None:
    """A bridge answering with older code, or for a Primnox that has gone, is asked to quit, and waited for.
    A bridge too old to know /quit is left running."""
    running = _bridge_code()
    try:
        current = bridge_code()
    except OSError:
        return
    if running is None or running == current:
        return
    req = urllib.request.Request(_bridge_base() + "/quit", data=b"{}", headers=_bridge_headers())
    try:
        urllib.request.urlopen(req, timeout=3).close()
    except (OSError, urllib.error.URLError) as exc:
        log.info("the running bridge could not be asked to make way: %s", exc)
        return
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and bridge_healthy():
        time.sleep(0.2)


def ensure_bridge() -> bool:
    """Start the bridge if it is not answering. True once it is."""
    _retire_stale_bridge()
    if bridge_healthy():
        return True
    argv = _bridge_argv()
    if argv is None:
        return False
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    started = subprocess.Popen(
        argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
        env=child_env(CLAUDE_BRIDGE_PORT=str(BRIDGE_PORT), **{OWNER_ENV: str(os.getpid())}),
    )
    deadline = time.monotonic() + BRIDGE_START_WAIT_S
    while time.monotonic() < deadline:
        if bridge_healthy():
            return True
        if started.poll() is not None:
            return False                            # it gave up: there is nothing to wait for
        time.sleep(0.4)
    return False


def ask_ok(cli_id: str, model: str) -> str:
    """One tiny message through the bridge. Raises CliError with the reason."""
    profile = profile_for(cli_id)
    body = json.dumps({"model": model or profile["model"] or None,
                       "messages": [{"role": "user", "content": "Reply with OK"}]}).encode()
    req = urllib.request.Request(profile["base_url"] + "/chat/completions", data=body,
                                 headers=_bridge_headers())
    name = _NAMES[cli_id]
    try:
        with urllib.request.urlopen(req, timeout=TEST_MESSAGE_TIMEOUT_S) as r:
            data = json.loads(r.read())
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read()).get("detail", "")
        except (ValueError, OSError):
            detail = ""
        raise CliError(*classify_failure(name, str(detail)))
    except (OSError, urllib.error.URLError) as exc:
        raise CliError("timeout" if "timed out" in str(exc) else "unknown", f"{name} did not answer: {exc}")
    try:
        return data["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError):
        raise CliError("unknown", f"{name} gave an answer Primnox could not read.")


def use(cli_id: str) -> dict:
    """Connect a CLI: bridge up, profile saved, one test message, then active."""
    from . import models as store
    cli = next((c for c in CLIS if c["id"] == cli_id), None)
    if cli is None:
        raise ValueError(f"Primnox doesn't know a command-line tool called \"{cli_id}\".")
    state = detect(cli)["state"]
    if state == "not_installed":
        raise CliError("not_installed", f"{cli['name']} is not installed yet.")
    if state == "needs_sign_in":
        raise CliError("signed_out", f"{cli['name']} is not signed in. Sign in first.")
    if not ensure_bridge():
        raise CliError("unknown", "Primnox couldn't start its connection to your subscription. Restart Primnox and try again. "
                                  f"If it goes on, another program may be using port {BRIDGE_PORT}.")
    ask_ok(cli_id, "")
    profile = profile_for(cli_id)
    profile["models"] = list_models(cli_id)
    store.save(profile)
    store.activate(profile["name"])
    return profile


def is_cli_profile(name: str | None) -> bool:
    return name in _PROFILE_NAMES.values()


def start_bridge_for_active(active_name: str | None) -> None:
    """At launch: if a CLI is the active model, its bridge has to be up before
    the first message, or the first chat after every restart fails."""
    if is_cli_profile(active_name):
        ensure_bridge()
    else:
        # One from before 2026-12-28 outlived its Primnox, and one from before 2026-12-26 would go on offering Claude and
        # Antigravity to whatever asked it.
        _retire_stale_bridge()


# ── Plans Primnox may not send requests through ──────────────────────────────
_CLAUDE_PLAN = ("Primnox no longer sends messages through a Claude plan, because Anthropic doesn't let other apps do that. "
                "Pick another model, or add Claude with an API key in Settings › Models.")
_ANTIGRAVITY = ("Primnox no longer sends messages through Antigravity, because Google doesn't let other apps use it as "
                "their model. It can still do the work in a Code session. Here, pick another model, or add Gemini with an API key in "
                "Settings › Models.")
# The first part of each one's old address on the bridge. "v1" is Claude's, from before there were three.
_REFUSED = {"v1": _CLAUDE_PLAN, "claude": _CLAUDE_PLAN, "agy": _ANTIGRAVITY}


def plan_refused(base_url: str | None) -> str | None:
    """Why a saved address can't be used, or None when it can. By address, not
    by name: a profile can be renamed, and an imported one brings its address."""
    try:
        at = urllib.parse.urlsplit(str(base_url or ""))
        ours = at.port == BRIDGE_PORT and at.hostname in ("127.0.0.1", "localhost", "::1")
    except ValueError:
        return None
    return _REFUSED.get(at.path.strip("/").split("/")[0].lower()) if ours else None


def disconnect(cli_id: str) -> bool:
    from . import models as store
    return store.delete(profile_for(cli_id)["name"])


def _open_terminal(command: str) -> None:
    """A visible console running one command: logins are interactive."""
    if os.name == "nt":
        subprocess.Popen(["powershell", "-NoExit", "-Command", command],
                         creationflags=subprocess.CREATE_NEW_CONSOLE, env=child_env())
    else:
        raise CliError("unknown", f"Open a terminal and run: {command}")


def _cli(cli_id: str) -> dict:
    cli = next((c for c in CLIS if c["id"] == cli_id), None)
    if cli is None:
        raise ValueError(f"Primnox doesn't know a command-line tool called \"{cli_id}\".")
    return cli


def open_sign_in(cli_id: str) -> None:
    _open_terminal(_cli(cli_id)["sign_in_command"])


def open_install(cli_id: str) -> None:
    _open_terminal(_cli(cli_id)["install_command"])
