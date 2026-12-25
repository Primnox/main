"""The memory search models come from Cloudflare, then from Hugging Face, and are used only when they are
exactly the files whose SHA-256 is written in models/hub.py."""
import hashlib
import http.server
import re
import sys
import threading
import types

import pytest

from primnox2.models import gateway, hub
from primnox2.privacy import mirror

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


def test_the_privacy_mirrors_model_is_never_asked_of_cloudflare(cloudflare, hugging_face):
    assert mirror._MODEL_ID not in hub.SHA256
    hugging_face.gives = RIGHT                      # a copy run from source, without the installer's
    hub.file(mirror._MODEL_ID, "config.json")
    assert cloudflare.asked == []


def test_a_message_waits_for_the_mirror_and_is_not_sent_without_it(monkeypatch):
    from primnox2.kernel import scheduler
    monkeypatch.setattr(mirror, "_pipeline", None)
    monkeypatch.setattr(mirror, "_model_failed", False)
    monkeypatch.setattr(mirror, "_model_loading", True)                     # as while it downloads
    monkeypatch.setattr(mirror, "ensure_model_ready", lambda timeout=0: False)
    with pytest.raises(gateway.MirrorNotReady) as held:
        gateway._scrub_outbound([{"role": "user", "content": "Riya lives at 4 Elm Street"}])
    code, said, again = scheduler._classify(held.value)
    assert (code, again) == ("privacy_not_ready", True)
    assert "not sent" in said


@pytest.mark.parametrize("name, filename", [(n, f) for n, files in hub.SHA256.items() for f in files])
def test_every_file_has_its_hash_written_down(name, filename):
    """Read as the module was written, not as the fixture above changes it."""
    import ast
    from pathlib import Path
    tree = ast.parse(Path(hub.__file__).read_text(encoding="utf-8"))
    [written] = [ast.literal_eval(n.value) for n in tree.body
                 if isinstance(n, ast.AnnAssign) and getattr(n.target, "id", "") == "SHA256"]
    assert re.fullmatch(r"[0-9a-f]{64}", written[name][filename]), "run scripts/release/copy_models.py --write-hashes"
