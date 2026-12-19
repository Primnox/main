"""Routes that do slow work run on a worker thread, not on the event loop.

As `async def` without an await, each ran on the loop: the first /health ran
icacls over the interpreter tree, a search read every message, and meanwhile
every reply's stream and every other request waited.
"""
import inspect

from primnox2 import app as app_module
from primnox2.coding import routes as code_routes
from primnox2.integrations import routes as integration_routes

SLOW = {
    app_module: ["health", "list_conversations", "search", "history", "list_assets", "benchmark_report", "list_tools",
                 "model_health", "model_capabilities", "list_memories", "recheck_memories", "apply_memory_recheck",
                 "delete_all_memories", "vault_disable", "knowledge_scopes", "knowledge_graph"],
    code_routes: ["session_events", "session_checkpoints", "session_instructions"],
    integration_routes: ["delete_event"],
}


def test_slow_routes_are_not_run_on_the_event_loop():
    on_loop = [f"{mod.__name__}.{name}" for mod, names in SLOW.items() for name in names
               if inspect.iscoroutinefunction(getattr(mod, name))]
    assert on_loop == []



def test_vault_setup_derives_its_key_on_a_worker_thread(monkeypatch, tmp_path):
    import asyncio

    from fastapi.testclient import TestClient

    seen = {}

    def setup(*_a, **_k):
        # A worker thread has no running event loop; the loop's own thread does.
        try:
            asyncio.get_running_loop()
            seen["on_loop"] = True
        except RuntimeError:
            seen["on_loop"] = False
        return "words"

    monkeypatch.setattr(app_module, "APPDATA", tmp_path)
    monkeypatch.setattr(app_module.vault, "is_enabled", lambda _p: False)
    monkeypatch.setattr(app_module.vault, "setup_vault", setup)
    monkeypatch.setattr(app_module.account_escrow, "push_soon", lambda _p: None)
    TestClient(app_module.app).post("/vault/setup", json={})
    assert seen == {"on_loop": False}
