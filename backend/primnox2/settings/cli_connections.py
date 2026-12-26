"""Which subscription CLIs can Primnox connect, and what state is each in?

Claude Code, Codex and Antigravity each keep their own login on this machine.
Primnox never stores a vendor credential; it only asks each CLI whether it is
signed in, and shows the answer as one state per CLI:

  not_installed  -> the card offers the install command
  needs_sign_in  -> the card offers to open the CLI's login
  ready          -> the card offers Use
  problem        -> the card says why, in words

Detection only. Starting a bridge and sending a turn are separate steps.
"""
from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from ..child_env import child_env

log = logging.getLogger("primnox2.cli_connections")

# A status call that takes longer than this is a CLI that is hung, not slow.
STATUS_TIMEOUT_S = 20.0

# Parent-session routing makes a CLI answer as that session instead of as the
# user's own login. Same prefixes the bridge strips.
_STRIP_PREFIXES = ("CLAUDE", "ANTHROPIC")

CLIS = [
    {
        "id": "claude",
        "name": "Claude Code",
        "vendor": "Claude",
        "exe": "claude",
        "install_command": "irm https://claude.ai/install.ps1 | iex",
        "sign_in_command": "claude auth login",
    },
    {
        "id": "codex",
        "name": "Codex",
        "vendor": "ChatGPT",
        "exe": "codex",
        "install_command": "npm i -g @openai/codex",
        "sign_in_command": "codex login",
    },
    {
        "id": "agy",
        "name": "Antigravity",
        "vendor": "Google",
        "exe": "agy",
        "install_command": "irm https://antigravity.google/cli/install.ps1 | iex",
        "sign_in_command": "agy",
    },
]


def _home() -> Path:
    return Path.home()


def _local_appdata() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or _home() / "AppData" / "Local")


def clean_env() -> dict:
    return {k: v for k, v in child_env().items() if not k.upper().startswith(_STRIP_PREFIXES)}


def _run(argv: list[str], **kwargs):
    return subprocess.run(
        argv, capture_output=True, text=True, timeout=STATUS_TIMEOUT_S, env=clean_env(), **kwargs
    )


def _exe_names(name: str) -> list[str]:
    return [f"{name}.exe", name] if os.name == "nt" else [name]


def _default_folders(cli_id: str) -> list[Path]:
    """Where an installer puts the CLI before a new terminal has it on PATH."""
    if cli_id == "claude":
        return [_home() / ".local" / "bin"]
    if cli_id == "agy":
        return [_local_appdata() / "agy" / "bin"]
    return []


def find(cli: dict) -> str | None:
    on_path = shutil.which(cli["exe"])
    if on_path:
        return on_path
    for folder in _default_folders(cli["id"]):
        for name in _exe_names(cli["exe"]):
            candidate = folder / name
            if candidate.is_file():
                return str(candidate)
    return None


def _version(exe: str) -> str | None:
    try:
        out = _run([exe, "--version"]).stdout.strip()
    except (OSError, subprocess.SubprocessError, TimeoutError):
        return None
    return out.split()[0] if out else None


def _signed_in(cli_id: str, exe: str) -> tuple[bool, dict]:
    """(signed in?, extra facts). Raises on a CLI that cannot be asked."""
    if cli_id == "claude":
        done = _run([exe, "auth", "status", "--json"])
        try:
            data = json.loads(done.stdout)
        except json.JSONDecodeError:
            return False, {}
        extra = {"plan": data["subscriptionType"]} if data.get("subscriptionType") else {}
        return bool(data.get("loggedIn")), extra
    if cli_id == "codex":
        return _run([exe, "login", "status"]).returncode == 0, {}
    # Antigravity documents no status command. Installed counts as worth trying;
    # the first test message is what finds out whether it is signed in.
    return True, {"sign_in_unverified": True}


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
        signed_in, extra = _signed_in(cli["id"], exe)
    except (TimeoutError, subprocess.TimeoutExpired):
        return {**base, "state": "problem",
                "problem": {"kind": "timeout", "message": f"{cli['name']} didn't answer. Try again."}}
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("%s status failed: %s", cli["id"], exc)
        return {**base, "state": "problem",
                "problem": {"kind": "unknown", "message": f"{cli['name']} couldn't be started."}}
    return {**base, **extra, "state": "ready" if signed_in else "needs_sign_in"}


def _chosen_model(profile_name: str) -> str:
    from . import models as store
    try:
        row = next((p for p in store.profiles() if p["name"] == profile_name), {})
    except Exception as exc:
        log.warning("could not read profile %s: %s", profile_name, exc)
        return ""
    return row.get("model", "")


def list_models(cli_id: str) -> list[str]:
    """What the model dropdown offers. Antigravity lists its own; the others have
    a fixed set. "default" is always there for the CLIs that have one."""
    base = list(_DEFAULT_MODELS[cli_id])
    if cli_id != "agy":
        return base
    exe = find(_cli("agy"))
    if not exe:
        return base
    try:
        done = _run([exe, "models"])
    except (OSError, subprocess.SubprocessError, TimeoutError):
        return base
    if done.returncode != 0:
        return base
    slugs = [line.split("	")[0].strip() for line in done.stdout.splitlines() if "	" in line]
    return base + [m for m in slugs if m and m not in base]


# ── How much of a subscription is left ──────────────────────────────────────
# Antigravity says (`agy usage --json`: a weekly and a five-hour limit per group
# of models, as the fraction left and when it refills). Nothing in Primnox asked,
# so the limits were shown nowhere and a reply that hit one was the first sign.
# Asking takes as long as agy's start-up (7 s measured), so the answer is kept
# for a while and asked off the request path.
QUOTA_TTL_S = 120.0
_quota_cache: dict[str, tuple[float, list[dict] | None]] = {}

_WINDOW_NAMES = {"weekly": "Weekly", "5h": "Five-hour", "daily": "Daily"}


def parse_agy_usage(out: str) -> list[dict]:
    """[{group, name, window, remaining, resets_at}] from `agy usage --json`."""
    try:
        data = json.loads(out)
    except (json.JSONDecodeError, TypeError):
        return []
    groups = (((data or {}).get("command") or {}).get("data") or {}).get("groups") or []
    found = []
    for g in groups if isinstance(groups, list) else []:
        for b in (g.get("buckets") or []) if isinstance(g, dict) else []:
            if not isinstance(b, dict) or not isinstance(b.get("remaining_fraction"), (int, float)):
                continue
            window = str(b.get("window") or "")
            found.append({
                "group": str(g.get("name") or ""),
                "name": _WINDOW_NAMES.get(window, str(b.get("name") or window or "Limit")),
                "window": window,
                "remaining": max(0.0, min(1.0, float(b["remaining_fraction"]))),
                "resets_at": b.get("reset_time"),
            })
    return found


_quota_refreshing: set[str] = set()


def quota(cli_id: str, *, fresh: bool = False) -> list[dict] | None:
    """What is left of this CLI's subscription, or None when it cannot say
    (only Antigravity has a command for it). An answer older than QUOTA_TTL_S is
    still given at once while a newer one is asked for in the background."""
    if cli_id != "agy":
        return None
    cached = _quota_cache.get(cli_id)
    if cached and not fresh:
        if time.monotonic() - cached[0] >= QUOTA_TTL_S and cli_id not in _quota_refreshing:
            _quota_refreshing.add(cli_id)

            def again() -> None:
                try:
                    _ask_quota(cli_id)
                finally:
                    _quota_refreshing.discard(cli_id)
            threading.Thread(target=again, name="agy-quota", daemon=True).start()
        return cached[1]
    return _ask_quota(cli_id)


def _ask_quota(cli_id: str) -> list[dict] | None:
    now = time.monotonic()
    exe = find(_cli("agy"))
    result: list[dict] | None = None
    if exe:
        try:
            done = _run([exe, "usage", "--json"])
            result = parse_agy_usage(done.stdout) if done.returncode == 0 else None
        except (OSError, subprocess.SubprocessError, TimeoutError):
            result = None
    _quota_cache[cli_id] = (now, result)
    return result


def connected_quotas() -> list[dict]:
    """[{profile, limits}] for each subscription CLI with a saved profile that
    can say what is left."""
    from . import models as store
    try:
        saved = {str(p.get("name") or "") for p in store.profiles()}
    except Exception as exc:  # settings unreadable: no quotas rather than an error
        log.warning("could not read the model profiles: %s", exc)
        return []
    out = []
    for cli_id, name in _PROFILE_NAMES.items():
        if name in saved:
            limits = quota(cli_id)
            if limits:
                out.append({"profile": name, "limits": limits})
    return out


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


def build_argv(cli_id: str, exe: str, model: str, *, system_file: str | None = None) -> list[str]:
    """The command for one headless turn. The prompt always goes on stdin: a
    Windows command line stops at 32K and Primnox's prompts run well past it."""
    if cli_id == "claude":
        argv = [exe, "-p", "--model", model, "--output-format", "json", "--tools", ""]
        if system_file:
            argv += ["--system-prompt-file", system_file]
        return argv
    if cli_id == "codex":
        argv = [exe, "exec", "-", "--json", "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral"]
        return argv + (["-m", model] if model and model != DEFAULT_MODEL else [])
    if cli_id == "agy":
        argv = [exe, "-p", "", "--output-format", "stream-json", "--input-format", "stream-json",
                "--mode", "plan", "--sandbox"]
        return argv + (["--model", model] if model and model != DEFAULT_MODEL else [])
    raise ValueError(f"Primnox doesn't know a command-line tool called \"{cli_id}\".")


# It runs in plan mode so it cannot touch the machine, and left alone that also
# makes it answer a request with a plan and "shall I proceed?".
_AGY_NO_TOOLS = ("You are a plain chat model. Do not use any tools, commands or files of your own. "
                 "Reply in text, using the tool_call format below when the instructions offer tools. "
                 "Do not write a plan for approval or ask for permission to proceed: when asked to make "
                 "something, make it in this reply.\n\n")


def stdin_for(cli_id: str, system: str, prompt: str) -> str:
    """What goes on stdin. Claude has a system-prompt flag; the others get the
    instructions at the top of the prompt."""
    if cli_id == "claude":
        return prompt
    text = f"{system}\n\n{prompt}" if system else prompt
    if cli_id == "agy":
        text = _AGY_NO_TOOLS + text
        return json.dumps({"event": "user", "message": {"content": text}}) + "\n"
    return text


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
    if cli_id == "claude":
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            raise CliError(*classify_failure(name, out))
        if data.get("is_error"):
            raise CliError(*classify_failure(name, str(data.get("result") or data.get("terminal_reason") or "")))
        return data.get("result", "")
    events = _lines(out)
    if not events:
        raise CliError(*classify_failure(name, out))
    if cli_id == "codex":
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
    for e in events:
        if e.get("event") == "result":
            res = e.get("result") if isinstance(e.get("result"), dict) else e
            if res.get("status", "SUCCESS") == "SUCCESS" and str(res.get("response") or "").strip():
                return str(res["response"])
            if res.get("status", "SUCCESS") == "SUCCESS":
                raise CliError("unknown", f"{name} finished without a reply.")
            raise CliError(*classify_failure(name, str(res.get("error") or res.get("status") or "")))
    raise CliError("unknown", f"{name} finished without a reply.")


# ── Use: the bridge, the profile, the test message ───────────────────────────
BRIDGE_PORT = int(os.environ.get("CLAUDE_BRIDGE_PORT", "4119"))
BRIDGE_START_WAIT_S = 15.0
# A CLI starts a process per reply, so the first answer is slow on purpose.
TEST_MESSAGE_TIMEOUT_S = 180.0
_BRIDGE_SCRIPT = Path(__file__).resolve().parents[2] / "claude_code_bridge.py"
# The bridge spends the person's subscription, and loopback is open to every program and, for a request it
# needn't read the answer to, every web page: one posing as another site was answered, and could shut the
# bridge down (2026-12-26). So the Primnox that starts a bridge gives it a key, and says it with each request
# (models/gateway.py `_BridgeKey`). One started by hand is given none and asks for none, as local_key.py does.
KEY_ENV = "PRIMNOX2_BRIDGE_KEY"
KEY_HEADER = "x-primnox-bridge-key"
GIVEN_KEY = os.environ.pop(KEY_ENV, "").strip()      # in the bridge itself; taken out, so the CLIs don't inherit it
BRIDGE_KEY = GIVEN_KEY or secrets.token_urlsafe(32)
# The bridge goes when the Primnox that started it does. It used to outlive it: an old one went on answering
# after an update, and in the installed app it would hold on to the very files an update replaces.
OWNER_ENV = "PRIMNOX2_BRIDGE_FOR"

# Claude keeps the profile name it already had, so a saved choice still resolves.
_PROFILE_NAMES = {"claude": "Claude Code (local)", "codex": "Codex", "agy": "Antigravity"}
# "default" = no model flag, the CLI uses the one the account is set to. It is a
# name, not an empty string, because the gateway reads an empty model as "no provider".
DEFAULT_MODEL = "default"
_DEFAULT_MODELS = {"claude": ["sonnet", "opus", "haiku"], "codex": [DEFAULT_MODEL], "agy": [DEFAULT_MODEL]}


def _bridge_base() -> str:
    return f"http://127.0.0.1:{BRIDGE_PORT}"


def profile_for(cli_id: str) -> dict:
    if cli_id not in _PROFILE_NAMES:
        raise ValueError(f"Primnox doesn't know a command-line tool called \"{cli_id}\".")
    path = "/v1" if cli_id == "claude" else f"/{cli_id}/v1"
    models = _DEFAULT_MODELS[cli_id]
    return {
        "name": _PROFILE_NAMES[cli_id], "base_url": _bridge_base() + path, "api_type": "openai",
        # Gateway, not local: the text leaves this machine, so the Privacy Mirror applies.
        "kind": "gateway", "model": models[0] if models else "", "models": models,
    }


def is_bridge(url: str) -> bool:
    return url.startswith(_bridge_base() + "/")


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bridge_code() -> str:
    """Which copy of the bridge this is: when its file was last changed. Said by a running one at /health.
    Packed, there is no such file, and the program it is a part of stands for it."""
    return str((Path(sys.executable) if _frozen() else _BRIDGE_SCRIPT).stat().st_mtime_ns)


def _bridge_argv() -> list[str] | None:
    """The command that starts one, or None when this copy of Primnox has none. The installed app has no Python to
    run a script with: `sys.executable` is the app, which is its own bridge when asked (pyinstaller_entry.py)."""
    if _frozen():
        return [sys.executable, "--bridge"]
    return [sys.executable, str(_BRIDGE_SCRIPT)] if _BRIDGE_SCRIPT.is_file() else None


def _ask_health() -> dict | None:
    """What answers on the bridge's port says of itself. {} when it isn't a bridge, None when nothing answers."""
    req = urllib.request.Request(_bridge_base() + "/health", headers={KEY_HEADER: BRIDGE_KEY})
    try:
        with urllib.request.urlopen(req, timeout=1.5) as r:
            said = json.loads(r.read())
            return said if isinstance(said, dict) and "clis" in said else {}
    except (urllib.error.HTTPError, ValueError):
        return {}
    except (OSError, urllib.error.URLError):
        return None


def bridge_healthy() -> bool:
    """One is answering, and will answer this Primnox: another's says that it isn't ours."""
    said = _ask_health()
    return bool(said) and said.get("yours") is not False


def _bridge_code() -> str | None:
    """Which copy of the bridge's code is answering, or None."""
    said = _ask_health()
    return str(said.get("code") or "") if said else None


def _bridge_request(path: str, body: dict) -> urllib.request.Request:
    return urllib.request.Request(_bridge_base() + path, data=json.dumps(body).encode(),
                                  headers={"Content-Type": "application/json", KEY_HEADER: BRIDGE_KEY})


def _retire_stale_bridge() -> None:
    """A bridge answering with older code is asked to quit, and waited for: one started by
    hand, or by a Primnox from before a bridge went with it. One too old to know /quit is left running."""
    running = _bridge_code()
    try:
        current = bridge_code()
    except OSError:
        return
    if running is None or running == current:
        return
    try:
        urllib.request.urlopen(_bridge_request("/quit", {}), timeout=3).close()
    except (OSError, urllib.error.URLError) as exc:
        log.info("the running bridge could not be asked to make way: %s", exc)
        return
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and bridge_healthy():
        time.sleep(0.2)


_started: subprocess.Popen | None = None
_starting = threading.Lock()


def ensure_bridge() -> bool:
    """Start the bridge if it is not answering. True once it is."""
    global _started
    with _starting:                             # the start at launch, and a click on Use meanwhile
        _retire_stale_bridge()
        if bridge_healthy():
            return True
        argv = _bridge_argv()
        if argv is None:
            return False
        # The last Primnox's bridge goes a moment after it, and a restart is quicker than that.
        deadline = time.monotonic() + 5
        while (_ask_health() or {}).get("yours") is False:
            if time.monotonic() > deadline:
                return False
            time.sleep(0.2)
        flags = 0
        if os.name == "nt":
            flags = subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
        _started = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags,
            env=child_env(CLAUDE_BRIDGE_PORT=str(BRIDGE_PORT),
                          **{KEY_ENV: BRIDGE_KEY, OWNER_ENV: str(os.getpid())}),
        )
        deadline = time.monotonic() + BRIDGE_START_WAIT_S
        while time.monotonic() < deadline:
            if bridge_healthy():
                return True
            if _started.poll() is not None:
                return False                    # it gave up: there is nothing to wait for
            time.sleep(0.4)
        return False


def stop_bridge() -> None:
    """The one this Primnox started, when Primnox closes. It would go by itself a moment later."""
    global _started
    ours, _started = _started, None
    if ours is None or ours.poll() is not None:
        return
    try:
        # Asked first: it has a CLI waiting to be let go of (claude_code_bridge._WarmAgy).
        urllib.request.urlopen(_bridge_request("/quit", {}), timeout=2).close()
        ours.wait(timeout=3)
    except (OSError, urllib.error.URLError, subprocess.TimeoutExpired):
        ours.terminate()


def why_no_bridge() -> str:
    """For the person, once ensure_bridge() said no."""
    said = _ask_health()
    if said is None:
        try:
            # Something that listens and doesn't speak HTTP is no answer to the question above, but is in the way.
            socket.create_connection(("127.0.0.1", BRIDGE_PORT), timeout=1).close()
            said = {}
        except OSError:
            return ("Primnox couldn't start its connection to your subscriptions. Restart Primnox and try again. If it "
                    "goes on, bridge.log in Primnox's data folder says why.")
    if said.get("yours") is False:
        return ("Another Primnox that is open on this PC is using the connection to your subscriptions. Close it, then "
                "try again.")
    return (f"Another program is using port {BRIDGE_PORT}, which Primnox needs for your subscriptions. Close it, then "
            "try again.")


def ask_ok(cli_id: str, model: str) -> str:
    """One tiny message through the bridge. Raises CliError with the reason."""
    profile = profile_for(cli_id)
    req = _bridge_request(profile["base_url"].removeprefix(_bridge_base()) + "/chat/completions",
                          {"model": model or profile["model"] or None,
                           "messages": [{"role": "user", "content": "Reply with OK"}]})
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
        raise CliError("unknown", why_no_bridge())
    ask_ok(cli_id, "")
    profile = profile_for(cli_id)
    profile["models"] = list_models(cli_id)
    store.save(profile)
    store.activate(profile["name"])
    if cli_id == "agy":
        warm_agy()
    return profile


def is_cli_profile(name: str | None) -> bool:
    return name in _PROFILE_NAMES.values()


def warm_agy(model: str = "") -> None:
    """Ask the bridge to start Antigravity before the first reply. agy spends
    6-7 s starting before it reads a prompt (claude_code_bridge._WarmAgy);
    without this the first reply after a launch always paid it."""
    req = _bridge_request("/agy/warm", {"model": model or profile_for("agy")["model"]})
    try:
        urllib.request.urlopen(req, timeout=3).close()
    except (OSError, urllib.error.URLError) as exc:  # only a speed-up: the reply starts cold instead
        log.info("could not ask the bridge to start Antigravity early: %s", exc)


def start_bridge_for_active(active_name: str | None) -> None:
    """At launch: if a CLI is the active model, its bridge has to be up before
    the first message, or the first chat after every restart fails. Its quota is
    read now too, so the usage panel has it when first opened."""
    if active_name == _PROFILE_NAMES["agy"]:
        threading.Thread(target=quota, args=("agy",), name="agy-quota", daemon=True).start()
    if is_cli_profile(active_name):
        if ensure_bridge() and active_name == _PROFILE_NAMES["agy"]:
            warm_agy(_chosen_model(active_name))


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


# ── Streaming ────────────────────────────────────────────────────────────────
def agy_text_delta(line: str) -> str | None:
    """The new text in one line of Antigravity's stream, or None."""
    line = line.strip()
    if not line.startswith("{"):
        return None
    try:
        e = json.loads(line)
    except json.JSONDecodeError:
        return None
    step = e.get("step_update") if isinstance(e, dict) else None
    if isinstance(step, dict) and step.get("step_type") == "agent_response" and step.get("text_delta"):
        return str(step["text_delta"])
    return None


class MarkupHold:
    """Lets plain text through as it arrives and holds back everything from the
    first '<' on. Primnox's tool calls arrive as text markup, so they can only
    be parsed once the reply is whole; plain replies never contain one."""

    def __init__(self) -> None:
        self.held = ""

    def feed(self, delta: str) -> str:
        if self.held:
            self.held += delta
            return ""
        cut = delta.find("<")
        if cut == -1:
            return delta
        self.held = delta[cut:]
        return delta[:cut]

    def finish(self) -> str:
        """What was held, for a reply that turned out to hold no tool call."""
        rest, self.held = self.held, ""
        return rest
