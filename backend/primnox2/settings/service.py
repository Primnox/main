"""Runtime settings.

Changing the model or the permission mode should not mean editing a dotfile and
restarting — that is the state this project spent an evening stuck in, and a
settings file you have to find is a settings file nobody finds.

Two rules shape everything here.

SECRETS DO NOT GO IN THE DATABASE. `schema.sql` says so on the settings table
and it is not decoration: primnox.db is copied for backups, opened in DB
browsers, and attached to bug reports. The API key is written to `v2/.env`,
which is gitignored, and is never returned by any read — only whether one is
present. A settings screen that shows you your own key is a settings screen
that shows it to whoever is behind you.

ENVIRONMENT VARIABLES STILL WIN. `gateway.active_provider()` reads os.environ,
and a real environment variable set on the command line must keep beating a
stored value — otherwise a saved setting silently overrides the thing an
operator did deliberately, and there is no way to tell. Stored settings are
applied by exporting them into the environment at boot, BEFORE the process
reads anything, and only where the variable is not already set.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from ..storage import db

now_ms = lambda: int(time.time() * 1000)

# Where a non-secret setting lands in the environment. Only keys in this map are
# settable: an open key/value store reachable over HTTP is a way to set
# arbitrary environment variables on the host, which is a much larger thing than
# a settings screen.
ENV_KEYS = {
    "provider.base_url": "PRIMNOX_BASE_URL",
    "provider.api_type": "PRIMNOX_API_TYPE",
    "provider.model": "PRIMNOX_MODEL",
    "provider.force_echo": "PRIMNOX_PROVIDER",
    "sandbox.auto_approve": "PRIMNOX2_AUTO_APPROVE",
    "diagnostics.trace": "PRIMNOX2_TRACE",
    "privacy.mirror_enabled": "PRIMNOX2_PRIVACY_MIRROR",
    # Whether an incognito reply is added to the day's totals (account/reply_stats.py). On unless they say no.
    "privacy.count_incognito": "PRIMNOX2_COUNT_INCOGNITO",
    "model.thinking_enabled": "PRIMNOX2_THINKING",
    "assets.version_retention": "PRIMNOX2_ASSET_VERSION_RETENTION",
    "chat.effort": "PRIMNOX2_CHAT_EFFORT",
    # The person's instructions for every chat; read from the store by
    # context/service.py, not from the environment.
    "chat.instructions": "PRIMNOX2_CHAT_INSTRUCTIONS",
    # The person's own "/" commands, as a JSON list of {name, text}. The
    # composer reads them; nothing in the engine does.
    "chat.commands": "PRIMNOX2_CHAT_COMMANDS",
    # How the cards in a reply are dressed; context/cards.py tells the model.
    "chat.cards": "PRIMNOX2_CHAT_CARDS",
    "look.style": "PRIMNOX2_LOOK_STYLE",
    # What Primnox calls the person: on Home, and in a chat (context/service.py).
    "person.name": "PRIMNOX2_PERSON_NAME",
    # The first screens have been gone through or skipped (frontend app/setup).
    "setup.done": "PRIMNOX2_SETUP_DONE",
}
INSTRUCTIONS_MAX = 4000
NAME_MAX = 40
# Under Windows' 32,767 characters for one environment variable.
COMMANDS_MAX = 20_000


def _commands_problem(text: str) -> str | None:
    """Why a stored command list can't be kept, or None."""
    if len(text) > COMMANDS_MAX:
        return "your commands are too long to keep together; shorten or remove one"
    if not text:
        return None
    try:
        rows = json.loads(text)
    except ValueError:
        return "the commands could not be read"
    if not isinstance(rows, list) or not all(
            isinstance(r, dict) and isinstance(r.get("name"), str) and isinstance(r.get("text"), str)
            for r in rows):
        return "each command needs a name and its text"
    return None

# Values a setting is allowed to take, where the set is closed. Free text would
# let a typo ("saf") silently become "prompt for everything", which looks like
# the app is broken rather than like a typo.
ALLOWED = {
    "provider.api_type": {"anthropic", "openai"},
    "sandbox.auto_approve": {"all", "safe", "off"},
    # Off unless somebody asks for it (mirror_on below).
    "privacy.mirror_enabled": {"on", "off"},
    "privacy.count_incognito": {"on", "off"},
    # Off by default: enabling this changes the
    # request itself (Anthropic's `thinking` parameter), not just what happens
    # to it afterward, and a model that does not support it answers with a 400
    # rather than ignoring the field. There is no safe universal default here —
    # only the user knows whether the model they picked actually supports it.
    "model.thinking_enabled": {"on", "off"},
    # On by default: a local profile with no Ollama
    # running fails every turn. Primnox only ever starts one when nothing is
    # listening, and never stops an Ollama it did not start (ollama_server).
    "provider.ollama_autostart": {"on", "off"},
    # "keep" retains superseded files so a regeneration can be undone;
    # "history" keeps the record of what changed but treats the old bytes as
    # disposable. Defaults to "keep" in versions.retention() — losing the
    # ability to undo on a silent default is the same class of data loss this
    # feature exists to fix, so the safe default is the one that costs disk.
    "assets.version_retention": {"keep", "history"},
    # How hard the model thinks about a chat reply. Code sessions keep their own.
    "chat.effort": {"auto", "low", "medium", "high"},
    "chat.cards": {"calm", "loud", "surprise", "off"},
    "look.style": {"flat", "poured", "liquid"},
    "setup.done": {"yes", "no"},
}

SECRET_KEYS = {"provider.api_key"}

# In dev, v2/.env. In a frozen build there is no dev tree to be relative to —
# __file__ resolves inside PyInstaller's per-launch extraction temp dir, which
# is both wrong (nothing three parents up from there) and wiped on every
# restart, which matters here specifically because set_api_key() WRITES this
# file — losing it on the next launch would mean the key silently vanishes.
# Next to the installed executable instead, mirroring models/gateway.py's
# _load_env_file() and privacy/mirror.py's _resolve_model_source().
ENV_FILE = (Path(sys.executable).resolve().parent / ".env" if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[3] / ".env")


# ── Store ────────────────────────────────────────────────────────────────────
def all_settings() -> dict:
    rows = db.connect().execute("SELECT key, value FROM settings")
    out: dict = {}
    for r in rows:
        try:
            out[r["key"]] = json.loads(r["value"])
        except Exception:
            out[r["key"]] = r["value"]
    return out


def get(key: str, default=None):
    """A setting as it is in force. Its environment variable counts, given or written by
    `apply_to_environment`: read from the store alone, PRIMNOX2_PRIVACY_MIRROR=off changed nothing."""
    return os.environ.get(ENV_KEYS.get(key, "")) or all_settings().get(key, default)


def mirror_on() -> bool:
    """Whether the Privacy Mirror covers personal details before a request goes to a hosted model.

    Off until somebody asks for it, by the owner's decision of 2026-12-30: it keeps every picture on the PC, so with it on
    nobody's hosted model could look at a photo, a chart or a scan. Who ticked it in Setup has asked. Who had Primnox before,
    when it was on by itself, keeps it on (storage/db.py _m019): nobody loses it without having said so."""
    if said := get("privacy.mirror_enabled"):
        return said == "on"
    from ..models import parts
    return parts.asked_for("mirror")


def set_many(values: dict) -> dict:
    """Store non-secret settings and apply them to the live process.

    Applied immediately as well as stored, because `active_provider()` reads the
    environment on every call — so a model change takes effect on the next turn
    rather than on the next restart.
    """
    stored, rejected = {}, {}
    for key, value in values.items():
        if key in SECRET_KEYS:
            rejected[key] = "secrets are not stored in the database"
            continue
        if key not in ENV_KEYS:
            rejected[key] = "unknown setting"
            continue
        text = "" if value is None else str(value).strip()
        if key == "chat.instructions" and len(text) > INSTRUCTIONS_MAX:
            rejected[key] = f"keep instructions under {INSTRUCTIONS_MAX:,} characters"
            continue
        if key == "person.name":
            text = " ".join(text.split())               # one line: it stands in the prompt
            if len(text) > NAME_MAX:
                rejected[key] = f"keep the name under {NAME_MAX} letters"
                continue
        if key == "chat.commands" and (problem := _commands_problem(text)):
            rejected[key] = problem
            continue
        allowed = ALLOWED.get(key)
        if allowed and text and text not in allowed:
            rejected[key] = f"must be one of {sorted(allowed)}"
            continue
        stored[key] = text

    if "provider.base_url" in stored:
        _key_stays_home(stored["provider.base_url"])

    if stored:
        ts = now_ms()
        with db.tx() as c:
            for key, text in stored.items():
                c.execute(
                    "INSERT INTO settings (key,value,updated_at) VALUES (?,?,?)"
                    " ON CONFLICT(key) DO UPDATE SET value=excluded.value,"
                    "                                updated_at=excluded.updated_at",
                    (key, json.dumps(text), ts),
                )
        for key, text in stored.items():
            env = ENV_KEYS[key]
            if text:
                os.environ[env] = text
            else:
                os.environ.pop(env, None)

    return {"stored": stored, "rejected": rejected}


def apply_to_environment() -> list[str]:
    """Export stored settings into os.environ. Called once, at boot.

    Does not overwrite a variable that is already set: a real environment
    variable is something an operator did on purpose, and it must outrank a
    value saved in the UI months ago.
    """
    applied = []
    for key, value in all_settings().items():
        env = ENV_KEYS.get(key)
        if not env or not value:
            continue
        if os.environ.get(env):
            continue
        os.environ[env] = str(value)
        applied.append(env)
    return applied


# ── The key ──────────────────────────────────────────────────────────────────
def _key_stays_home(base_url: str) -> None:
    """The key was given for the address in use now. Another host gets it only if the person enters it
    again (the route saves a key sent along with the address after this). Out of .env as well, or the
    next start would pair the two."""
    from .models import same_host
    if not has_api_key() or same_host(os.getenv("PRIMNOX_BASE_URL", ""), base_url):
        return
    try:
        saved = "PRIMNOX_API_KEY=" in ENV_FILE.read_text(encoding="utf-8")
    except OSError:
        saved = False
    if saved:
        set_api_key("")
    os.environ.pop("PRIMNOX_API_KEY", None)


def has_api_key() -> bool:
    return bool(os.getenv("PRIMNOX_API_KEY", "").strip())


def set_api_key(key: str) -> bool:
    """Write the key to v2/.env and apply it to the running process.

    Written atomically — a new file alongside, then swapped in — so a crash
    mid-write cannot leave a truncated .env and an app that will not start.
    """
    key = (key or "").strip()
    lines: list[str] = []
    if ENV_FILE.exists():
        lines = [ln for ln in ENV_FILE.read_text(encoding="utf-8").splitlines()
                 if not ln.strip().startswith("PRIMNOX_API_KEY=")]
    if key:
        lines.append(f"PRIMNOX_API_KEY={key}")

    tmp = ENV_FILE.with_suffix(".env.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(ENV_FILE)

    if key:
        os.environ["PRIMNOX_API_KEY"] = key
    else:
        os.environ.pop("PRIMNOX_API_KEY", None)
    return True


# ── What the UI shows ────────────────────────────────────────────────────────
def describe() -> dict:
    """Current settings plus enough status to answer "why is it doing that".

    The key is reported as present/absent and never returned.
    """
    from ..models import gateway
    from ..sandbox import supervisor
    from ..storage import db as storage

    stored = all_settings()
    effective = {key: os.getenv(env, "") for key, env in ENV_KEYS.items()}

    try:
        _, model = gateway.active_provider()
    except Exception:
        model = "unavailable"
    # Peek, never provision: on a first run (or after a package install) the
    # provisioning is a long icacls walk, and /settings is an async route — it
    # froze every other request with it, so a new user's app sat on spinners.
    # The boot warm thread provisions; this screen reports what it knows.
    cached = supervisor.cached_backend()
    if cached is supervisor.UNKNOWN_BACKEND:
        backend = "preparing — checking the sandbox"
    else:
        backend = cached or "none — execution refused"
    try:
        from ..privacy import mirror
        privacy_model = mirror.model_status()
    except Exception:
        privacy_model = "unavailable"

    # What each setting does when nothing is stored and no variable is set, so
    # the screen can show the behaviour actually in force. Settings → Advanced
    # guessed "Ask for shell only" for an unset approval mode while the runtime
    # approved everything — the one setting that decides whether generated
    # shell code needs your OK, misreported.
    from ..tools.permissions import DEFAULT_AUTO_APPROVE
    defaults = {
        "sandbox.auto_approve": DEFAULT_AUTO_APPROVE,
        "privacy.mirror_enabled": "on" if mirror_on() else "off",
        "model.thinking_enabled": "off",
        "assets.version_retention": "keep",
        "chat.effort": "auto",
    }

    return {
        "stored": stored,
        "effective": effective,
        "defaults": defaults,
        "allowed": {k: sorted(v) for k, v in ALLOWED.items()},
        "api_key_present": has_api_key(),
        "env_file": str(ENV_FILE),
        "status": {
            "model": model,
            "sandbox": backend,
            "database": str(getattr(storage, "_db_path", "") or ""),
            "schema_version": storage.SCHEMA_VERSION,
            "privacy_model": privacy_model,
        },
    }
