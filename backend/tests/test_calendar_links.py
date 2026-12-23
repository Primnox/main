"""Other calendars by their link (agenda/links.py, ics.py)."""
import time
from datetime import datetime, timedelta

import pytest

from primnox2.agenda import ics, links, service as agenda
from primnox2.integrations import net, store
from primnox2.storage import db
from primnox2.tools import runtime
from primnox2.tools.registry import ToolContext

CTX = ToolContext(conversation_id="c", turn_id="t")
SECRET = "https://calendar.google.com/calendar/ical/ravi%40example.com/private-0123456789abcdef/basic.ics"

pytestmark = pytest.mark.skipif(not hasattr(time, "tzset"), reason="these set the time zone")


@pytest.fixture(autouse=True)
def here(monkeypatch):
    monkeypatch.setenv("TZ", "Asia/Kolkata")
    time.tzset()
    with db.tx() as c:
        c.execute("DELETE FROM calendar_events")
        c.execute("DELETE FROM calendar_links")
    ics.parse.cache_clear()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.fixture(autouse=True)
def keys(monkeypatch):
    held: dict = {}

    class Ring:
        def set_password(self, service, slot, value): held[slot] = value
        def get_password(self, service, slot): return held.get(slot)
        def delete_password(self, service, slot): held.pop(slot, None)

    monkeypatch.setattr(store, "_keyring", lambda: Ring())
    return held


def cal(*events: str, head: str = "") -> str:
    body = "".join(f"BEGIN:VEVENT\r\n{e.strip()}\r\nEND:VEVENT\r\n" for e in events)
    return f"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nX-WR-CALNAME:Ravi\r\n{head}{body}END:VCALENDAR\r\n".replace("\n", "\r\n").replace("\r\r\n", "\r\n")


def look(text: str, first: str, last: str) -> list[tuple[str, str]]:
    begin = datetime.fromisoformat(first).astimezone()
    end = datetime.fromisoformat(last).astimezone() + timedelta(days=1)
    return sorted((e["start"][:16], e["title"]) for e in ics.between(text, begin, end))


# ── reading ──────────────────────────────────────────────────────────────────
def test_what_when_and_where_here():
    text = cal("UID:1\nDTSTART:20261230T103000Z\nDTEND:20261230T113000Z\nSUMMARY:Dentist\\, MG Road\nLOCATION:Room 4\\; left\n"
               "DESCRIPTION:Bring the X-ray\\nand be early, it is a long line that the file has fold\n ed in two\n"
               "BEGIN:VALARM\nDESCRIPTION:This is an event reminder\nTRIGGER:-PT10M\nEND:VALARM")
    [e] = ics.between(text, datetime(2026, 12, 30).astimezone(), datetime(2026, 12, 31).astimezone())
    assert (e["title"], e["start"], e["end"]) == ("Dentist, MG Road", "2026-12-30T16:00+05:30", "2026-12-30T17:00+05:30")
    assert e["location"] == "Room 4; left" and e["notes"] == "Bring the X-ray\nand be early, it is a long line that the file has folded in two"
    assert ics.parse(text)[0] == "Ravi"


def test_whole_days_are_the_same_day_everywhere():
    text = cal("UID:1\nDTSTART;VALUE=DATE:20261224\nDTEND;VALUE=DATE:20261227\nSUMMARY:Goa", "UID:2\nDTSTART;VALUE=DATE:20261230\nSUMMARY:Holiday")
    got = ics.between(text, datetime(2026, 12, 20).astimezone(), datetime(2027, 1, 1).astimezone())
    assert [(e["start"], e["end"], e["all_day"]) for e in got] == [("2026-12-24", "2026-12-26", True), ("2026-12-30", "2026-12-30", True)]
    assert look(text, "2026-12-26", "2026-12-26") == [("2026-12-24", "Goa")] and look(text, "2026-12-27", "2026-12-27") == []


def test_a_weekly_class_with_one_moved_one_cancelled_and_an_end():
    text = cal("UID:c\nDTSTART;TZID=Asia/Kolkata:20261202T180000\nDTEND;TZID=Asia/Kolkata:20261202T190000\nRRULE:FREQ=WEEKLY;UNTIL=20270113T123000Z;BYDAY=WE\n"
               "EXDATE;TZID=Asia/Kolkata:20261209T180000\nSUMMARY:Class",
               "UID:c\nRECURRENCE-ID;TZID=Asia/Kolkata:20261223T180000\nDTSTART;TZID=Asia/Kolkata:20261224T070000\nDTEND;TZID=Asia/Kolkata:20261224T080000\nSUMMARY:Class (moved)",
               "UID:c\nRECURRENCE-ID;TZID=Asia/Kolkata:20261230T180000\nDTSTART;TZID=Asia/Kolkata:20261230T180000\nSTATUS:CANCELLED\nSUMMARY:Class")
    assert look(text, "2026-12-01", "2027-02-28") == [
        ("2026-12-02T18:00", "Class"), ("2026-12-16T18:00", "Class"), ("2026-12-24T07:00", "Class (moved)"),
        ("2027-01-06T18:00", "Class"), ("2027-01-13T18:00", "Class")]


def test_outlooks_own_names_for_time_zones_and_a_clock_change():
    """New York at nine is 19:30 here in winter and 18:30 in summer; "Eastern Standard Time" is in no zone database."""
    head = ("BEGIN:VTIMEZONE\nTZID:Eastern Standard Time\nBEGIN:STANDARD\nDTSTART:16010101T020000\nTZOFFSETFROM:-0400\nTZOFFSETTO:-0500\n"
            "RRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=1SU;BYMONTH=11\nEND:STANDARD\nBEGIN:DAYLIGHT\nDTSTART:16010101T020000\nTZOFFSETFROM:-0500\n"
            "TZOFFSETTO:-0400\nRRULE:FREQ=YEARLY;INTERVAL=1;BYDAY=2SU;BYMONTH=3\nEND:DAYLIGHT\nEND:VTIMEZONE\n")
    text = cal("UID:1\nDTSTART;TZID=Eastern Standard Time:20270308T090000\nDTEND;TZID=Eastern Standard Time:20270308T093000\n"
               "RRULE:FREQ=WEEKLY;COUNT=2\nSUMMARY:Standup", head=head)
    assert look(text, "2027-03-01", "2027-03-31") == [("2027-03-08T19:30", "Standup"), ("2027-03-15T18:30", "Standup")]


@pytest.mark.parametrize("rule, expected", [
    ("FREQ=DAILY", ["28", "29", "30"]), ("FREQ=DAILY;INTERVAL=2", ["29"]), ("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE", []), ("FREQ=WEEKLY;INTERVAL=3;BYDAY=MO,WE", None),
    ("FREQ=MONTHLY;BYDAY=-1TU", ["29"]), ("FREQ=YEARLY", []), ("FREQ=SECONDLY", []), ("nonsense", []), ("FREQ=DAILY;COUNT=3", []),
])
def test_repeating_from_long_ago(rule, expected):
    text = cal(f"UID:1\nDTSTART:20050103T043000Z\nDURATION:PT1H\nRRULE:{rule}\nSUMMARY:x")      # a Monday, 10:00 here
    began = time.perf_counter()
    if expected is None:      # what dateutil says, walking every step of the way
        from dateutil.rrule import rrulestr
        expected = [f"{d:%d}" for d in rrulestr("RRULE:" + rule, dtstart=datetime(2005, 1, 3, 10)).between(datetime(2026, 12, 28), datetime(2026, 12, 31))]
    assert [d[8:10] for d, _ in look(text, "2026-12-28", "2026-12-30")] == expected
    assert time.perf_counter() - began < 0.5


def test_skipping_ahead_lands_where_walking_does():
    from dateutil.rrule import rrulestr
    for rule in ("FREQ=DAILY;INTERVAL=3", "FREQ=DAILY;INTERVAL=5;BYMONTH=1,12", "FREQ=WEEKLY;INTERVAL=2;BYDAY=TU,TH", "FREQ=WEEKLY;INTERVAL=3;BYDAY=SU,MO;WKST=SU",
                 "FREQ=WEEKLY;INTERVAL=4"):
        text = cal(f"UID:1\nDTSTART:20050103T043000Z\nRRULE:{rule}\nSUMMARY:x")
        walked = rrulestr("RRULE:" + rule, dtstart=datetime(2005, 1, 3, 10)).between(datetime(2026, 12, 1), datetime(2027, 1, 31))
        assert [d for d, _ in look(text, "2026-12-01", "2027-01-30")] == [f"{d:%Y-%m-%dT%H:%M}" for d in walked], rule


def test_ten_years_of_a_busy_calendar_are_quick():
    many = [f"UID:{i}\nDTSTART:2016{1 + i % 12:02d}{1 + i % 28:02d}T043000Z\nDURATION:PT30M\nSUMMARY:e{i}"
            + ("\nRRULE:FREQ=WEEKLY" if i % 10 == 0 else "") for i in range(5000)]
    text = cal(*many)
    began = time.perf_counter()
    got = look(text, "2026-12-01", "2026-12-31")
    first = time.perf_counter() - began
    began = time.perf_counter()
    look(text, "2027-01-01", "2027-01-31")
    assert len(got) > 500 and first < 6 and time.perf_counter() - began < 4


@pytest.mark.parametrize("text", ["", "<!doctype html><title>Google Calendar</title>", "BEGIN:VCARD\nEND:VCARD"])
def test_what_is_no_calendar(text):
    with pytest.raises(ics.NotACalendar):
        ics.parse(text)


@pytest.mark.parametrize("event", ["DTSTART:soon\nSUMMARY:x", "SUMMARY:no start", "DTSTART;TZID=Mars/Base:20261230T100000\nSUMMARY:x", "DTSTART:20261230T100000\nDTEND:20261229T100000\nSUMMARY:x"])
def test_an_odd_event_spoils_nothing(event):
    text = cal(event, "UID:2\nDTSTART:20261230T103000Z\nSUMMARY:Fine")
    assert ("2026-12-30T16:00", "Fine") in look(text, "2026-12-30", "2026-12-30")


# ── by its link ──────────────────────────────────────────────────────────────
class Answer:
    def __init__(self, status=200):
        self.status_code = status


@pytest.fixture
def web(monkeypatch):
    """What the far end says, and what it was asked."""
    state = {"body": cal("UID:1\nDTSTART:20261230T103000Z\nDTEND:20261230T113000Z\nSUMMARY:Dentist"), "status": 200, "asked": [], "raise": None}

    def fetch(url, *, max_bytes):
        state["asked"].append(url)
        if state["raise"]:
            raise state["raise"]
        return Answer(state["status"]), state["body"].encode()

    monkeypatch.setattr(net, "fetch_public", fetch)
    return state


def week() -> dict:
    return agenda.combined(datetime(2026, 12, 28).astimezone(), datetime(2027, 1, 3).astimezone())


def test_a_link_shows_its_events_beside_ours_and_is_kept_as_a_key(web, keys):
    agenda.create("Market", "2026-12-29T07:00")
    made = links.add("webcal" + SECRET[5:])
    assert web["asked"] == [SECRET] and made["name"] == "Ravi" and made["host"] == "calendar.google.com"
    got = week()
    assert [(e["title"], e["source"], e["calendar"]) for e in got["events"]] == [("Market", "local", "Primnox"), ("Dentist", "link", "Ravi")]
    assert "private-" not in str(got) and "private-" not in str(made)
    assert "private-" not in str([dict(r) for r in db.connect().execute("SELECT * FROM calendar_links")]), "the link is a key, and not in the database"
    assert list(keys.values()) == [SECRET]
    assert links.remove(made["id"]) and keys == {} and [e["title"] for e in week()["events"]] == ["Market"]


def test_the_page_beside_outlooks_link_is_the_link(web):
    links.add("https://outlook.office365.com/owa/calendar/abc@x.com/def/calendar.html")
    assert web["asked"] == ["https://outlook.office365.com/owa/calendar/abc@x.com/def/calendar.ics"]


@pytest.mark.parametrize("change, why", [
    ({"body": "<!doctype html>"}, "Secret address in iCal format"), ({"status": 404}, "copy it again"), ({"status": 500}, "Try again later"),
    ({"raise": net.IntegrationError(f"Couldn't fetch {SECRET} (ConnectError).")}, "calendar.google.com"),
])
def test_what_went_wrong_in_words_without_the_link(web, keys, change, why):
    web.update(change)
    with pytest.raises(links.LinkError) as said:
        links.add(SECRET)
    assert why in str(said.value) and "private-" not in str(said.value)
    assert links.all_() == [] and keys == {}


@pytest.mark.parametrize("url", ["", "my calendar", "http://example.com/a.ics", "file:///etc/passwd"])
def test_only_a_whole_safe_link_is_asked(web, url):
    with pytest.raises(links.LinkError):
        links.add(url)
    assert web["asked"] == []


def _settle():
    for _ in range(200):
        if not links._busy:
            return
        time.sleep(0.01)


def test_looked_at_later_it_is_read_again_and_without_the_network_it_stays(web, monkeypatch):
    links.add(SECRET)
    week()
    _settle()
    assert len(web["asked"]) == 1, "just read"
    now = agenda.now_ms()
    monkeypatch.setattr(agenda, "now_ms", lambda: now + links.FRESH + 1)
    web["raise"] = net.IntegrationError("no network")
    assert [e["title"] for e in week()["events"]] == ["Dentist"]
    _settle()
    got = week()
    assert [e["title"] for e in got["events"]] == ["Dentist"] and got["links"][0]["error"] == "no network"
    monkeypatch.setattr(agenda, "now_ms", lambda: now + 2 * links.FRESH + 2)
    web.update({"raise": None, "body": cal("UID:1\nDTSTART:20261230T103000Z\nSUMMARY:Dentist, moved")})
    week()
    _settle()
    got = week()
    assert [e["title"] for e in got["events"]] == ["Dentist, moved"] and got["links"][0]["error"] is None


def test_from_a_file_it_is_read_once(web, monkeypatch):
    links.add(text=web["body"].replace("X-WR-CALNAME:Ravi\r\n", ""), name="School")
    now = agenda.now_ms()
    monkeypatch.setattr(agenda, "now_ms", lambda: now + 10 * links.FRESH)
    assert [(e["title"], e["calendar"]) for e in week()["events"]] == [("Dentist", "School")]
    _settle()
    assert web["asked"] == [] and week()["links"][0]["error"] is None
    assert links.add(text=web["body"], name="basic")["name"] == "Ravi", "what it calls itself"
    with pytest.raises(links.LinkError, match="ends in .ics"):
        links.add(text="hello")


# ── the model, and over HTTP ─────────────────────────────────────────────────
def test_a_model_reads_it_and_cannot_change_it(web):
    links.add(SECRET)
    listed = runtime.execute("calendar_events", {"from": "2026-12-28", "to": "2027-01-03", "query": "dentist"}, CTX)["output"]
    assert "Dentist (Ravi, read-only)" in listed and "private-" not in listed
    eid = listed.split("[")[1].split("]")[0]
    for tool in ("calendar_update", "calendar_delete"):
        assert "only reads" in runtime.execute(tool, {"event_id": eid, "title": "x"} if tool.endswith("update") else {"event_id": eid}, CTX)["output"]


def test_http(web):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    client = TestClient(app)
    made = client.post("/calendar/links", json={"url": SECRET}).json()
    got = client.get("/calendar/events", params={"start": "2026-12-28", "end": "2027-01-03"}).json()
    assert got["links"] == [made] and got["events"][0]["title"] == "Dentist"
    assert client.patch(f"/calendar/events/{got['events'][0]['id']}", json={"title": "x"}).status_code == 403
    assert client.post("/calendar/links", json={"url": "nope"}).json()["detail"].startswith("Paste the whole link.")
    assert client.delete(f"/calendar/links/{made['id']}").json() == {"removed": True}
    assert client.delete(f"/calendar/links/{made['id']}").status_code == 404


def test_the_search_box_finds_them_the_next_first_and_each_once(web, monkeypatch):
    now = datetime(2026, 12, 23, 12).astimezone()
    monkeypatch.setattr(agenda, "local_now", lambda: now)
    web["body"] = cal("UID:c\nDTSTART:20260105T123000Z\nRRULE:FREQ=WEEKLY\nSUMMARY:Football with Ravi")
    links.add(SECRET)
    agenda.create("Ravi's birthday", "2026-03-03", repeat="yearly")
    agenda.create("Lunch with Ravi", "2026-11-02T13:00")
    agenda.create("Call Ravi", "2027-01-05T10:00")
    got = agenda.find("ravi")
    assert [(e["title"], e["start"][:10]) for e in got] == [
        ("Football with Ravi", "2026-12-28"), ("Call Ravi", "2027-01-05"), ("Ravi's birthday", "2027-03-03"), ("Lunch with Ravi", "2026-11-02")]
    assert agenda.find("  ") == [] and agenda.find("nothing like it") == []
