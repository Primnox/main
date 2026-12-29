"""What Primnox fetches from Hugging Face is one fixed version, never "whatever is there today"."""
import re
from pathlib import Path

import pytest

from primnox2.models import hub

ROOT = Path(hub.__file__).resolve().parents[1]
NAME = "thenlper/gte-small"


class AutoModel:
    asked: list = []
    offline = False

    @classmethod
    def from_pretrained(cls, name, **kw):
        cls.asked.append((name, kw))
        if cls.offline and not kw.get("local_files_only"):
            raise OSError("We couldn't connect to 'https://huggingface.co'")
        return "model"


class AutoTokenizer(AutoModel):
    pass


@pytest.fixture(autouse=True)
def _fresh():
    AutoModel.asked.clear()
    AutoModel.offline = False


def test_a_model_is_asked_for_by_its_hash_and_never_as_a_pickle():
    hub.load(AutoModel, NAME)
    hub.load(AutoTokenizer, NAME)
    assert AutoModel.asked == [(NAME, {"use_safetensors": True, "revision": hub.VERSIONS[NAME]}),
                               (NAME, {"revision": hub.VERSIONS[NAME]})]
    assert all(re.fullmatch(r"[0-9a-f]{40}", v) for v in hub.VERSIONS.values()), "a tag or a branch can be moved"


def test_without_a_connection_the_copy_already_here_is_used():
    AutoModel.offline = True
    assert hub.load(AutoModel, NAME) == "model"
    assert AutoModel.asked[-1] == (NAME, {"use_safetensors": True, "local_files_only": True})


def test_the_copy_in_the_installer_is_read_as_it_is(tmp_path):
    hub.load(AutoModel, str(tmp_path))
    assert AutoModel.asked == [(str(tmp_path), {"use_safetensors": True})]


def test_nothing_in_the_backend_goes_round_it():
    direct = [p.name for p in ROOT.rglob("*.py")
              if p.name != "hub.py" and re.search(r"\.from_pretrained\(|snapshot_download\(|hf_hub_download\(", p.read_text(encoding="utf-8"))]
    assert direct == []


def test_every_model_named_in_the_code_has_a_version():
    from primnox2.memory import embeddings
    from primnox2.privacy import mirror
    from primnox2.tools import retrieval
    assert {embeddings.SEARCH_ENCODER, retrieval.ENCODER, mirror._MODEL_ID, hub.HEARING} == set(hub.VERSIONS)
