"""What the engine keeps beside `primnox.db`, in a store of its own (`primnox_v2.db`).

| Module         | What it holds                                         | Who uses it                     |
|----------------|-------------------------------------------------------|---------------------------------|
| `store`        | The SQLite file and the list of table schemas         | every module here               |
| `ids`          | Stable ids with a type in front                       | every module here               |
| `result_store` | Large tool results, kept out of the conversation      | `tools/`, `read_result`         |
| `world_model`  | Facts with where they came from and until when        | `/facts`                        |
| `task_state`   | Open tasks, and picking one up again                  | `/tasks`                        |
| `step_budget`  | How many tool steps a question looks like it needs    | the scheduler, before a turn    |

Standard library only, and importing a module opens no database and starts no
thread: the store opens on first use. Import a module directly
(`from v2 import world_model`), so that one doesn't bring the rest with it.
"""

__all__ = ["store", "ids", "result_store", "world_model", "task_state", "step_budget"]
