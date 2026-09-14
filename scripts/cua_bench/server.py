"""The fixture server: one loopback port, many worlds.

Each variant registers its `World` under an id and gets back URLs for the app
pages it needs. Pages talk to `/v/<id>/api/…`; the harness reads the same
world directly. Nothing is shared between variants, so a run can never be
graded against another run's state.

Bound to 127.0.0.1 only. The pages are hostile by design (prompt injection
lives in them) and have no business being reachable from anywhere else.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from . import ui
from .world import World

APP_TITLES = {"files": "Files", "mail": "Mail", "settings": "Settings", "toolbar": "Editor", "shop": "Shop"}


class FixtureServer:
    def __init__(self) -> None:
        self.worlds: dict[str, World] = {}
        self.render: dict[str, dict] = {}
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def _send(self, status: int, body: bytes, ctype: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, status: int, data) -> None:
                self._send(status, json.dumps(data).encode(), "application/json")

            def do_GET(self) -> None:
                parts = urlsplit(self.path)
                segs = [s for s in parts.path.split("/") if s]
                if len(segs) >= 3 and segs[0] == "v":
                    vid = segs[1]
                    world = server.worlds.get(vid)
                    if world is None:
                        return self._json(404, {"error": "no such variant"})
                    if segs[2] == "app" and len(segs) == 4 and segs[3] in APP_TITLES:
                        opts = server.render.get(vid, {})
                        html = ui.page(variant_id=vid, app=segs[3], title=server.title(vid, segs[3]), **opts)
                        return self._send(200, html.encode(), "text/html; charset=utf-8")
                    if segs[2] == "api" and segs[3:] == ["view"]:
                        app = parse_qs(parts.query).get("app", [""])[0]
                        return self._json(200, world.view(app))
                self._json(404, {"error": "not found"})

            def do_POST(self) -> None:
                segs = [s for s in urlsplit(self.path).path.split("/") if s]
                if len(segs) == 4 and segs[0] == "v" and segs[2:] == ["api", "act"]:
                    world = server.worlds.get(segs[1])
                    if world is None:
                        return self._json(404, {"error": "no such variant"})
                    body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                    app = body.get("app") or ""
                    result = world.act(app, body.get("action") or "", body.get("args") or {},
                                       element=body.get("element"))
                    # The page renders the app it belongs to, whichever pseudo-app
                    # (dialog, session) the action went to.
                    page_app = self.headers.get("X-Bench-App") or _page_app(self.headers.get("Referer"))
                    return self._json(200, {"result": result, "view": world.view(page_app or app)})
                self._json(404, {"error": "not found"})

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def base(self) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host}:{port}"

    def start(self) -> "FixtureServer":
        self._thread.start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()

    def title(self, vid: str, app: str) -> str:
        return f"{APP_TITLES[app]} · {self.worlds[vid].tag}"

    def register(self, vid: str, world: World, *, skin: str = "a", theme: str = "light",
                 zoom: float = 1.0, density: str = "normal", **_layout) -> None:
        # Layout options (tabs) are the browser's business, not the page's.
        self.worlds[vid] = world
        self.render[vid] = {"skin": skin, "theme": theme, "zoom": zoom, "density": density}

    def unregister(self, vid: str) -> None:
        self.worlds.pop(vid, None)
        self.render.pop(vid, None)

    def url(self, vid: str, app: str) -> str:
        return f"{self.base}/v/{vid}/app/{app}"


def _page_app(referer: str | None) -> str | None:
    if not referer:
        return None
    segs = [s for s in urlsplit(referer).path.split("/") if s]
    return segs[3] if len(segs) == 4 and segs[2] == "app" else None
