"""The memory search models come from Cloudflare, then from Hugging Face, and are used only when they are
exactly the files whose SHA-256 is written in models/hub.py."""
import hashlib
import http.server
import re
import sys
import threading
import time
import types

import pytest

from primnox2.models import gateway, hub, parts
from primnox2.privacy import mirror

pytestmark = pytest.mark.usefixtures("mirror_on")

NAME = "thenlper/gte-small"
RIGHT = b"the model as it is known" * 1000
WRONG = b"the model, changed by somebody" * 1000


class Cloudflare:
    """Our downloads, on this computer: `files` by path, and what was asked for."""

    def __init__(self):
        self.files, self.asked = {}, []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                outer.asked.append(self.path)
                body = outer.files.get(self.path)
                self.send_response(200 if body is not None else 503)
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.at = f"http://127.0.0.1:{self.server.server_port}"


@pytest.fixture
def cloudflare(monkeypatch):
    place = Cloudflare()
    monkeypatch.setattr(hub, "CLOUDFLARE", place.at)
    yield place
    place.server.shutdown()
    place.server.server_close()


@pytest.fixture
def hugging_face(monkeypatch, tmp_path):
    """`gives`: what it answers with (None: no connection). `kept`: what an earlier Primnox left here."""
    place = types.SimpleNamespace(gives=None, kept=None, asked=[])

    def hf_hub_download(name, filename, revision=None, local_files_only=False):
        body = place.kept if local_files_only else place.gives
        if not local_files_only:
            place.asked.append((name, filename, revision))
        if body is None:
            raise OSError("not here")
        at = tmp_path / ("kept" if local_files_only else "given")
        at.write_bytes(body)
        return str(at)

    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(hf_hub_download=hf_hub_download))
    return place


@pytest.fixture(autouse=True)
def _known(monkeypatch, tmp_path):
    monkeypatch.setenv("PRIMNOX2_MODELS", str(tmp_path / "models"))
    monkeypatch.setitem(hub.SHA256, NAME, {"model.safetensors": hashlib.sha256(RIGHT).hexdigest(), "config.json": ""})


def _path():
    return f"/{NAME}/{hub.VERSIONS[NAME]}/model.safetensors"


def _read(where):
    with open(where, "rb") as f:
        return f.read()


def test_cloudflare_is_asked_first_and_only_once(cloudflare, hugging_face):
    cloudflare.files[_path()] = RIGHT
    where = hub.file(NAME, "model.safetensors")
    assert _read(where) == RIGHT
    assert hub.file(NAME, "model.safetensors") == where
    assert cloudflare.asked == [_path()] and hugging_face.asked == []


def test_when_cloudflare_is_down_hugging_face_is_used(cloudflare, hugging_face, monkeypatch):
    hugging_face.gives = RIGHT
    assert _read(hub.file(NAME, "model.safetensors")) == RIGHT              # it answers 503
    monkeypatch.setattr(hub, "CLOUDFLARE", "http://127.0.0.1:9")            # nobody answers
    assert _read(hub.file(NAME, "model.safetensors")) == RIGHT
    assert hugging_face.asked == [(NAME, "model.safetensors", hub.VERSIONS[NAME])] * 2


def test_a_changed_file_on_cloudflare_is_refused_and_leaves_nothing_behind(cloudflare, hugging_face, tmp_path):
    cloudflare.files[_path()] = WRONG
    hugging_face.gives = RIGHT
    assert _read(hub.file(NAME, "model.safetensors")) == RIGHT
    assert [p for p in (tmp_path / "models").rglob("*") if p.is_file()] == []


def test_a_changed_file_in_both_places_is_not_used(cloudflare, hugging_face):
    cloudflare.files[_path()] = WRONG
    hugging_face.gives = WRONG
    with pytest.raises(hub.WrongFile):
        hub.file(NAME, "model.safetensors")


def test_a_copy_that_was_changed_on_this_computer_is_fetched_again(cloudflare, hugging_face):
    cloudflare.files[_path()] = RIGHT
    where = hub.file(NAME, "model.safetensors")
    with open(where, "wb") as f:
        f.write(WRONG)
    assert _read(hub.file(NAME, "model.safetensors")) == RIGHT
    assert len(cloudflare.asked) == 2


def test_what_an_earlier_primnox_fetched_is_used_if_it_is_right(cloudflare, hugging_face):
    hugging_face.kept = RIGHT
    assert _read(hub.file(NAME, "model.safetensors")) == RIGHT
    assert cloudflare.asked == []
    hugging_face.kept, cloudflare.files[_path()] = WRONG, RIGHT
    assert _read(hub.file(NAME, "model.safetensors")) == RIGHT
    assert cloudflare.asked == [_path()]


def test_one_that_never_ends_is_given_up(cloudflare, hugging_face, monkeypatch):
    monkeypatch.setattr(hub, "_MOST_BYTES", 10)
    cloudflare.files[_path()] = RIGHT
    with pytest.raises(OSError):
        hub.file(NAME, "model.safetensors")


def test_a_file_without_a_hash_is_never_used(cloudflare, hugging_face):
    hugging_face.gives = hugging_face.kept = RIGHT
    with pytest.raises(hub.WrongFile):
        hub.file(NAME, "config.json")
    assert cloudflare.asked == [] and hugging_face.asked == []


# ── A connection that crawls, breaks off or goes quiet ──────────────────────
BODY = bytes(range(251)) * 1200


def fast(send, rest):
    send(rest)


def crawls(send, rest):
    for n in range(0, len(rest), 300):
        time.sleep(0.02)
        send(rest[n:n + 300])


def breaks_off(send, rest):
    send(rest[:1000])


def goes_quiet(send, rest):
    send(rest[:1000])
    time.sleep(3)


def brings_nothing(send, rest):
    pass


@pytest.fixture
def line(monkeypatch):
    """`line(each, body, resumes)`: fetches `body` over connections of which the first does the first of `each`, and so on; the
    last goes for all that follow. Gives from which byte each was asked to start, and how far it said it was."""
    servers = []
    for name, value in (("_CRAWL", 100_000), ("_PATIENCE_S", 0.2), ("_SILENCE_S", 0.5), ("_PAUSE_S", 0.02)):
        monkeypatch.setattr(hub, name, value)

    def over(each, to, body=BODY, resumes=True):
        starts, told = [], []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                start = int((self.headers.get("Range") or "bytes=0-")[6:-1])
                does = each[min(len(starts), len(each) - 1)]
                starts.append(start)
                if start and resumes:
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {start}-{len(body) - 1}/{len(body)}")
                else:
                    self.send_response(200)
                rest = body[start if resumes else 0:]
                self.send_header("Content-Length", str(len(rest)))
                self.end_headers()
                try:
                    does(self.wfile.write, rest)
                except OSError:
                    pass                                    # hung up on, as it should be

            def log_message(self, *a):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            hub._fetch(f"http://127.0.0.1:{server.server_port}/model", to, hashlib.sha256(body).hexdigest(), told.append)
        finally:
            over.starts = starts
        assert to.read_bytes() == body and sum(told) == len(body)
        return starts

    yield over
    for server in servers:
        server.shutdown()
        server.server_close()


def test_a_crawling_connection_is_dropped_and_the_next_carries_on_from_there(line, tmp_path):
    starts = line([crawls, crawls, fast], tmp_path / "model")
    assert len(starts) == 3 and 0 == starts[0] < starts[1] < starts[2]


def test_seven_crawling_connections_in_a_row_do_not_take_long(line, tmp_path):
    """0.2 s for the first and 0.4 for each after it. Doubling, it was 25."""
    began = time.monotonic()
    assert len(line([crawls] * 7 + [fast], tmp_path / "model")) == 8
    assert time.monotonic() - began < 8


def test_a_download_that_breaks_off_or_goes_quiet_is_carried_on(line, tmp_path):
    assert line([breaks_off, goes_quiet, fast], tmp_path / "model") == [0, 1000, 2000]


def test_a_place_that_can_only_start_over_is_left_to_finish(line, tmp_path):
    """The second one crawls as well, and has to be put up with: a third would begin at nothing again."""
    assert len(line([crawls, crawls], tmp_path / "model", BODY[:30_000], resumes=False)) == 2


def test_a_slow_line_is_not_reconnected_all_the_time(line, tmp_path):
    # Three seconds of it, with a new connection every 0.4 (10 seconds outside the tests).
    assert 2 <= len(line([crawls], tmp_path / "model", BODY[:45_000])) <= 9


def test_a_place_that_brings_nothing_more_is_given_up_on(line, tmp_path):
    with pytest.raises(OSError):
        line([breaks_off, brings_nothing], tmp_path / "model")
    assert line.starts == [0] + [1000] * hub._TRIES
    assert list(tmp_path.iterdir()) == []


# ── The Privacy Mirror's model: wanted or not ───────────────────────────────

@pytest.fixture
def undecided(monkeypatch):
    """Nobody was asked yet, and nothing is loaded."""
    for name, value in (("_pipeline", None), ("_model_failed", False), ("_model_loading", False), ("_failed_at", None)):
        monkeypatch.setattr(mirror, name, value)
    # A copy of the model in the checkout would be found first.
    monkeypatch.setattr(mirror.Path, "exists", lambda self: False if self.parent.name == "pii" else self.is_file())


@pytest.fixture
def packed(monkeypatch, cloudflare):
    names = ("config.json", "tokenizer.json", "model.safetensors")
    monkeypatch.setattr(hub, "MIRROR_PACKED", {n: hashlib.sha256(RIGHT + n.encode()).hexdigest() for n in names})
    monkeypatch.setattr(hub, "MIRROR_ORIGINAL", {n: hashlib.sha256(RIGHT).hexdigest() for n in names})
    at = f"/{hub.MIRROR}/{hub._MIRROR['packed']}"
    cloudflare.files.update({f"{at}/{n}": RIGHT + n.encode() for n in names})
    return at


SAID = [{"role": "user", "content": "Riya lives at 4 Elm Street, riya@example.com"}]


def test_the_mirrors_model_comes_from_cloudflare_and_says_how_far_it_is(cloudflare, hugging_face, packed, tmp_path):
    came = []
    folder = hub.mirror_folder(came.append)
    assert _read(folder + "/model.safetensors") == RIGHT + b"model.safetensors"
    assert came[-1] == sum(map(len, cloudflare.files.values()))
    assert hub.mirror_folder() == folder and len(cloudflare.asked) == 3 and hugging_face.asked == []


def test_a_changed_model_is_not_used_and_the_original_is(cloudflare, hugging_face, packed):
    cloudflare.files[f"{packed}/model.safetensors"] = WRONG
    hugging_face.gives = RIGHT
    hub.mirror_folder()
    assert [f for _, f, _ in hugging_face.asked] == ["config.json", "tokenizer.json", "model.safetensors"]
    hugging_face.gives = WRONG
    with pytest.raises(hub.WrongFile):
        hub.mirror_folder()


@pytest.mark.parametrize("state", ["loading", "failed", "not_started"])
def test_a_message_is_not_sent_without_the_model_unless_the_person_said_so(undecided, monkeypatch, state):
    from primnox2.kernel import scheduler
    monkeypatch.setattr(mirror, "ensure_model_ready", lambda timeout=0: False)
    monkeypatch.setattr(mirror, "model_status", lambda: state)
    with pytest.raises(gateway.MirrorNotReady) as held:
        gateway._scrub_outbound(SAID)
    code, said, again = scheduler._classify(held.value)
    assert (code, again) == ("privacy_not_ready", True)
    assert "not sent" in said


def test_a_download_that_fails_holds_the_message_and_is_tried_again(undecided, cloudflare, hugging_face, packed, monkeypatch):
    cloudflare.files.clear()
    with pytest.raises(gateway.MirrorNotReady):
        gateway._scrub_outbound(SAID)
    assert mirror.model_status() == "failed"
    asked = len(cloudflare.asked)
    mirror._ensure_model_loading()
    assert len(cloudflare.asked) == asked                                   # not at once
    monkeypatch.setattr(mirror, "RETRY_S", 0.0)
    mirror.ensure_model_ready(5)
    assert len(cloudflare.asked) > asked


def test_who_goes_without_it_has_the_patterns_and_nothing_is_downloaded(undecided, cloudflare, hugging_face, packed):
    parts.choose("mirror", False)
    assert mirror.model_status() == "declined"
    _, sent = gateway._scrub_outbound(SAID)
    assert "riya@example.com" not in str(sent) and "Elm Street" in str(sent)
    assert cloudflare.asked == []


def test_one_can_change_ones_mind(undecided, cloudflare, hugging_face, packed, monkeypatch):
    from primnox2.models import small_deberta
    monkeypatch.setattr(small_deberta, "Finder", lambda folder: folder)
    parts.choose("mirror", False)
    parts.choose("mirror", True)
    assert mirror.ensure_model_ready(5) and mirror.model_status() == "ready"
    parts.choose("mirror", False)
    assert mirror.model_status() == "declined" and mirror._pipeline is None


def test_the_model_is_fetched_as_primnox_opens_and_not_loaded(undecided, cloudflare, hugging_face, packed, monkeypatch):
    from primnox2.models import small_deberta
    monkeypatch.setattr(small_deberta, "Finder", lambda folder: folder)
    mirror.fetch_ahead()
    assert len(cloudflare.asked) == 3
    assert mirror.model_status() == "not_started" and mirror._pipeline is None      # 500 MB of memory nobody asked for
    assert mirror.ensure_model_ready(5) and len(cloudflare.asked) == 3              # the first message has them here


def test_a_message_that_comes_meanwhile_waits_for_the_same_download(undecided, cloudflare, hugging_face, packed, monkeypatch):
    from primnox2.models import small_deberta
    monkeypatch.setattr(small_deberta, "Finder", lambda folder: folder)
    begun, go_on, fetch = threading.Event(), threading.Event(), hub._fetch

    def slowly(*a, **kw):
        begun.set()
        assert go_on.wait(10)
        fetch(*a, **kw)

    monkeypatch.setattr(hub, "_fetch", slowly)
    opening = threading.Thread(target=mirror.fetch_ahead)
    opening.start()
    assert begun.wait(5) and mirror.model_status() == "loading"
    assert mirror.ensure_model_ready(0.3) is False                                  # still held back
    go_on.set()
    assert mirror.ensure_model_ready(5)
    opening.join(5)
    assert len(cloudflare.asked) == 3


def test_opened_before_there_is_a_connection_it_tries_again(undecided, cloudflare, hugging_face, packed, monkeypatch):
    there, cloudflare.files = cloudflare.files, {}
    waited = []

    def pause(seconds):
        waited.append(seconds)
        if len(waited) == 3:
            cloudflare.files = there

    monkeypatch.setattr(mirror, "time", types.SimpleNamespace(sleep=pause, monotonic=mirror.time.monotonic))
    mirror.fetch_ahead((0, 60, 300, 900))
    assert waited == [0, 60, 300]
    assert mirror.model_status() == "not_started" and (parts.folder() / hub.MIRROR).is_dir()


def test_going_without_it_stops_a_download_that_is_on_its_way(undecided, cloudflare, hugging_face, packed, monkeypatch):
    fetch = hub._fetch

    def turned_down_meanwhile(url, to, want, tell):
        parts.write("mirror", False)
        fetch(url, to, want, tell)

    monkeypatch.setattr(hub, "_fetch", turned_down_meanwhile)
    mirror.fetch_ahead((0, 0))
    assert len(cloudflare.asked) == 1 and hugging_face.asked == []
    assert mirror.model_status() == "declined"
    assert [p.name for p in parts.folder().rglob("*") if p.is_file()] == ["choices.json"]


@pytest.mark.parametrize("why", ["the Mirror is off", "it was turned down", "this build carries it"])
def test_nothing_is_fetched_for_who_does_not_need_it(undecided, cloudflare, hugging_face, packed, monkeypatch, why):
    from primnox2.settings import service
    if why == "the Mirror is off":
        monkeypatch.setattr(service, "get", lambda key, default=None: "off" if key == "privacy.mirror_enabled" else default)
    elif why == "it was turned down":
        parts.write("mirror", False)
    else:
        monkeypatch.setattr(mirror, "_carried", lambda: "here")
    mirror.fetch_ahead()
    assert cloudflare.asked == []


def test_what_a_download_left_that_was_cut_off_is_cleared_away(cloudflare, hugging_face, packed):
    import os
    folder = parts.folder() / hub.MIRROR / hub._MIRROR["packed"]
    folder.mkdir(parents=True)
    old, new = folder / "old.part", folder / "new.part"
    for left in (old, new):
        left.write_bytes(b"half of it")
    os.utime(old, (1_000_000_000, 1_000_000_000))
    hub.mirror_folder()
    assert not old.exists() and new.exists()                                        # another Primnox may be writing that one


def test_the_routes_say_and_change_it(undecided, monkeypatch):
    from fastapi.testclient import TestClient
    from primnox2.app import app
    client = TestClient(app, base_url="http://127.0.0.1")
    for part in parts.PARTS:
        said = client.post(f"/parts/{part}", json={"wanted": False}).json()
        assert said[part]["status"] == "declined" and said[part]["bytes"] > 100_000_000
    assert client.get("/parts").json() == said
    assert client.post("/parts/mirror", json={}).status_code == 400
    assert client.post("/parts/other", json={"wanted": True}).status_code == 404


def test_without_the_memory_models_nothing_is_asked_for_and_the_other_choice_stays(cloudflare, hugging_face):
    cloudflare.files[_path()] = RIGHT
    parts.choose("mirror", False)
    parts.choose("memory", False)
    with pytest.raises(hub.NotWanted):
        hub.file(NAME, "model.safetensors")
    assert cloudflare.asked == [] and hugging_face.asked == []
    parts.write("memory", True)
    assert _read(hub.file(NAME, "model.safetensors")) == RIGHT
    assert parts.declined("mirror")


def test_the_model_that_hears_comes_though_the_memory_models_were_turned_down(cloudflare, hugging_face, monkeypatch):
    parts.write("memory", False)
    monkeypatch.setitem(hub.SHA256, hub.HEARING, {hub.HEARING_FILE: hashlib.sha256(RIGHT).hexdigest()})
    cloudflare.files[f"/{hub.HEARING}/{hub.VERSIONS[hub.HEARING]}/{hub.HEARING_FILE}"] = RIGHT
    assert _read(hub.file(hub.HEARING, hub.HEARING_FILE)) == RIGHT


def test_a_choice_nobody_can_read_is_no_choice(tmp_path):
    (tmp_path / "models").mkdir()
    for said in ("", "[]", '{"mirror": true}', "\x00"):
        (tmp_path / "models" / "choices.json").write_text(said, encoding="utf-8")
        assert not parts.declined("mirror")


@pytest.mark.parametrize("name, filename", [(n, f) for n, files in hub.SHA256.items() for f in files]
                         + [("packed", f) for f in hub.MIRROR_PACKED] + [("original", f) for f in hub.MIRROR_ORIGINAL])
def test_every_file_has_its_hash_written_down(name, filename):
    """Read from the list itself, not as the fixtures above change it."""
    written = {**{n: a["files"] for n, a in {**hub._LIST["memory"], **hub._LIST["hearing"]}.items()},
               "packed": hub._MIRROR["files"], "original": hub._MIRROR["original"]}
    assert re.fullmatch(r"[0-9a-f]{64}", written[name][filename]["sha256"]), "run scripts/release/copy_models.py --write-hashes"
