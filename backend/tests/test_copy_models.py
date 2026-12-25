"""scripts/release/copy_models.py: what goes to Primnox's own downloads is what Hugging Face has, with its licence."""
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "release"))

import copy_models as cm  # noqa: E402
from primnox2.models import hub  # noqa: E402

NAME = "thenlper/gte-small"


@pytest.fixture
def files(monkeypatch, tmp_path):
    """One model of three small files; hub.py is a copy, so that nothing here can change the real one."""
    there = {"config.json": b"{}", "model.safetensors": b"numbers", "README.md": b"license: mit"}
    copy = tmp_path / "hub.py"
    copy.write_text('SHA256: "x" = {\n    "%s": {\n        "config.json": "",\n    },\n}\n' % NAME, encoding="utf-8")
    monkeypatch.setattr(hub, "__file__", str(copy))
    monkeypatch.setattr(hub, "SHA256", {NAME: {"config.json": "", "model.safetensors": hashlib.sha256(b"numbers").hexdigest()}})
    monkeypatch.setattr(cm, "GIT_IDS", {NAME: {f: cm.git_id(there[f]) for f in ("config.json", "README.md")}})
    monkeypatch.setattr(cm, "fetch", lambda name, filename: there[filename])
    return there


def test_the_folder_is_what_the_app_asks_for_with_the_licence_beside_it(files, tmp_path):
    assert cm.main(["--out", str(tmp_path / "out"), "--write-hashes"]) == 0
    folder = tmp_path / "out" / "models" / NAME / hub.VERSIONS[NAME]
    assert {p.name for p in folder.iterdir()} == {*files, "LICENSE.txt", "NOTICE.txt"}
    assert "MIT License" in (folder / "LICENSE.txt").read_text(encoding="utf-8")
    assert f'"config.json": "{hashlib.sha256(b"{}").hexdigest()}"' in Path(hub.__file__).read_text(encoding="utf-8")


@pytest.mark.parametrize("filename", ["config.json", "model.safetensors"])
def test_a_changed_file_is_neither_copied_nor_written_down(files, tmp_path, filename):
    files[filename] = b"changed"
    assert cm.main(["--out", str(tmp_path / "out"), "--write-hashes"]) == 1
    assert not list((tmp_path / "out").rglob(filename))
    assert '"config.json": ""' in Path(hub.__file__).read_text(encoding="utf-8")


def test_without_a_hash_it_says_what_to_do(files, tmp_path, capsys):
    assert cm.main(["--out", str(tmp_path / "out")]) == 1
    assert "--write-hashes" in capsys.readouterr().err


def test_every_model_we_copy_has_its_licence_and_the_mirrors_is_not_one():
    from primnox2.privacy import mirror
    assert mirror._MODEL_ID not in cm.LICENCE
    for licence, _ in cm.LICENCE.values():
        assert (cm.LICENCES / f"{licence}.txt").is_file()
