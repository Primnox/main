"""Saved model profiles.

Switching between a local Ollama and a cloud endpoint meant retyping a base
URL, an API type, a model name and a key every time — so in practice nobody
switches, they edit `.env` and restart, and the key ends up commented out in a
file with the live one three lines below it.

A profile is that whole set, named and saved. Activating one applies it.

WHERE THE KEY LIVES. Not in primnox.db and not in .env — in the OS keyring
(Windows Credential Manager here), one entry per profile. That is what
`schema.sql` meant by "secrets stay in keyring / the vault", and it is the only
storage that survives a database being copied for a backup or attached to a bug
report. If no keyring backend exists the profile still saves and simply has no
key: a machine without a credential store should lose the convenience, not the
feature.

WHY ACTIVATION WRITES THE ENVIRONMENT. `gateway.active_provider()` already
resolves from os.environ, and giving it a second source to consult would mean
two code paths that can disagree about which model is live. Activation exports
the profile instead, so there remains exactly one answer to "what am I talking
to".
"""
from __future__ import annotations

import functools
import json
import os
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

from .. import paths
from ..storage import db

now_ms = lambda: int(time.time() * 1000)

PROFILES_KEY = "provider.profiles"
ACTIVE_KEY = "provider.active_profile"

KEYRING_SERVICE = "primnox2"

# Ollama, spoken to over HTTP rather than through its CLI. The binary is
# frequently not on PATH — it is not on this machine — and the daemon answers on
# a fixed port whether or not the shell can find the executable. HTTP is also
# the only way that works when Ollama runs in a container or on another host.
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_OPENAI = f"{OLLAMA_HOST}/v1"

# Long enough for a cold TLS handshake through a CDN. At 3s discovery timed out
# against a Cloudflare-fronted proxy that answers in 2.4s once connected, and
# because `_fetch` swallows failures the picker just kept showing a stale list.
# Nothing on localhost pays for this: a daemon that is down refuses the
# connection immediately rather than hanging until the timeout.
def _discovery_timeout() -> float:
    from . import tunables
    return tunables.get("models.discovery_timeout_s")


DISCOVERY_TIMEOUT_S = 10.0   # default; the live value comes from _discovery_timeout()

# A profile is a PROVIDER, not a model: one endpoint, one key, many models.
# Modelling it the other way round meant re-entering an Anthropic key to move
# from Opus to Sonnet, which is the same friction that made people edit .env.
#
# The catalogue is DATA — providers.json beside this file — not a list in
# Python. Two reasons, and the second is the one that bit:
#
#   Adding a provider should not need a rebuild. A user with a private endpoint
#   edits a JSON file; nobody should have to fork the app to reach their own
#   gateway.
#
#   Model ids go stale faster than anything else in a codebase. A hardcoded
#   ["claude-opus-4-8", "gpt-4o"] is wrong within months and wrong SILENTLY —
#   the picker offers a model the provider retired and the failure surfaces as
#   a 404 from the API. So the shipped catalogue carries no model ids at all:
#   `discover()` asks the provider what it actually offers.
#
# A user file at <data root>/providers.json overrides and extends the shipped
# one by name, so a local edit survives an app update.

CATALOGUE_FILE = Path(__file__).with_name("providers.json")


def _expand(value: str) -> str:
    """Resolve ${VAR} in a catalogue entry against the environment.

    Lets the shipped file say ${OLLAMA_HOST} rather than a literal address,
    so pointing at a remote engine is an environment variable and not an edit.
    """
    return value.replace("${OLLAMA_HOST}", OLLAMA_HOST)


def _load_catalogue_file(path: Path) -> list[dict]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    rows = data.get("providers") if isinstance(data, dict) else data
    return rows if isinstance(rows, list) else []


def catalogue() -> list[dict]:
    """Shipped providers, overridden and extended by the user's own file."""
    shipped = _load_catalogue_file(CATALOGUE_FILE)

    user_rows: list[dict] = []
    try:
        from .. import paths
        user_file = Path(paths.root()) / "providers.json"
        if user_file.exists():
            user_rows = _load_catalogue_file(user_file)
    except Exception:
        pass

    merged: dict[str, dict] = {}
    for row in [*shipped, *user_rows]:          # user last, so it wins
        name = (row.get("name") or "").strip()
        if not name:
            continue
        entry = dict(row)
        entry["name"] = name
        # Absent stays absent: an entry with `endpoint_required` has an address
        # only the person knows — the UI asks rather than guessing.
        if entry.get("base_url"):
            entry["base_url"] = _expand(str(entry["base_url"]))
        entry.setdefault("api_type", "openai")
        entry.setdefault("kind", "cloud")
        merged[name] = entry
    return list(merged.values())


# Ollama alone: it needs no key and no account, and says itself whether it is there. Every other entry needs a running
# server or a key, and a seeded row that cannot answer is a row that looks broken. Until 2026-12-28 the first one was
# OmniRoute, a gateway of somebody else's that Primnox started and sent every hosted message through.
SEEDED_IDS = ("ollama-local",)


def profile_from(entry: dict) -> dict:
    """One catalogue entry as a saved profile."""
    models = list(entry.get("fallback_models") or [])
    return {
        "name": entry["name"], "base_url": entry.get("base_url", ""),
        "api_type": entry.get("api_type", "openai"), "kind": entry.get("kind", "cloud"),
        "model": models[0] if models else "", "models": models,
    }


def _seed() -> list[dict]:
    by_id = {e.get("id"): e for e in catalogue()}
    return [profile_from(by_id[pid]) for pid in SEEDED_IDS if pid in by_id]


FIELDS = ("name", "base_url", "api_type", "model", "kind")


# ── keyring ──────────────────────────────────────────────────────────────────
def _keyring():
    """The keyring module, or None when there is nowhere to keep a secret.

    The package importing is not enough: with no OS backend (headless Linux, no
    Secret Service) keyring selects its `fail` backend, every set_password
    raises, and set_key() returned False to a caller that ignores it. describe()
    then told the UI a keychain existed while each saved key quietly vanished."""
    try:
        import keyring
        from keyring.backends import fail
        if isinstance(keyring.get_keyring(), fail.Keyring):
            return None
        return keyring
    except Exception:
        return None


def keyring_available() -> bool:
    return _keyring() is not None


def forget_secret(kr, service: str, user: str) -> bool:
    """Delete one secret from the keychain; whether it is gone.

    Each caller caught every exception as "it was never stored", which is the
    one failure that is fine. A locked or unreachable keychain was swallowed
    the same way, so a removed key or a sign-out left the secret behind while
    the app said it was gone."""
    try:
        kr.delete_password(service, user)
        return True
    except Exception as exc:
        import logging
        from keyring.errors import PasswordDeleteError
        if isinstance(exc, PasswordDeleteError):
            return True
        logging.getLogger("primnox2.secrets").warning(
            f"The keychain would not delete a saved secret ({type(exc).__name__}); it may still be there.")
        return False


def set_key(profile: str, key: str) -> bool:
    kr = _keyring()
    if kr is None:
        return False
    try:
        if key.strip():
            kr.set_password(KEYRING_SERVICE, f"profile:{profile}", key.strip())
        else:
            return forget_secret(kr, KEYRING_SERVICE, f"profile:{profile}")
        return True
    except Exception:
        return False


def get_key(profile: str) -> str:
    """Read a profile's key. Called on activation only — never by a read that
    reaches the UI, so the value has no path to a screen or a log."""
    kr = _keyring()
    if kr is None:
        return ""
    try:
        return kr.get_password(KEYRING_SERVICE, f"profile:{profile}") or ""
    except Exception:
        return ""


def has_key(profile: str) -> bool:
    return bool(get_key(profile))


# ── store ────────────────────────────────────────────────────────────────────
def _read(key: str, default):
    row = db.connect().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    if row is None:
        return default
    try:
        return json.loads(row["value"])
    except Exception:
        return default


# The profiles are one list, read and written whole. Of twelve saved at the same moment two were left.
_one_at_a_time = threading.RLock()


def _alone(change):
    @functools.wraps(change)
    def one(*args, **kwargs):
        with _one_at_a_time:
            return change(*args, **kwargs)
    return one


def _write(key: str, value) -> None:
    with db.tx() as c:
        c.execute(
            "INSERT INTO settings (key,value,updated_at) VALUES (?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value,"
            "                                updated_at=excluded.updated_at",
            (key, json.dumps(value), now_ms()),
        )


# Catalogue entries that used to ship and no longer do: each needs its own key, and somebody who has one adds it.
RETIRED_SEEDS = frozenset({"Anthropic", "OpenAI", "Groq", "OpenRouter", "Together"})

MIGRATION_KEY = "provider.catalogue_migration_v3"


def _migrate_catalogue(saved: list[dict]) -> list[dict]:
    """Bring an existing install's profile list in line with the shipped one.

    Runs ONCE, guarded by a stored flag, and drops a retired seed — but only if
    it is inert. A profile with a key saved, or one that is currently active, is
    the user's, not the catalogue's, and is never touched however it got there.
    Someone who pasted an OpenAI key keeps their OpenAI profile, and one who
    re-adds OpenAI by hand does not find it pruned.
    """
    if _read(MIGRATION_KEY, False):
        return saved

    # The keychain is asked first, which can take a while. Then, with the list as it is by now: a provider added
    # in the meantime was written over (2026-12-24).
    keyless = {row.get("name", "") for row in saved if row.get("name") in RETIRED_SEEDS and not has_key(row["name"])}
    with _one_at_a_time:
        saved = _read(PROFILES_KEY, saved)
        if _read(MIGRATION_KEY, False):
            return saved
        active = active_name()
        dropped = [row["name"] for row in saved if row.get("name") in keyless and row["name"] != active]
        kept = [row for row in saved if row.get("name") not in dropped]

        if dropped:
            import logging
            logging.getLogger("primnox2.routing").info("catalogue migration: removed %s", ", ".join(dropped))
            _write(PROFILES_KEY, kept)
        _write(MIGRATION_KEY, True)
        return kept


def profiles() -> list[dict]:
    saved = _read(PROFILES_KEY, None)
    if saved is not None:
        return _migrate_catalogue(saved)

    saved = _seed()
    # Ollama is on this machine and costs one local request, so the local
    # profile arrives with what is actually installed rather than empty or
    # — worse — with a model name someone guessed at build time.
    installed = [m["name"] for m in ollama_status()["models"]]
    if installed:
        for row in saved:
            if row.get("kind") == "ollama":
                row["models"] = installed
                row["model"] = installed[0]
    with _one_at_a_time:
        # Asking Ollama took seconds, and somebody else may have made the list by now, or added to it: whoever set up
        # their provider in the first moments found it gone (2026-12-24).
        if (meanwhile := _read(PROFILES_KEY, None)) is not None:
            return _migrate_catalogue(meanwhile)
        _write(PROFILES_KEY, saved)

        # A first run uses what Ollama has, if it has anything. Otherwise nothing is chosen, and the first screen asks.
        if installed and _read(ACTIVE_KEY, None) is None:
            _write(ACTIVE_KEY, next(row["name"] for row in saved if row.get("kind") == "ollama"))
        return saved


def active_name() -> str | None:
    return _read(ACTIVE_KEY, None)


def chain(exclude: str | None = None) -> list[dict]:
    """Profiles the gateway may fall back to, in saved order.

    Only the MEMBERSHIP question is answered here — a profile with no model
    chosen cannot serve a request, so it is not a candidate. Everything that
    decides which of these actually gets called (health, the breaker, the
    local/cloud trust boundary, whether a key exists) belongs to models/routing
    and models/gateway, which is where the one routing decision is made. This
    module knowing that a provider is unhealthy would be a second router.

    The key is deliberately NOT read here: `get_key` reaches the OS credential
    store, and paying for every profile to build a list that usually stops at
    the first entry turns a keyring round-trip into a per-turn cost.
    """
    skip = exclude or active_name()
    return [p for p in profiles()
            if p.get("name") != skip and (p.get("model") or "").strip()]


# ── discovery ────────────────────────────────────────────────────────────────
def _nothing_listening(url: str) -> bool:
    """True when `url` is on this machine and no program has that port open.

    Windows takes two seconds to refuse such a connection, and the model list
    asks Ollama every time it is read, so without Ollama every screen with a
    model picker waited those two seconds. A server that is up accepts a local
    connection in milliseconds.
    """
    import socket
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if parts.hostname not in ("localhost", "127.0.0.1", "::1"):
        return False
    try:
        socket.create_connection((parts.hostname, parts.port or 80), timeout=0.25).close()
    except OSError:
        return True
    return False


def _fetch(url: str, headers: dict | None = None) -> dict | None:
    import urllib.error
    import urllib.request

    # The same User-Agent the gateway sends, for the same measured reason:
    # Cloudflare's browser-integrity check answers Python's default
    # `Python-urllib/3.11` with HTTP 403, including on a bare GET /v1/models.
    # The gateway learned this and this path did not, so discovery against a
    # Cloudflare-fronted provider failed every time — silently, because the
    # except below turns it into "the provider offered nothing" and the picker
    # keeps whatever stale list it had.
    from ..models.gateway import USER_AGENT

    if _nothing_listening(url):
        return None
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT, **(headers or {})})
        with urllib.request.urlopen(req, timeout=_discovery_timeout()) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        # Discovery is a convenience. An endpoint that is down, unauthenticated
        # or simply does not implement a model list must leave the saved list
        # alone rather than emptying the picker.
        return None


def ollama_status() -> dict:
    """Is the local engine up, and what has it got?

    Kept separate from generic discovery because Ollama's native `/api/tags`
    returns sizes and modified times that the OpenAI-compatible `/v1/models`
    shim drops, and knowing a model is 4.7GB is the difference between "pick
    one" and "pick one that will fit".
    """
    tags = _fetch(f"{OLLAMA_HOST}/api/tags")
    if tags is None:
        return {"running": False, "host": OLLAMA_HOST, "models": []}
    models_out = []
    for m in tags.get("models", []):
        models_out.append({
            "name": m.get("name", ""),
            "size_gb": round((m.get("size") or 0) / 1_000_000_000, 1),
            "family": (m.get("details") or {}).get("family", ""),
            "parameters": (m.get("details") or {}).get("parameter_size", ""),
            "quantization": (m.get("details") or {}).get("quantization_level", ""),
        })
    return {"running": True, "host": OLLAMA_HOST,
            "models": sorted(models_out, key=lambda m: m["name"])}


FAVOURITES_KEY = "provider.favourites"
NOTES_KEY = "provider.notes"


def favourites() -> list[str]:
    return list(_read(FAVOURITES_KEY, []))


def set_favourite(name: str, pinned: bool) -> list[str]:
    """Pin a provider to the top of the catalogue.

    Stored by NAME rather than catalogue id, because a user file can rename an
    entry and a pin should follow what the person sees, not the slug.
    """
    current = [n for n in favourites() if n != name]
    if pinned:
        current.insert(0, name)
    _write(FAVOURITES_KEY, current)
    return current


def notes() -> dict:
    return dict(_read(NOTES_KEY, {}))


def set_note(name: str, text: str) -> dict:
    """A line of the user's own about a provider — which account it bills to,
    why it was added, what broke last time. The catalogue's own `hint` is the
    vendor's words; this is theirs."""
    all_notes = notes()
    if text.strip():
        all_notes[name] = text.strip()[:500]
    else:
        all_notes.pop(name, None)
    _write(NOTES_KEY, all_notes)
    return all_notes


def export_profiles() -> dict:
    """Every saved profile as portable JSON, WITHOUT keys.

    Keys are excluded rather than obfuscated. An export is a file that gets
    mailed to someone, committed by accident, or attached to a bug report, and
    the only version of it that is safe to treat carelessly is one that never
    contained a credential.
    """
    return {
        "primnox_profiles": 1,
        "exported_at": now_ms(),
        "profiles": [
            {k: p.get(k) for k in ("name", "base_url", "api_type", "kind", "model", "models")}
            for p in profiles()
        ],
        "notes": notes(),
        "favourites": favourites(),
    }


def same_host(a: str, b: str) -> bool:
    """Whether a key given for address `a` may be sent to `b`: the same host, and not from https to
    something anyone on the way can read."""
    try:
        old, new = urlsplit(a.strip()), urlsplit(b.strip())
        return ((old.hostname or "").lower() == (new.hostname or "").lower()
                and not (old.scheme.lower() == "https" and new.scheme.lower() != "https"))
    except ValueError:
        return False


def import_profiles(payload: dict) -> dict:
    """Merge an exported file back in. Additive, and never touches a key.

    A name that already exists is UPDATED in place rather than duplicated, and
    an import can never remove a profile or a credential — the worst a bad file
    can do is add rows the user then deletes.
    """
    rows = payload.get("profiles")
    if not isinstance(rows, list):
        raise ValueError("That file isn't a Primnox model export. Choose a file exported from Settings.")

    from ..models.gateway import ON_DEVICE_KINDS, is_local_url

    added, updated, skipped = [], [], []
    current = {p["name"]: p for p in profiles()}
    existing = set(current)
    for row in rows:
        if not isinstance(row, dict):
            skipped.append("(not an object)")
            continue
        name = str(row.get("name") or "").strip()
        base = str(row.get("base_url") or "").strip()
        if not name or not base:
            skipped.append(name or "(unnamed)")
            continue
        # An update keeps the profile's saved key, so it must not move that key
        # to another host: a shared file naming "OpenAI" with someone else's
        # address would otherwise send the user's OpenAI key there.
        if name in current and not same_host(base, str(current[name].get("base_url") or "")):
            skipped.append(f"{name} (points somewhere else than your saved {name}; "
                           "import it under another name)")
            continue
        fields = {k: row.get(k) for k in FIELDS if k in row}
        # "On this computer" decides whether the Privacy Mirror runs, so a file
        # cannot claim it for an address that is not this machine. Kept usable
        # without a key (an Ollama on another computer has none), but scrubbed.
        if str(fields.get("kind") or "") in ON_DEVICE_KINDS and not is_local_url(base):
            fields["kind"] = "gateway"
        save(fields | {"name": name, "models": row.get("models") or []})
        (updated if name in existing else added).append(name)

    incoming_notes = payload.get("notes")
    if isinstance(incoming_notes, dict):
        merged = notes() | {str(k): str(v)[:500] for k, v in incoming_notes.items()}
        _write(NOTES_KEY, merged)

    return {"added": added, "updated": updated, "skipped": skipped}


def discover_all() -> dict:
    """Refresh every saved profile's model list in one pass.

    Sequential, like the connection tests and for the same reason: these are
    the user's own rate-limited accounts, and a dozen simultaneous requests is
    a good way to earn a 429 that says nothing about whether the key works.
    """
    found = {}
    for profile in profiles():
        name = profile["name"]
        try:
            found[name] = discover(name)
        except Exception as exc:                                  # noqa: BLE001
            import logging
            logging.getLogger("primnox2.routing").warning(
                "discovery for %s failed: %s", name, exc)
            found[name] = []
    return found


def discover(name: str, keep: bool = False) -> list[str]:
    """Ask a provider what models it offers, and remember the answer.

    Ollama is asked natively; everything else is asked through the
    OpenAI-compatible `/v1/models`, which Anthropic and most proxies implement.
    A provider that answers nothing keeps whatever was saved.

    `keep`: only the list is wanted (the menu under a message looks for more to choose from), so the
    model in use stays, also when the provider doesn't list it.
    """
    profile = next((p for p in profiles() if p["name"] == name), None)
    if profile is None:
        raise KeyError(name)

    found: list[str] = []
    if profile.get("kind") == "ollama" or profile["base_url"].startswith(OLLAMA_HOST):
        found = [m["name"] for m in ollama_status()["models"]]
    else:
        key = get_key(name)
        headers = {}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        if profile.get("api_type") == "anthropic":
            # Anthropic wants x-api-key and its version header. Only it is sent
            # them: OpenRouter answers `anthropic-version` with a list for Claude
            # Code, every id as "anthropic/<id>[1m]", none of which a chat call
            # accepts (2026-12-18: a saved "anthropic/deepseek/…[1m]" was refused
            # with 400 on every message).
            if key:
                headers["x-api-key"] = key
            headers["anthropic-version"] = "2023-06-01"
        # Base URLs come in two shapes and the catalogue holds both: OpenAI-style
        # entries carry the version (`…/v1`), Anthropic-style ones do not. So
        # `<base>/models` is the right URL for one and wrong for the other —
        # against a proxy on an Anthropic-style URL it asked for `/models` and
        # got HTTP 305 while `/v1/models` answered 200. Try the versioned path
        # first when the base has no version of its own.
        base = profile["base_url"].rstrip("/")
        candidates = [f"{base}/models"]
        if not base.endswith("/v1"):
            candidates.insert(0, f"{base}/v1/models")

        for url in candidates:
            payload = _fetch(url, headers)
            if not isinstance(payload, dict):
                continue
            rows = payload.get("data") or payload.get("models") or []
            found = [r.get("id") or r.get("name") for r in rows if isinstance(r, dict)]
            found = [f for f in found if f]
            if found:
                break

    if found:
        # The list took a while, and the person may have gone on: removed meanwhile, the provider came back with it, and
        # an address or a model chosen meanwhile was undone (2026-12-24). So only the list is written, to what is there now.
        with _one_at_a_time:
            rows = profiles()
            now = next((p for p in rows if p["name"] == name), None)
            if now is None or now["base_url"] != profile["base_url"]:
                return sorted(set(found)) if now is None else now.get("models", [])
            now["models"] = sorted({*found, *([now["model"]] if keep and now.get("model") else [])})
            if now.get("model") not in now["models"]:
                now["model"] = now["models"][0]
            _write(PROFILES_KEY, rows)
            return now["models"]
    return profile.get("models", [])


@_alone
def use_model(name: str, model: str) -> dict:
    """Switch model within a provider, without re-entering anything.

    The common case by far — Opus to Sonnet, or 7B to 14B — and the one the
    previous shape made as expensive as changing provider entirely.
    """
    profile = next((p for p in profiles() if p["name"] == name), None)
    if profile is None:
        raise KeyError(name)
    profile["model"] = model
    if model not in profile.get("models", []):
        profile["models"] = sorted(set(profile.get("models", []) + [model]))
    # In its place: moved to the end, the menu had another order after each choice.
    _write(PROFILES_KEY, [profile if p["name"] == name else p for p in profiles()])
    if active_name() == name:
        activate(name)              # live immediately, not on next restart
    return profile


@_alone
def save(profile: dict) -> dict:
    """Create or update a profile by name. Returns the stored record.

    The key travels in the same call for convenience but is split out here and
    never written to `settings` — a caller cannot accidentally persist it by
    passing the whole form object through.

    A saved key stays with the host it was given for: an edit that moves the
    profile to another one and brings no key leaves it with none. Kept, it went
    to whatever address the edit named at the next model list, and a browser
    using this PC could make that edit though it may not export a key.
    """
    name = (profile.get("name") or "").strip()
    if not name:
        raise ValueError("Give the model a name.")

    existing = next((p for p in profiles() if p["name"] == name), {})
    record = {f: str(profile.get(f) or existing.get(f) or "").strip() for f in FIELDS}
    record["name"] = name
    if record["api_type"] not in ("anthropic", "openai"):
        record["api_type"] = "openai"
    # The model list survives an edit that does not mention it, so renaming a
    # profile or fixing a typo in its URL does not silently empty the picker.
    incoming = profile.get("models")
    record["models"] = sorted(set(incoming)) if incoming else existing.get("models", [])
    if record["model"] and record["model"] not in record["models"]:
        record["models"] = sorted(set(record["models"] + [record["model"]]))
    if not record["model"] and record["models"]:
        record["model"] = record["models"][0]

    moved = bool(existing) and not same_host(str(existing.get("base_url") or ""), record["base_url"])
    # Before the new address is saved, so there is no moment with both.
    if moved and profile.get("api_key") is None and has_key(name):
        if not set_key(name, ""):
            raise ValueError("The key saved for the old address couldn't be removed, so the address wasn't changed. "
                             "Enter the key for the new address, or remove this provider and add it again.")
        if active_name() == name:
            os.environ.pop("PRIMNOX_API_KEY", None)

    rows = profiles()
    _write(PROFILES_KEY, [record if p["name"] == name else p for p in rows] + ([] if existing else [record]))

    if profile.get("api_key") is not None:
        set_key(name, str(profile["api_key"]))
        # A provider paused for refusing the old key is asked again with the new one at
        # once: it stayed "paused for about 247s" after the key was put right.
        from ..models import health
        health.reset()
    return record


@_alone
def delete(name: str) -> bool:
    rows = profiles()
    remaining = [p for p in rows if p["name"] != name]
    if len(remaining) == len(rows):
        return False
    _write(PROFILES_KEY, remaining)
    set_key(name, "")                       # forget the credential too
    if active_name() == name:
        _write(ACTIVE_KEY, None)
    return True


def activate(name: str) -> dict:
    """Make a profile live, immediately and for the next boot.

    Applied to os.environ rather than handed to the gateway, so there is one
    resolution path and "what model am I on" has one answer.
    """
    profile = next((p for p in profiles() if p["name"] == name), None)
    if profile is None:
        raise KeyError(name)

    os.environ["PRIMNOX_BASE_URL"] = profile["base_url"]
    os.environ["PRIMNOX_API_TYPE"] = profile["api_type"]
    os.environ["PRIMNOX_MODEL"] = profile["model"]
    # The URL cannot say whether a port on 127.0.0.1 is a model on this machine
    # or a gateway to somebody else's. `kind` can, and the gate reads it to decide
    # whether the Privacy Mirror applies — so it travels with the rest.
    os.environ["PRIMNOX_PROVIDER_KIND"] = profile.get("kind", "")
    # How long one reply may take, when the catalogue says this provider is
    # slower than the cloud default (the Codex bridge answers only when
    # the CLI has finished the whole reply). Read from the catalogue, not the
    # saved profile, so a profile saved before the field existed still gets it.
    entry = next((e for e in catalogue()
                  if e.get("name") == profile["name"] or e.get("base_url") == profile["base_url"]), {})
    if entry.get("reply_timeout_s"):
        os.environ["PRIMNOX_REPLY_TIMEOUT_S"] = str(entry["reply_timeout_s"])
    else:
        os.environ.pop("PRIMNOX_REPLY_TIMEOUT_S", None)
    key = get_key(name)
    if key:
        os.environ["PRIMNOX_API_KEY"] = key
    else:
        # Cleared, not left behind: a stale key from the previous profile would
        # be sent to the new endpoint, which is both wrong and a credential
        # leak to a host the user did not choose to send it to.
        os.environ.pop("PRIMNOX_API_KEY", None)

    _write(ACTIVE_KEY, name)
    return profile


# Read as this file loads: later the same variables are written by the settings and the profiles.
_GIVEN = bool(os.getenv("PRIMNOX_BASE_URL", "").strip() and os.getenv("PRIMNOX_MODEL", "").strip())


def apply_active() -> str | None:
    """Re-apply the active profile at boot. Returns its name, or None."""
    if _GIVEN:
        # Someone started this engine with a model of their own (documentation: environment.md). It
        # held on the first start only: from the second, the saved profile replaced it.
        return None
    profiles()                  # the first start makes the list, and may choose what Ollama has
    name = active_name()
    if not name:
        return None
    try:
        activate(name)
        return name
    except KeyError:
        return None


# The name Primnox saved OmniRoute under, until it was taken out on 2026-12-28.
_OMNIROUTE = "OmniRoute"
_OMNIROUTE_GONE = ("Primnox no longer uses OmniRoute, so nothing was sent. Pick another model, or add the service you use with its "
                   "API key, in Settings › Models.")


def refused(base_url: str | None) -> str | None:
    """Why nothing is sent to a saved address any more, or None when it is fine: a plan its maker doesn't allow
    (cli_connections.py), or the OmniRoute profile Primnox made itself."""
    from .cli_connections import plan_refused
    if why := plan_refused(base_url):
        return why
    at = str(base_url or "").rstrip("/")
    ours = at and any(p.get("name") == _OMNIROUTE and str(p.get("base_url") or "").rstrip("/") == at for p in _read(PROFILES_KEY, None) or [])
    return _OMNIROUTE_GONE if ours else None


@_alone
def drop_refused_plans() -> list[str]:
    """Take saved profiles Primnox may not use any more out of the list, at launch. Returns their names.

    The one in use stays until the person picks another: gone, their next message would be answered by the echo
    provider, or by a model they never chose, and nothing would say why. The gateway sends it nothing, and says so.
    """
    active = active_name()
    gone = [p["name"] for p in profiles() if p["name"] != active and refused(p.get("base_url"))]
    if gone:
        _write(PROFILES_KEY, [p for p in profiles() if p["name"] not in gone])
    return gone


def describe() -> dict:
    """The profile list for the UI. Keys are reported as present, never returned."""
    active, ollama = active_name(), ollama_status()
    # What Ollama has now, not what it had when somebody last pressed refresh: a model installed since could not be chosen.
    installed = [m["name"] for m in ollama["models"] if m["name"]]
    return {
        "profiles": [
            {**p, **({"models": installed} if installed and p.get("kind") == "ollama" and p["base_url"].startswith(OLLAMA_HOST) else {}),
             "has_key": has_key(p["name"]), "active": p["name"] == active}
            for p in profiles()
        ],
        "active": active,
        "keyring": keyring_available(),
        # Surfaced whether or not an Ollama profile is active: "is the engine
        # even running" is the first question when a local model does not answer,
        # and the answer used to require a terminal.
        "ollama": ollama,
        # Carried here now that the catalogue payload that used to supply them
        # is gone. Both are small, per-profile, and read on the same screen —
        # a second round trip for two dictionaries was never worth it.
        "notes": notes(),
        "favourites": favourites(),
    }
