"""The standing instruction that makes the model file facts about the user.

Primnox has no separate step that learns about the user: it saves a fact when the
chat model calls `remember`. So the wording that tells it to is load-bearing, and
a real-model check (2026-12-02, Sonnet) showed what happens without these parts:
the user wrote "write a mail to Sam from my mail which is a@b.com", the model did
the task and never filed the address. These are the parts that fixed it, checked
as text because the model itself is not available to a unit test.
"""
from __future__ import annotations

from primnox2.tools import runtime


def prompt(incognito=False):
    return runtime.system_prompt(incognito=incognito)


def test_the_prompt_names_contact_details_as_facts_about_the_user():
    p = prompt()
    assert "their own email address" in p and "phone number" in p


def test_the_prompt_says_to_file_the_fact_in_the_same_turn_as_the_task():
    p = prompt()
    assert "in the same turn" in p and "without waiting to be told" in p


def test_a_fact_inside_a_task_is_not_task_detail():
    p = prompt()
    assert "not task detail just because it arrived inside a task" in p
    assert "Do NOT remember details of the current task" in p, "the limit stays"


def test_an_incognito_chat_is_still_told_nothing_will_be_kept():
    p = prompt(incognito=True)
    assert "incognito" in p and "nothing from it is saved to memory" in p
