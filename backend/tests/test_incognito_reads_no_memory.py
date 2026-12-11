"""An incognito chat neither reads nor writes memory."""
from __future__ import annotations

from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.memory import service as memory


def _labels(conversation_id: str) -> str:
    out = context._retrieve(conversation_id, "What is my dog called? Do you remember?", 4000)
    return " ".join(f"{label} {text}" for label, text in out)


def test_incognito_prompt_has_no_memory_but_a_normal_one_does():
    memory.remember("The user's dog is called Biscuit")
    normal = turns.create_conversation("normal")["id"]
    secret = turns.create_conversation("secret", incognito=True)["id"]
    assert "Biscuit" in _labels(normal)
    assert "Biscuit" not in _labels(secret)
