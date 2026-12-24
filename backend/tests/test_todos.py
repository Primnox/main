"""The person's to-do list (todos/): what a chat puts on it stays until it is done or dropped."""
import pytest

from conftest import run_turn, wait_for_turn
from primnox2.chat import turns
from primnox2.context import service as context
from primnox2.kernel import scheduler
from primnox2.models import gateway
from primnox2.storage import db
from primnox2.todos import service as todos
from primnox2.tools import registry, runtime
from primnox2.tools.registry import ToolContext


@pytest.fixture(autouse=True)
def empty():
    with db.tx() as c:
        c.execute("DELETE FROM todos")
    yield
    with db.tx() as c:
        c.execute("DELETE FROM todos")


def use(**args) -> dict:
    return runtime.execute("todo", args, ToolContext(conversation_id="c", turn_id="t"))


def left() -> list[str]:
    return [t["text"] for t in todos.open_()]


# ── what a model does with it ────────────────────────────────────────────────
def test_added_done_and_dropped_with_why():
    out = use(add=["Call the bank", "- [ ] Buy boxes", "3. Book the van"])
    assert left() == ["Call the bank", "Buy boxes", "Book the van"] and "Open now (3)" in out["output"]
    a, b, _ = todos.open_()
    out = use(done=[f"#{a['id']}"], drop=[{"id": f"#{b['id']}", "why": "the shop has some"}])
    assert left() == ["Book the van"]
    assert [(t["state"], t.get("why")) for t in out["todos"]] == [("done", None), ("dropped", "the shop has some")]
    assert [t["text"] for t in todos.settled()] == ["Buy boxes", "Call the bank"]


def test_nothing_leaves_by_being_left_out():
    use(add=["Call the bank", "Buy boxes"])
    use(add=["Book the van"])
    assert left() == ["Call the bank", "Buy boxes", "Book the van"]


def test_the_same_thing_is_there_once():
    use(add=["Call the bank"])
    out = use(add=["call the bank"])
    assert left() == ["Call the bank"] and "already" in out["output"]


@pytest.mark.parametrize("said", ["Call the bank", "#{id}", "{id}", "#{id} Call the bank", "- [x] call the bank", "Call the bank (they rang back)", {"text": "Call the bank"}])
def test_said_in_any_of_the_ways_a_model_does(said):
    use(add=["Call the bank", "Buy boxes"])
    n = todos.open_()[0]["id"]
    use(done=[said.format(id=n) if isinstance(said, str) else said])
    assert left() == ["Buy boxes"]


def test_what_could_be_two_things_ticks_neither():
    """The wrong one ticked is the right one lost."""
    use(add=["Call the bank about the card", "Call the bank about the loan"])
    out = use(done=["Call the bank"])
    assert out["status"] == "error" and len(left()) == 2 and "Use the number" in out["output"]
    assert use(done=["Fly to the moon"])["status"] == "error"


def test_a_string_where_a_list_belongs():
    use(add="Call the bank")
    use(done="Call the bank")
    assert left() == []


# ── it knows, in every chat ──────────────────────────────────────────────────
def sent(conversation: str) -> str:
    return "\n".join(str(m["content"]) for m in context.build(conversation, "hello").messages)


def test_every_chat_is_told_what_is_open():
    assert "to-do list" not in sent(turns.create_conversation("a")["id"])
    use(add=["Call the bank"])
    said = sent(turns.create_conversation("b")["id"])
    assert "Call the bank" in said and "done, or as dropped with why" in said


def test_not_an_incognito_chat_nor_one_with_memory_off(tmp_path):
    use(add=["Call the bank"])
    assert "Call the bank" not in sent(turns.create_conversation("a", incognito=True)["id"])
    assert "Call the bank" not in sent(turns.create_conversation("a", memory_off=True)["id"])
    assert registry.get("todo").persistent, "and an incognito chat isn't offered it"


def test_a_long_list_is_counted_not_poured_in():
    todos.add([f"Thing number {i}" for i in range(40)])
    assert todos.prompt().count("\n- #") == todos.SHOWN and "and 25 more" in todos.prompt()


def test_asked_for_and_only_said(conversation, monkeypatch):
    """"Add milk to my to-do" answered "Added!" with nothing added is sent back once."""
    told: list = []
    replies = iter(["Added milk to your list!", '<tool name="todo">{"add": ["Buy milk"]}</tool>', "It is on your list."])

    def fake(messages, **_):
        told.append([dict(m) for m in messages])
        yield next(replies)

    monkeypatch.setattr(gateway, "stream_completion", fake)
    assert wait_for_turn(run_turn(conversation, "add milk to my to-do")) == "completed"
    assert left() == ["Buy milk"] and "`todo` does it" in told[1][-1]["content"]
    # And the reply says so when the chat is opened again.
    blocks = turns.get_history(conversation)[-1]["assistant_message"]["blocks"]
    assert [t["text"] for b in blocks for t in b.get("todos", [])] == ["Buy milk"]


@pytest.mark.parametrize("text, tool", [
    ("make me a to-do list for moving house", "todo"), ("put call mum on my todo", "todo"), ("write a to do list for the wedding", "todo"),
    ("build me a todo app", None), ("make a to-do list app in react", None), ("what is on my to-do list?", None), ("add eggs to my shopping list", "create_workspace"),
])
def test_which_requests_mean_it(text, tool):
    assert scheduler._unmet_request(text, "Here you go.", incognito=False, saved_memory=False, changed_agenda=False, changed_document=False) == tool
    assert scheduler._unmet_request(text, "Here you go.", incognito=False, saved_memory=False, changed_agenda=False, changed_document=False,
                                    changed_todos=True) is None


# ── the person's side ────────────────────────────────────────────────────────
def test_http():
    from fastapi.testclient import TestClient
    from primnox2.app import app
    client = TestClient(app)
    got = client.post("/todos", json={"text": "Call the bank\n- [ ] Buy boxes\n\n"}).json()
    assert [t["text"] for t in got["open"]] == ["Call the bank", "Buy boxes"] and got["added"] == 2
    first = got["open"][0]["id"]
    got = client.patch(f"/todos/{first}", json={"state": "done"}).json()
    assert len(got["open"]) == 1 and got["settled"][0]["id"] == first
    assert [t["id"] for t in client.patch(f"/todos/{first}", json={"state": "open"}).json()["open"]][0] == first, "back where it was"
    assert client.patch(f"/todos/{first}", json={"text": "Ring the bank"}).json()["open"][0]["text"] == "Ring the bank"
    assert client.delete(f"/todos/{first}").status_code == 200
    assert client.patch(f"/todos/{first}", json={"state": "done"}).status_code == 404
    assert client.post("/todos", json={"text": "  "}).json()["detail"] == "Type what there is to do."
    assert client.patch(f"/todos/{got['settled'][0]['id'] if got['settled'] else 1}", json={"state": "lost"}).status_code in (400, 404)


def test_the_tool_is_described_when_it_could_be_needed_and_costs_nothing_otherwise():
    """Its description on every "hi" was 229 tokens of nothing (2026-12-23)."""
    described = lambda chat, text: '<tool name="todo">' in runtime.system_prompt(conversation_id=chat, user_text=text)  # noqa: E731
    chat = turns.create_conversation("x")["id"]
    assert not described(chat, "hi") and "to-do list: todo" in runtime.system_prompt(conversation_id=chat, user_text="hi")
    assert described(chat, "I need to call the bank tomorrow")
    todos.add(["Book the van"])
    assert described(chat, "the van is booked"), "said without a word about a list"
    assert not described(turns.create_conversation("x", memory_off=True)["id"], "the van is booked")


def test_the_search_box_finds_them_open_ones_first():
    todos.add(["Call the bank", "Bank statement to the landlord", "Buy boxes"])
    todos.change(todos.open_()[0]["id"], state="done")
    from fastapi.testclient import TestClient
    from primnox2.app import app
    got = TestClient(app).get("/search", params={"q": "bank"}).json()["todos"]
    assert [(t["text"], t["state"]) for t in got] == [("Bank statement to the landlord", "open"), ("Call the bank", "done")]


# ── by when ──────────────────────────────────────────────────────────────────
def test_one_with_a_time_comes_first_and_is_said_when_it_comes(monkeypatch):
    from datetime import datetime, timedelta

    from primnox2.agenda import service as agenda

    soon = (datetime.now() + timedelta(hours=2)).replace(second=0, microsecond=0)
    todos.add(["Buy boxes", {"text": "Book the van", "due": soon.isoformat(timespec="minutes")}])
    first = todos.open_()[0]
    assert (first["text"], first["all_day"]) == ("Book the van", False)
    assert abs(first["due"] - soon.timestamp() * 1000) < 1000
    mine = lambda: [r for r in agenda.reminders()["due"] if r["id"].startswith("todo:")]
    assert mine() == [] and agenda.reminders()["next"] <= first["due"]
    later = first["due"] + 1000
    monkeypatch.setattr(agenda, "now_ms", lambda: later)
    monkeypatch.setattr(todos, "now_ms", lambda: later)
    [said] = mine()
    assert (said["id"], said["title"], said["for"], said["source"]) == (f"todo:{first['id']}", "Book the van", first["due"], "todo")
    # Again in ten minutes, and then no more.
    assert agenda.settle(said["id"], said["for"], 10) and mine() == []
    monkeypatch.setattr(agenda, "now_ms", lambda: later + 11 * 60_000)
    assert len(mine()) == 1
    assert agenda.settle(said["id"], said["for"]) and mine() == [] and not agenda.settle(said["id"], said["for"])
    assert not agenda.settle("todo:x", 1)


def test_a_day_is_said_in_the_morning_and_one_that_is_done_is_not_said():
    from datetime import date, datetime, timedelta

    from primnox2.agenda import rules

    day = date.today() + timedelta(days=3)
    [t] = todos.add([{"text": "Pay the rent", "due": day.isoformat()}])
    assert t["all_day"] and datetime.fromtimestamp(t["due"] / 1000) == datetime(day.year, day.month, day.day)
    nine = rules.anchor(t["due"], True)
    assert [r["id"] for r in todos.due_now(nine + 1)[0]] == [t["id"]]
    todos.change(t["id"], state="done")
    assert todos.due_now(nine + 1)[0] == []
    # A week later there is no point in saying it: it is on the list, marked late.
    todos.change(t["id"], state="open")
    assert todos.due_now(nine + 8 * rules.DAY)[0] == []


def test_a_time_is_changed_taken_away_and_told_to_the_model():
    from datetime import datetime, timedelta

    [t] = todos.add(["Call the bank"])
    assert t["due"] is None and "(due" not in todos.prompt()
    at = datetime.now() + timedelta(days=1)
    assert todos.change(t["id"], due=at.isoformat(timespec="minutes"))["due"]
    assert f"Call the bank (due {at:%a} {at.day} {at:%b} {at:%H:%M})" in todos.prompt()
    todos.change(t["id"], text="Ring the bank")
    assert todos.get(t["id"])["due"]                      # its words are not its time
    todos.change(t["id"], due=(datetime.now() - timedelta(days=2)).isoformat(timespec="minutes"))
    assert "(was due " in todos.prompt() and todos.due_now(todos.now_ms())[0] == []
    assert todos.change(t["id"], due="")["due"] is None
    with pytest.raises(todos.TodoError):
        todos.add([{"text": "x", "due": "31 february 2027"}])


def test_the_model_puts_a_time_on_one_and_the_page_sends_its_own():
    from fastapi.testclient import TestClient

    from primnox2 import app as app_module

    out = use(add=[{"text": "Call the bank", "due": "2031-03-06T17:00"}, "Buy boxes"])
    assert "#" in out["output"] and "Call the bank (due Thu 6 Mar 17:00)" in out["output"]
    assert [bool(t.get("due")) for t in out["todos"]] == [True, False]
    boxes = next(t for t in todos.open_() if t["text"] == "Buy boxes")
    out = use(due=[{"id": f"#{boxes['id']}", "due": "2031-03-07"}])
    assert f"On the list: #{boxes['id']} Buy boxes (due Fri 7 Mar)" in out["output"]
    client = TestClient(app_module.app)
    got = client.post("/todos", json={"items": [{"text": "Pack", "due": "2031-01-01T09:30"}, {"text": " "}, "x"]}).json()
    assert got["added"] == 1 and got["open"][0]["text"] == "Pack" and got["open"][0]["due"]
    assert client.patch(f"/todos/{got['open'][0]['id']}", json={"due": ""}).json()["open"][-1]["due"] is None
    assert client.post("/todos", json={"items": [{"text": "Pack again", "due": "not a day"}]}).status_code == 400
