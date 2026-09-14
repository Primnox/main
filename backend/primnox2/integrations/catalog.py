"""The services Primnox can connect to, described once for Settings and tools.

Each connector says what it needs (fields), how to get it (setup steps, as
click-paths on the vendor's own site), what the model can then read, and how
to prove a credential works. "Connected" is only ever written after that
proof — a pasted token that the service rejects is an error in the dialog,
never a green badge.

Every connector here is read-only. None of them can send an email, post to
Slack or change a repository, and Settings says so, because "connect your
Gmail" is a very different request when the thing on the other end can write.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from ..tools import registry
from . import store
from .net import IntegrationError


@dataclass
class Field:
    key: str
    label: str
    secret: bool = False
    optional: bool = False
    placeholder: str = ""
    help: str = ""


@dataclass
class Step:
    text: str
    url: str | None = None


@dataclass
class Connector:
    id: str
    name: str
    description: str
    reads: str
    auth: str                                   # "token" | "oauth" | "none"
    fields: list[Field]
    setup: list[Step]
    # Verify the fields against the service and store them. Returns the account
    # label and the non-secret config. Raises IntegrationError on rejection.
    connect: Callable[[dict], tuple[str | None, dict]]
    # Re-verify what is stored. Returns the account label.
    test: Callable[[], str | None]
    disconnect: Callable[[], None] = lambda: None
    # For a connector that is a switch rather than an account (the web), the
    # live state comes from here instead of from an `integrations` row.
    state: "Callable[[], dict] | None" = None
    icon: str | None = None                     # path under the frontend's /integrations
    note: str | None = None                     # a caveat worth showing before connecting
    extra: dict = field(default_factory=dict)


_CONNECTORS: dict[str, Connector] = {}


def register(connector: Connector) -> Connector:
    _CONNECTORS[connector.id] = connector
    return connector


def get(connector_id: str) -> Connector:
    connector = _CONNECTORS.get(connector_id)
    if connector is None:
        raise KeyError(connector_id)
    return connector


def available(connector_id: str) -> Callable[[], bool]:
    """The ToolSpec.available hook for a connector's tools."""
    return lambda: store.is_connected(connector_id)


def not_connected(name: str, connector_id: str) -> dict:
    return {
        "status": "error",
        "summary": f"{name} isn't connected",
        "output": (f"{name} is not connected to Primnox, so this can't be read. Tell the user they "
                   f"can connect it in Settings › Integrations — do not guess at what it would contain."),
    }


def failure(exc: Exception) -> dict:
    return {"status": "error", "summary": str(exc)[:200], "output": str(exc)}


def describe(connector: Connector) -> dict:
    row = store.get(connector.id)
    tools = [s for s in registry.all_specs() if s.group == connector.id]
    return {
        "id": connector.id,
        "name": connector.name,
        "description": connector.description,
        "reads": connector.reads,
        "auth": connector.auth,
        "icon": connector.icon,
        "note": connector.note,
        "fields": [vars(f) for f in connector.fields],
        "setup": [vars(s) for s in connector.setup],
        "tools": [{"name": s.name, "description": s.description, "danger": s.danger} for s in tools],
        "connected": row is not None,
        "status": (row or {}).get("status") if row else "disconnected",
        "account": (row or {}).get("account"),
        "error": (row or {}).get("error"),
        "config": (row or {}).get("config") or {},
        "connected_at": (row or {}).get("connected_at"),
        **connector.extra,
        **(connector.state() if connector.state else {}),
    }


def list_all() -> list[dict]:
    return [describe(c) for c in _CONNECTORS.values()]


def connect(connector_id: str, fields: dict) -> dict:
    connector = get(connector_id)
    missing = [f.label for f in connector.fields
               if not f.optional and not str(fields.get(f.key) or "").strip()]
    if missing:
        raise IntegrationError(f"{', '.join(missing)} {'is' if len(missing) == 1 else 'are'} required.")
    account, config = connector.connect({k: str(v).strip() for k, v in fields.items() if v is not None})
    if connector.state is None:
        store.save(connector_id, account=account, config=config)
    return describe(connector)


def test(connector_id: str) -> dict:
    connector = get(connector_id)
    if connector.state is not None:
        connector.test()
        return describe(connector)
    if not store.is_connected(connector_id):
        raise IntegrationError(f"{connector.name} isn't connected.")
    try:
        account = connector.test()
    except IntegrationError as exc:
        store.mark(connector_id, error=str(exc))
        return describe(connector)
    row = store.get(connector_id) or {}
    store.save(connector_id, account=account or row.get("account"), config=row.get("config"))
    return describe(connector)


def disconnect(connector_id: str) -> dict:
    connector = get(connector_id)
    try:
        connector.disconnect()
    finally:
        if connector.state is None:
            store.remove(connector_id)
    return describe(connector)
