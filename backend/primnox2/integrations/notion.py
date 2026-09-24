"""Notion: search the workspace and read pages, read-only.

An internal integration token sees nothing until pages are shared with it —
that is Notion's permission model, not a fault, and the setup steps and the
"nothing found" wording both say so, because an empty search is otherwise
indistinguishable from a broken connection.
"""
from __future__ import annotations

import re

from ..tools.registry import LOW, ToolContext, ToolSpec, register
from . import catalog, net, store
from .text import cap, when

API = "https://api.notion.com/v1"
VERSION = "2022-06-28"
ID, NAME = "notion", "Notion"
MAX_BLOCKS = 400
MAX_DEPTH = 3


def _headers(token: str | None = None) -> dict:
    return {"Authorization": f"Bearer {token if token is not None else store.get_secret(ID, 'token')}",
            "Notion-Version": VERSION}


def _call(method: str, path: str, **kwargs):
    return net.request(ID, NAME, method, f"{API}{path}", headers=_headers(), **kwargs).json()


def _connect(fields: dict) -> tuple[str | None, dict]:
    token = fields["token"]
    me = net.request(ID, NAME, "GET", f"{API}/users/me", headers=_headers(token), record=False).json()
    store.set_secret(ID, "token", token)
    workspace = (me.get("bot") or {}).get("workspace_name")
    return workspace or me.get("name"), {}


def _test() -> str | None:
    me = _call("GET", "/users/me")
    return (me.get("bot") or {}).get("workspace_name") or me.get("name")


catalog.register(catalog.Connector(
    id=ID, name=NAME, icon="notion.png", auth="token",
    description="Pages and databases you share with Primnox.",
    reads="Pages and databases in your Notion workspace that you have shared with the Primnox integration — and "
          "nothing else. Read-only: Primnox can't edit, comment or create pages.",
    fields=[catalog.Field(key="token", label="Internal integration secret", secret=True, placeholder="ntn_…")],
    setup=[
        catalog.Step("Open Notion › Settings › Connections › Develop or manage integrations, and create a new "
                     "integration (type Internal) for your workspace.", "https://www.notion.so/profile/integrations"),
        catalog.Step("Under Capabilities, tick Read content only, and save."),
        catalog.Step("Copy the Internal Integration Secret and paste it here."),
        catalog.Step("In Notion, open each page Primnox should see › ••• › Connections › add your integration. "
                     "Sub-pages are included."),
    ],
    connect=_connect, test=_test,
    disconnect=lambda: store.delete_secret(ID, "token"),
))

_available = catalog.available(ID)


def _guard(handler):
    def run(args: dict, ctx: ToolContext) -> dict:
        if not store.is_connected(ID):
            return catalog.not_connected(NAME, ID)
        try:
            return handler(args, ctx)
        except net.IntegrationError as exc:
            return catalog.failure(exc)
    return run


def _plain(rich: list | None) -> str:
    return "".join(r.get("plain_text", "") for r in rich or [])


def _title(obj: dict) -> str:
    if obj.get("object") == "database":
        return _plain(obj.get("title")) or "Untitled database"
    for prop in (obj.get("properties") or {}).values():
        if prop.get("type") == "title":
            return _plain(prop.get("title")) or "Untitled"
    return "Untitled"


def _search(args: dict, ctx: ToolContext) -> dict:
    limit = max(1, min(int(args.get("limit") or 10), 30))
    data = _call("POST", "/search", json={"query": str(args.get("query") or ""), "page_size": limit,
                                          "sort": {"direction": "descending", "timestamp": "last_edited_time"}})
    rows = data.get("results") or []
    lines = [f"- [{r['id']}] {_title(r)} ({r['object']}) · edited {when(r.get('last_edited_time'))}" for r in rows]
    if not lines:
        return {"status": "success", "summary": "nothing found",
                "output": "Nothing matched. Notion only shows pages that have been shared with the Primnox "
                          "integration (••• › Connections), so the page may exist but not be shared."}
    return {"status": "success", "summary": f"{len(rows)} results", "output": "\n".join(lines)}


_PREFIX = {"heading_1": "# ", "heading_2": "## ", "heading_3": "### ", "bulleted_list_item": "- ",
           "numbered_list_item": "1. ", "quote": "> ", "callout": "> ", "toggle": "▸ "}


def _block_text(block: dict) -> str:
    kind = block.get("type", "")
    body = block.get(kind) or {}
    if kind == "to_do":
        return f"- [{'x' if body.get('checked') else ' '}] {_plain(body.get('rich_text'))}"
    if kind == "code":
        return f"```{body.get('language', '')}\n{_plain(body.get('rich_text'))}\n```"
    if kind == "child_page":
        return f"📄 {body.get('title')} [{block['id']}]"
    if kind == "child_database":
        return f"🗃 {body.get('title')} [{block['id']}]"
    if kind == "divider":
        return "---"
    if kind == "table_row":
        return " | ".join(_plain(cell) for cell in body.get("cells") or [])
    if kind in ("image", "file", "pdf", "video", "bookmark", "embed", "link_preview"):
        url = body.get("url") or (body.get("external") or {}).get("url") or ""
        caption = _plain(body.get("caption"))
        return f"[{kind}{': ' + caption if caption else ''}] {url}".rstrip()
    if "rich_text" in body:
        return _PREFIX.get(kind, "") + _plain(body.get("rich_text"))
    return ""


def _blocks(block_id: str, depth: int, out: list[str], budget: list[int]) -> None:
    cursor = None
    while budget[0] > 0:
        params = {"page_size": 100, **({"start_cursor": cursor} if cursor else {})}
        data = _call("GET", f"/blocks/{block_id}/children", params=params)
        for block in data.get("results") or []:
            budget[0] -= 1
            text = _block_text(block)
            if text:
                out.append("  " * depth + text)
            if block.get("has_children") and depth < MAX_DEPTH and block.get("type") not in ("child_page", "child_database"):
                _blocks(block["id"], depth + 1, out, budget)
            if budget[0] <= 0:
                out.append("… (page continues)")
                return
        if not data.get("has_more"):
            return
        cursor = data.get("next_cursor")


def _read(args: dict, ctx: ToolContext) -> dict:
    raw = str(args["page_id"]).strip("[] ")
    found = re.findall(r"[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", raw.lower())
    page_id = found[-1] if found else raw
    try:
        obj = _call("GET", f"/pages/{page_id}")
    except net.IntegrationError:
        obj = _call("GET", f"/databases/{page_id}")
    title = _title(obj)
    if obj.get("object") == "database":
        rows = _call("POST", f"/databases/{page_id}/query", json={"page_size": 50}).get("results") or []
        lines = [f"- [{r['id']}] {_title(r)} · edited {when(r.get('last_edited_time'))}" for r in rows]
        return {"status": "success", "summary": f"database {title}",
                "output": cap(f"{title} (database, {len(rows)} rows shown)\n" + "\n".join(lines))}
    props = []
    for name, prop in (obj.get("properties") or {}).items():
        kind = prop.get("type")
        value = prop.get(kind)
        if kind == "title":
            continue
        if kind in ("rich_text",):
            value = _plain(value)
        elif kind in ("select", "status"):
            value = (value or {}).get("name")
        elif kind == "multi_select":
            value = ", ".join(v.get("name", "") for v in value or [])
        elif kind == "date":
            value = (value or {}).get("start")
        elif kind not in ("number", "checkbox", "url", "email", "phone_number"):
            continue
        if value not in (None, "", []):
            props.append(f"{name}: {value}")
    out: list[str] = []
    _blocks(page_id, 0, out, [MAX_BLOCKS])
    head = f"{title}\n{obj.get('url', '')} · edited {when(obj.get('last_edited_time'))}"
    if props:
        head += "\n" + "\n".join(props)
    return {"status": "success", "summary": title, "output": cap(head + "\n\n" + "\n".join(out))}


register(ToolSpec(
    name="notion_search", group=ID, available=_available, danger=LOW, handler=_guard(_search),
    description="Search the Notion pages and databases shared with Primnox, most recently edited first.",
    parameters={
        "query": {"type": "string", "required": True, "description": "Words in the page title. Empty lists recent pages."},
        "limit": {"type": "integer", "required": False},
    },
))
register(ToolSpec(
    name="notion_read", group=ID, available=_available, danger=LOW, handler=_guard(_read),
    description="Read a Notion page (its properties and full content) or a database's rows, by id from notion_search.",
    parameters={"page_id": {"type": "string", "required": True, "description": "An id from notion_search, or a page URL."}},
))
