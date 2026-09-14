"""Where a connection lives: a row that says who, and a keyring entry that says how.

Split on purpose. The row is read on every turn — it decides which tools the
model is told about — so it has to be a cheap local query. The credential is
read only when a tool actually calls the service, which is also the only
moment it is needed; nothing that renders to a screen ever reads it.
"""
from __future__ import annotations

import json
import time

from ..settings.models import KEYRING_SERVICE, _keyring
from ..storage import db


def now_ms() -> int:
    return int(time.time() * 1000)


class NoKeyring(RuntimeError):
    """The OS offers nowhere safe to keep a token, so none is kept."""


# ── secrets ──────────────────────────────────────────────────────────────────
def _slot(integration: str, field: str) -> str:
    return f"integration:{integration}:{field}"


def set_secret(integration: str, field: str, value: str) -> None:
    kr = _keyring()
    if kr is None:
        raise NoKeyring("No OS keyring is available on this device, so the credential can't be stored safely.")
    try:
        kr.set_password(KEYRING_SERVICE, _slot(integration, field), value)
    except Exception as exc:
        raise NoKeyring(f"The OS keyring refused to store the credential ({type(exc).__name__}).") from exc


def get_secret(integration: str, field: str) -> str:
    kr = _keyring()
    if kr is None:
        return ""
    try:
        return kr.get_password(KEYRING_SERVICE, _slot(integration, field)) or ""
    except Exception:
        return ""


def delete_secret(integration: str, field: str) -> None:
    kr = _keyring()
    if kr is None:
        return
    try:
        kr.delete_password(KEYRING_SERVICE, _slot(integration, field))
    except Exception:
        pass          # removing one that was never stored is not an error


# ── rows ─────────────────────────────────────────────────────────────────────
def get(integration: str) -> dict | None:
    row = db.connect().execute("SELECT * FROM integrations WHERE id=?", (integration,)).fetchone()
    if row is None:
        return None
    out = dict(row)
    try:
        out["config"] = json.loads(out.get("config") or "{}")
    except ValueError:
        out["config"] = {}
    return out


def all_rows() -> dict[str, dict]:
    rows = db.connect().execute("SELECT id FROM integrations").fetchall()
    return {r["id"]: get(r["id"]) for r in rows}


def is_connected(integration: str) -> bool:
    """Connected, or connected and currently failing — the tools stay listed
    either way, because a failing call explains itself and a vanished tool
    does not."""
    row = db.connect().execute("SELECT 1 FROM integrations WHERE id=?", (integration,)).fetchone()
    return row is not None


def save(integration: str, *, account: str | None, config: dict | None = None) -> dict:
    ts = now_ms()
    with db.tx() as c:
        c.execute(
            "INSERT INTO integrations (id, account, config, status, error, connected_at, updated_at)"
            " VALUES (?,?,?,'connected',NULL,?,?)"
            " ON CONFLICT(id) DO UPDATE SET account=excluded.account, config=excluded.config,"
            " status='connected', error=NULL, updated_at=excluded.updated_at",
            (integration, account, json.dumps(config or {}), ts, ts),
        )
    return get(integration) or {}


def update_config(integration: str, **changes) -> dict:
    row = get(integration)
    if row is None:
        return save(integration, account=None, config=changes)
    config = {**row["config"], **changes}
    with db.tx() as c:
        c.execute("UPDATE integrations SET config=?, updated_at=? WHERE id=?",
                  (json.dumps(config), now_ms(), integration))
    return get(integration) or {}


def mark(integration: str, *, error: str | None) -> None:
    """Record the outcome of the latest real use, so Settings shows a token that
    stopped working without waiting for someone to press Test."""
    with db.tx() as c:
        c.execute(
            "UPDATE integrations SET status=?, error=?, updated_at=? WHERE id=?",
            ("error" if error else "connected", error, now_ms(), integration),
        )


def remove(integration: str) -> None:
    with db.tx() as c:
        c.execute("DELETE FROM integrations WHERE id=?", (integration,))
