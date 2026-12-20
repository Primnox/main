"""A reply with no tool call ends the turn, so one that only announces work
("I'll map the project first…") leaves the user with nothing. _promised_next
finds those, and must leave finished answers alone."""
import pytest

from primnox2.kernel.scheduler import _promised_next


@pytest.mark.parametrize("reply", [
    # 2026-12-20, DeepSeek Flash in a Code session: the whole reply, no call.
    "I'll map the project first, then dig into what it actually does.",
    "First, I'll read the config and see how the routes are wired.",
    "Let me start by listing the files in the project.",
    "I'll begin with the tests, since they show what the code is meant to do.",
    "I'm going to check the logs first.",
    "Next I'll make the backup folder and copy the files.",
    "I'll read it next.",
])
def test_announced_work_is_caught(reply):
    assert _promised_next(reply)


@pytest.mark.parametrize("reply", [
    "Done: the backup is in D:\\Backups\\photos, 214 files.",
    "Should I map the project first, or go straight to the tests?",
    "The first time you run it, it asks for a key. After that it remembers.",
    "I'll be here if you need anything else.",
    "Read the first chapter first; the rest builds on it.",
    "Here are the three features worth marketing:\n\n1. Offline sync\n2. Shared boards\n3. Export to PDF",
])
def test_finished_answers_are_left_alone(reply):
    assert _promised_next(reply) is None
