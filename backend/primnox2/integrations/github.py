"""GitHub: repositories, files, issues and pull requests, read-only.

Connecting without a token is allowed and useful — public repositories are
readable by anyone, at 60 requests an hour. A fine-grained personal access
token lifts that to 5,000 and adds whatever private repositories the token
was granted. Nothing here writes.
"""
from __future__ import annotations

import base64

from ..tools.registry import LOW, ToolContext, ToolSpec, register
from . import catalog, net, store
from .text import cap, when

API = "https://api.github.com"
ID, NAME = "github", "GitHub"


def _headers(token: str | None = None) -> dict:
    token = store.get_secret(ID, "token") if token is None else token
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _get(path: str, params: dict | None = None, *, accept: str | None = None):
    headers = _headers()
    if accept:
        headers["Accept"] = accept
    return net.request(ID, NAME, "GET", f"{API}{path}", headers=headers, params=params)


def _connect(fields: dict) -> tuple[str | None, dict]:
    token = fields.get("token", "")
    if token:
        user = net.request(ID, NAME, "GET", f"{API}/user", headers=_headers(token), record=False).json()
        store.set_secret(ID, "token", token)
        return user.get("login"), {"token": True}
    # No token: prove GitHub is reachable, and say plainly what that allows.
    net.request(ID, NAME, "GET", f"{API}/rate_limit", headers=_headers(""), record=False)
    store.delete_secret(ID, "token")
    return None, {"token": False}


def _test() -> str | None:
    if store.get_secret(ID, "token"):
        return _get("/user").json().get("login")
    _get("/rate_limit")
    return None


catalog.register(catalog.Connector(
    id=ID, name=NAME, icon="github.png", auth="token",
    description="Repositories, code, issues and pull requests.",
    reads="Repository files and READMEs, issues and pull requests with their comments, commits and releases. "
          "Read-only: Primnox can't push, comment or open anything.",
    fields=[catalog.Field(
        key="token", label="Personal access token", secret=True, optional=True, placeholder="github_pat_…",
        help="Leave empty to read public repositories only (60 requests an hour).",
    )],
    setup=[
        catalog.Step("Open GitHub › Settings › Developer settings › Personal access tokens › Fine-grained tokens.",
                     "https://github.com/settings/personal-access-tokens/new"),
        catalog.Step("Choose the repositories Primnox may read (or All repositories)."),
        catalog.Step("Under Repository permissions set Contents, Issues, Pull requests and Metadata to Read-only."),
        catalog.Step("Generate the token and paste it here."),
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


def _repo(args: dict) -> str:
    repo = str(args.get("repo") or "").strip().removeprefix("https://github.com/").strip("/")
    if repo.count("/") != 1:
        raise net.IntegrationError(f"{repo!r} isn't a repository name — use owner/name, e.g. python/cpython.")
    return repo


# ── github_search ────────────────────────────────────────────────────────────
def _search(args: dict, ctx: ToolContext) -> dict:
    query = str(args["query"])
    kind = str(args.get("kind") or "repositories").lower()
    kind = {"repos": "repositories", "repo": "repositories", "issue": "issues", "prs": "issues",
            "pulls": "issues", "pull_requests": "issues"}.get(kind, kind)
    if kind not in ("repositories", "issues", "code"):
        raise net.IntegrationError("kind must be repositories, issues or code.")
    if kind == "code" and not store.get_secret(ID, "token"):
        raise net.IntegrationError("GitHub only allows code search with a token. Search repositories or issues "
                                   "instead, or ask the user to add a token in Settings › Integrations.")
    limit = max(1, min(int(args.get("limit") or 10), 30))
    data = _get(f"/search/{kind}", {"q": query, "per_page": limit}).json()
    items = data.get("items") or []
    lines = []
    for it in items:
        if kind == "repositories":
            lines.append(f"- {it['full_name']} ★{it.get('stargazers_count', 0)} — {it.get('description') or ''}".rstrip(" —"))
        elif kind == "issues":
            kind_label = "PR" if it.get("pull_request") is not None else "issue"
            repo = it.get("repository_url", "").split("/repos/")[-1]
            lines.append(f"- {repo}#{it['number']} ({kind_label}, {it.get('state')}) {it.get('title')} — updated {when(it.get('updated_at'))}")
        else:
            lines.append(f"- {it['repository']['full_name']}: {it['path']}")
    total = data.get("total_count", len(items))
    return {"status": "success", "summary": f"{len(items)} of {total} {kind}",
            "output": "\n".join(lines) or f"No {kind} matched."}


register(ToolSpec(
    name="github_search", group=ID, available=_available, danger=LOW, handler=_guard(_search),
    description="Search GitHub for repositories, issues and pull requests, or code.",
    parameters={
        "query": {"type": "string", "required": True,
                  "description": "GitHub search syntax, e.g. 'tauri updater repo:tauri-apps/tauri is:open'."},
        "kind": {"type": "string", "required": False, "description": "repositories (default), issues, or code."},
        "limit": {"type": "integer", "required": False},
    },
))


# ── github_repo ──────────────────────────────────────────────────────────────
def _read_repo(args: dict, ctx: ToolContext) -> dict:
    repo = _repo(args)
    path = str(args.get("path") or "").strip("/")
    params = {"ref": args["ref"]} if args.get("ref") else None
    if not path:
        meta = _get(f"/repos/{repo}").json()
        head = (f"{meta['full_name']} — {meta.get('description') or 'no description'}\n"
                f"★{meta.get('stargazers_count', 0)} · {meta.get('language') or 'unknown language'} · "
                f"default branch {meta.get('default_branch')} · updated {when(meta.get('pushed_at'))}"
                f"{' · private' if meta.get('private') else ''}")
        listing = _get(f"/repos/{repo}/contents", params).json()
        tree = "\n".join(f"  {'📁 ' if e['type'] == 'dir' else ''}{e['name']}" for e in listing)
        try:
            readme = _get(f"/repos/{repo}/readme", params, accept="application/vnd.github.raw+json").text
        except net.IntegrationError:
            readme = "(no README)"
        return {"status": "success", "summary": f"{repo}",
                "output": cap(f"{head}\n\nTop level:\n{tree}\n\nREADME:\n{readme}")}

    entry = _get(f"/repos/{repo}/contents/{path}", params).json()
    if isinstance(entry, list):
        tree = "\n".join(f"  {'📁 ' if e['type'] == 'dir' else ''}{e['name']}" for e in entry)
        return {"status": "success", "summary": f"{len(entry)} entries in {path}", "output": f"{repo}/{path}:\n{tree}"}
    if entry.get("encoding") == "base64" and entry.get("content") is not None:
        raw = base64.b64decode(entry["content"])
        if b"\0" in raw[:4096]:
            return {"status": "success", "summary": "binary file",
                    "output": f"{path} is a binary file ({entry.get('size', len(raw)):,} bytes); it can't be shown as text."}
        return {"status": "success", "summary": f"{path} ({entry.get('size', len(raw)):,} bytes)",
                "output": cap(raw.decode("utf-8", "replace"))}
    # Files over 1 MB come back without content; the raw media type still serves them.
    text = _get(f"/repos/{repo}/contents/{path}", params, accept="application/vnd.github.raw+json").text
    return {"status": "success", "summary": f"{path}", "output": cap(text)}


register(ToolSpec(
    name="github_repo", group=ID, available=_available, danger=LOW, handler=_guard(_read_repo),
    description="Read a GitHub repository: without a path, its summary, top-level files and README; "
                "with a path, that directory's listing or that file's contents.",
    parameters={
        "repo": {"type": "string", "required": True, "description": "owner/name, e.g. python/cpython."},
        "path": {"type": "string", "required": False},
        "ref": {"type": "string", "required": False, "description": "Branch, tag or commit."},
    },
))


# ── github_issue ─────────────────────────────────────────────────────────────
def _read_issue(args: dict, ctx: ToolContext) -> dict:
    repo = _repo(args)
    number = int(args["number"])
    issue = _get(f"/repos/{repo}/issues/{number}").json()
    is_pr = issue.get("pull_request") is not None
    parts = [
        f"{repo}#{number} — {issue.get('title')}",
        f"{'Pull request' if is_pr else 'Issue'} · {issue.get('state')} · opened by {issue.get('user', {}).get('login')} "
        f"{when(issue.get('created_at'))} · {issue.get('comments', 0)} comments",
    ]
    labels = ", ".join(l["name"] for l in issue.get("labels") or [])
    if labels:
        parts.append(f"Labels: {labels}")
    parts.append("")
    parts.append(issue.get("body") or "(no description)")
    if is_pr:
        pr = _get(f"/repos/{repo}/pulls/{number}").json()
        parts.append(f"\nBranch {pr.get('head', {}).get('ref')} → {pr.get('base', {}).get('ref')} · "
                     f"{'merged' if pr.get('merged') else pr.get('mergeable_state') or ''} · "
                     f"+{pr.get('additions', 0)} −{pr.get('deletions', 0)} in {pr.get('changed_files', 0)} files")
        files = _get(f"/repos/{repo}/pulls/{number}/files", {"per_page": 50}).json()
        parts.append("\n".join(f"  {f['status']}: {f['filename']} (+{f['additions']} −{f['deletions']})" for f in files))
    if issue.get("comments"):
        comments = _get(f"/repos/{repo}/issues/{number}/comments", {"per_page": 30}).json()
        parts.append("\nComments:")
        for c in comments:
            parts.append(f"— {c.get('user', {}).get('login')}, {when(c.get('created_at'))}:\n{c.get('body') or ''}")
    return {"status": "success", "summary": f"{'PR' if is_pr else 'issue'} {repo}#{number}",
            "output": cap("\n".join(parts))}


register(ToolSpec(
    name="github_issue", group=ID, available=_available, danger=LOW, handler=_guard(_read_issue),
    description="Read one GitHub issue or pull request in full: description, comments, and for a pull "
                "request the changed files.",
    parameters={
        "repo": {"type": "string", "required": True, "description": "owner/name."},
        "number": {"type": "integer", "required": True, "description": "The issue or pull request number."},
    },
))


# ── github_activity ──────────────────────────────────────────────────────────
def _activity(args: dict, ctx: ToolContext) -> dict:
    repo = _repo(args)
    kind = str(args.get("kind") or "issues").lower()
    limit = max(1, min(int(args.get("limit") or 15), 50))
    state = str(args.get("state") or "open")
    if kind in ("issues", "pulls"):
        rows = _get(f"/repos/{repo}/{kind}", {"state": state, "per_page": limit}).json()
        if kind == "issues":
            rows = [r for r in rows if r.get("pull_request") is None]
        lines = [f"- #{r['number']} {r['title']} — {r.get('user', {}).get('login')}, updated {when(r.get('updated_at'))}"
                 for r in rows]
    elif kind == "commits":
        rows = _get(f"/repos/{repo}/commits", {"per_page": limit}).json()
        lines = [f"- {r['sha'][:7]} {r['commit']['message'].splitlines()[0]} — "
                 f"{r['commit']['author']['name']}, {when(r['commit']['author']['date'])}" for r in rows]
    elif kind == "releases":
        rows = _get(f"/repos/{repo}/releases", {"per_page": limit}).json()
        lines = [f"- {r.get('name') or r['tag_name']} ({r['tag_name']}) — {when(r.get('published_at'))}" for r in rows]
    else:
        raise net.IntegrationError("kind must be issues, pulls, commits or releases.")
    return {"status": "success", "summary": f"{len(lines)} {kind} in {repo}",
            "output": "\n".join(lines) or f"No {state if kind in ('issues', 'pulls') else ''} {kind}.".replace("  ", " ")}


register(ToolSpec(
    name="github_activity", group=ID, available=_available, danger=LOW, handler=_guard(_activity),
    description="List recent issues, pull requests, commits or releases in a GitHub repository.",
    parameters={
        "repo": {"type": "string", "required": True, "description": "owner/name."},
        "kind": {"type": "string", "required": False, "description": "issues (default), pulls, commits or releases."},
        "state": {"type": "string", "required": False, "description": "open (default), closed or all."},
        "limit": {"type": "integer", "required": False},
    },
))
