"""The update manifest (scripts/release/update_manifest.py) that installed
copies of Primnox read to find a new version. A wrong one strands every
tester on the build they have, so its checks run here rather than on release
day."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "release"))

import update_manifest as um  # noqa: E402

WHEN = datetime(2026, 9, 26, 6, 30, tzinfo=timezone.utc)


def test_the_manifest_has_what_the_updater_reads():
    data = um.manifest("2.0.1", "c2ln\n", "https://example.test/Primnox_2.0.1_x64-setup.exe", " notes \n", WHEN)
    assert data["version"] == "2.0.1"
    assert data["notes"] == "notes"
    assert data["pub_date"] == "2026-09-26T06:30:00Z"
    win = data["platforms"]["windows-x86_64"]
    assert win == {"signature": "c2ln", "url": "https://example.test/Primnox_2.0.1_x64-setup.exe"}
    assert data["platforms"]["windows-x86_64-nsis"] == win


@pytest.mark.parametrize("version", ["2.0.1", "2.0.0-alpha.1", "2.1.0-beta", "3.0.0+build.7"])
def test_semantic_versions_are_accepted(version):
    assert um.manifest(version, "c2ln", "u", "", WHEN)["version"] == version


@pytest.mark.parametrize("version", ["v2.0.1", "2.0", "2.0.1b", ""])
def test_a_version_the_updater_cannot_compare_is_refused(version):
    with pytest.raises(ValueError, match="semantic version"):
        um.manifest(version, "c2ln", "u", "", WHEN)


def test_an_empty_signature_is_refused():
    with pytest.raises(ValueError, match="TAURI_SIGNING_PRIVATE_KEY"):
        um.manifest("2.0.1", " \n", "u", "", WHEN)


def test_the_asset_url_is_the_release_download():
    url = um.asset_url("Primnox/public", "v2.0.1", Path("x/Primnox_2.0.1_x64-setup.exe"))
    assert url == "https://github.com/Primnox/public/releases/download/v2.0.1/Primnox_2.0.1_x64-setup.exe"
    assert um.asset_url("o/r", "v1", Path("A B_1_x64-setup.exe")).endswith("/A.B_1_x64-setup.exe")


def _installer(tmp_path: Path, version: str = "2.0.1", sig: str | None = "c2lnbmF0dXJl") -> Path:
    exe = tmp_path / f"Primnox_{version}_x64-setup.exe"
    exe.write_bytes(b"MZ")
    if sig is not None:
        exe.with_name(exe.name + ".sig").write_text(sig, encoding="utf-8")
    return exe


def test_writes_one_latest_json_for_each_place_pointing_at_its_own_installer(tmp_path):
    notes = tmp_path / "notes.md"
    notes.write_text("Fixes sign-in.", encoding="utf-8")
    out = tmp_path / "out"
    code = um.main(["--installer", str(_installer(tmp_path)), "--version", "2.0.1", "--tag", "v2.0.1",
                    "--notes-file", str(notes), "--out-dir", str(out)])
    assert code == 0
    said = {place: json.loads((out / place / "latest.json").read_text(encoding="utf-8")) for place in ("cloudflare", "github")}
    urls = {place: {p.pop("url") for p in data["platforms"].values()} for place, data in said.items()}
    assert urls == {
        "cloudflare": {"https://downloads.primnox.workers.dev/releases/v2.0.1/Primnox_2.0.1_x64-setup.exe"},
        "github": {"https://github.com/Primnox/public/releases/download/v2.0.1/Primnox_2.0.1_x64-setup.exe"}}
    # The rest is the same, the signature above all: it is one installer in two places.
    assert said["cloudflare"] == said["github"]
    assert said["github"]["notes"] == "Fixes sign-in."
    assert said["github"]["platforms"]["windows-x86_64"] == {"signature": "c2lnbmF0dXJl"}


def test_the_app_asks_where_the_manifests_are_put():
    root = Path(__file__).resolve().parents[2]
    config = json.loads((root / "frontend/src-tauri/tauri.conf.json").read_text(encoding="utf-8"))
    from primnox2.models import hub
    assert config["plugins"]["updater"]["endpoints"] == [
        f"{um.CLOUDFLARE}/latest.json", f"https://github.com/{um.REPO}/releases/latest/download/latest.json"]
    assert hub.CLOUDFLARE == f"{um.CLOUDFLARE}/models"


def test_an_installer_without_its_sig_writes_nothing(tmp_path):
    out = tmp_path / "out"
    assert um.main(["--installer", str(_installer(tmp_path, sig=None)), "--version", "2.0.1",
                    "--tag", "v2.0.1", "--notes-file", str(tmp_path / "none"), "--out-dir", str(out)]) == 1
    assert not out.exists()


def test_the_installer_must_be_the_version_being_released(tmp_path):
    out = tmp_path / "out"
    assert um.main(["--installer", str(_installer(tmp_path, version="2.0.0")), "--version", "2.0.1",
                    "--tag", "v2.0.1", "--out-dir", str(out)]) == 1
    assert not out.exists()


def _repo(tmp_path: Path) -> Path:
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    git("init", "-q")
    git("config", "user.email", "t@example.test")
    git("config", "user.name", "t")
    for subject in ("fix: one", "feat: two"):
        (tmp_path / "f").write_text(subject, encoding="utf-8")
        git("add", "f")
        git("commit", "-qm", subject)
    return tmp_path


def test_notes_are_the_annotated_tags_message(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    subprocess.run(["git", "tag", "-a", "v2.0.1", "-m", "Sign-in fixed\n\nAnd faster startup."],
                   cwd=repo, check=True)
    monkeypatch.chdir(repo)
    assert um.notes_from_git("v2.0.1") == "Sign-in fixed\n\nAnd faster startup."


def test_a_lightweight_tag_gets_the_commit_subjects(tmp_path, monkeypatch):
    repo = _repo(tmp_path)
    subprocess.run(["git", "tag", "v2.0.1"], cwd=repo, check=True)
    monkeypatch.chdir(repo)
    assert um.notes_from_git("v2.0.1") == "- feat: two\n- fix: one"
