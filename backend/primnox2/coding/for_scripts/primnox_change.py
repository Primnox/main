"""sandbox/doc_changes.py under the name scripts import it by, for a Code session (coding/own_python.py). Here and not in Primnox's data folder, which
Auto mode rightly stops at."""
from pathlib import Path as _Path

_source = _Path(__file__).resolve().parents[2] / "sandbox" / "doc_changes.py"
exec(compile(_source.read_text(encoding="utf-8"), str(_source), "exec"))
