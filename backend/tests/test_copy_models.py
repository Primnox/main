"""scripts/release/copy_models.py: what goes to Primnox's own downloads is what Hugging Face has, with its licence."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from safetensors.numpy import load, save

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "release"))

import copy_models as cm  # noqa: E402

SMALL, MIRROR = "thenlper/gte-small", "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def files(monkeypatch, tmp_path):
    """Two models of small files, with a list of their own: nothing here can change the real one."""
    numbers = save({"w": np.ones((4, 4), np.float32)})
    there = {"config.json": b"{}", "tokenizer.json": b"words", "model.safetensors": numbers, "README.md": b"license: mit"}
    entry = lambda name, known="": {"bytes": 0, "sha256": known}                                   # noqa: E731
    said = {"cloudflare": "x",
            "memory": {SMALL: {"version": "v1", "files": {"config.json": entry(0), "model.safetensors": entry(0, sha(numbers))}}},
            "hearing": {},
            "mirror": {MIRROR: {"version": "v2", "packed": "v2-fp16", "files": {f: entry(0) for f in list(there)[:3]},
                                "original": {"config.json": entry(0), "tokenizer.json": entry(0),
                                             "model.safetensors": entry(0, sha(numbers))}}}}
    monkeypatch.setattr(cm, "LIST", tmp_path / "files.json")
    cm.LIST.write_text(cm.as_written(said), encoding="utf-8")
    monkeypatch.setattr(cm, "GIT_IDS", {n: {f: cm.git_id(d) for f, d in there.items() if f != "model.safetensors"} for n in (SMALL, MIRROR)})
    monkeypatch.setattr(cm, "fetch", lambda name, filename: there[filename])
    return there


def test_the_folders_are_what_the_app_asks_for_with_the_licence_beside_them(files, tmp_path):
    out = tmp_path / "out"
    assert cm.main(["--out", str(out), "--write-hashes"]) == 0
    small, mirror = out / "models" / SMALL / "v1", out / "models" / MIRROR / "v2-fp16"
    assert {p.name for p in small.iterdir()} == {"config.json", "model.safetensors", "README.md", "LICENSE.txt", "NOTICE.txt"}
    assert "MIT License" in (small / "LICENSE.txt").read_text(encoding="utf-8")
    assert "NonCommercial" in (mirror / "LICENSE.txt").read_text(encoding="utf-8")
    assert "16-bit" in (mirror / "NOTICE.txt").read_text(encoding="utf-8")
    said = json.loads(cm.LIST.read_text(encoding="utf-8"))
    for folder, listed in ((small, said["memory"][SMALL]["files"]), (mirror, said["mirror"][MIRROR]["files"])):
        for name, about in listed.items():
            data = (folder / name).read_bytes()
            assert about == {"bytes": len(data), "sha256": sha(data)}
    assert load((mirror / "model.safetensors").read_bytes())["w"].dtype == np.float16
    # A second time, with everything written down, it finds the same and changes nothing.
    before = cm.LIST.read_bytes()
    assert cm.main(["--out", str(tmp_path / "again")]) == 0
    assert cm.LIST.read_bytes() == before


@pytest.mark.parametrize("filename", ["config.json", "model.safetensors"])
def test_a_changed_file_is_neither_copied_nor_written_down(files, tmp_path, filename):
    before = cm.LIST.read_bytes()
    files[filename] = b"changed"
    assert cm.main(["--out", str(tmp_path / "out"), "--write-hashes"]) == 1
    assert not list((tmp_path / "out").rglob(filename))
    assert cm.LIST.read_bytes() == before


def test_without_a_hash_it_says_what_to_do(files, tmp_path, capsys):
    assert cm.main(["--out", str(tmp_path / "out")]) == 1
    assert "--write-hashes" in capsys.readouterr().err


def test_every_model_we_copy_has_its_licence_and_the_list_keeps_its_form():
    from primnox2.models import hub
    text = (Path(hub.__file__).parent / "files.json").read_text(encoding="utf-8")
    said = json.loads(text)
    assert cm.as_written(said) == text
    assert set(cm.LICENCE) == set(cm.GIT_IDS) == {*said["memory"], *said["hearing"], *said["mirror"]}
    for licence, _ in cm.LICENCE.values():
        assert (cm.LICENCES / f"{licence}.txt").is_file()
