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
