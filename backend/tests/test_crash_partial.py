"""A reply cut short by a crash keeps what had already arrived."""
from primnox2.chat import turns
from primnox2.kernel.events import bus
from primnox2.storage import db


def test_the_boot_sweep_keeps_the_half_written_reply(conversation):
    tid = turns.create_turn(conversation, "tell me a story")["turn_id"]
    for piece in ("Once upon ", "a time"):
        bus.emit("token", {"text": piece}, conversation_id=conversation, turn_id=tid)

    db.sweep_on_boot()
    db.sweep_on_boot()   # a second restart adds nothing

    rows = db.connect().execute(
        "SELECT text, partial FROM messages WHERE turn_id = ? AND role = 'assistant'", (tid,)).fetchall()
    assert [(r["text"], r["partial"]) for r in rows] == [("Once upon a time", 1)]
