"""Get the models ready for Primnox's own downloads.

    python scripts/release/copy_models.py --out release

fetches each file at its fixed version from Hugging Face, checks it, and lays it
out under release/models/ as the app asks for it (backend/primnox2/models/hub.py),
with the model's licence, its page and where it came from beside it. Upload that
folder (docs/releasing.md). It uploads nothing itself and needs no key.

The Privacy Mirror's model is packed to half its size on the way, so it needs the
backend's venv (numpy, safetensors).

A file is checked against the SHA-256 in backend/primnox2/models/files.json. With
--write-hashes, one that has none there yet is checked against the id Hugging
Face's own list gave for it (GIT_IDS, read 2026-12-25), and its SHA-256 and size
are written into that file.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from primnox2.models import hub  # noqa: E402

HUGGING_FACE = "https://huggingface.co"
LIST = Path(hub.__file__).parent / "files.json"
LICENCES = Path(__file__).resolve().parent / "model_licences"

# What each model's page says it may be used under. Read 2026-12-25, at the versions in files.json.
LICENCE = {
    "sentence-transformers/all-MiniLM-L6-v2": (
        "Apache-2.0", "Made from nreimers/MiniLM-L6-H384-uncased, which its page gives under the MIT licence."),
    "thenlper/gte-small": (
        "MIT", "Its page says MIT and names no copyright holder. Paper: arXiv:2308.03281."),
    "ggerganov/whisper.cpp": (
        "MIT", "OpenAI's Whisper, base, in the form whisper.cpp reads. Copyright (c) 2022 OpenAI."),
    "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2": (
        "CC-BY-NC-4.0", "By Isotonic, made from microsoft/deberta-v3-base. Not for commercial use."),
}

# git's own id of a file: the SHA-1 of "blob <size>\0" and its bytes.
GIT_IDS = {
    "sentence-transformers/all-MiniLM-L6-v2": {
        "config.json": "72b987fd805cfa2b58c4c8c952b274a11bfd5a00",
        "tokenizer.json": "cb202bfe2e3c98645018a6d12f182a434c9d3e02",
        "README.md": "44af2e3b0fa3a0b6239e48422972bf755f28fde0",
    },
    "thenlper/gte-small": {
        "config.json": "bcc565b3b20a79e17f048e97717303f26ea833e5",
        "tokenizer.json": "c17ed520ed8438736732a54957a69306b8822215",
        "README.md": "a63a40dd837769f330d2c27995a95d9ed549e587",
    },
    "ggerganov/whisper.cpp": {
        "README.md": "bb0749e3c17cdf1d040a7e95fbf45610a212ec0a",
    },
    "Isotonic/deberta-v3-base_finetuned_ai4privacy_v2": {
        "config.json": "f3881e594c9e492c99aa26131a0a880fe0624f72",
        "tokenizer.json": "f9bbf3fa0b51e2c1d9c2bf284e3de29c542720c7",
        "README.md": "19b6f1c635957e1c879b12b1e6e3db74a8bcbafc",
    },
}


def git_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def fetch(name: str, filename: str) -> bytes:
    url = f"{HUGGING_FACE}/{name}/resolve/{hub.VERSIONS[name]}/{filename}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Primnox"}), timeout=60) as said:
        return said.read()


def notice(name: str, packed: bool = False) -> str:
    licence, more = LICENCE[name]
    return (f"{name}\n{HUGGING_FACE}/{name}/tree/{hub.VERSIONS[name]}\n\n"
            f"Licence: {licence} (LICENSE.txt). {more}\n"
            + ("Changed: the weights are stored as 16-bit numbers in place of 32-bit ones, and config.json says so.\n" if packed
               else "The files are copies, unchanged.\n")
            + "The model's own page is README.md.\n")


class Wrong(ValueError):
    """A file isn't what it should be, or can't be checked."""


def checked(name: str, filename: str, about: "dict | None", write: bool) -> bytes:
    """The file from Hugging Face, if it is the right one. An empty hash in `about` is filled in when `write`."""
    data = fetch(name, filename)
    sha256, known = hashlib.sha256(data).hexdigest(), GIT_IDS[name].get(filename)
    want = about["sha256"] if about else ""
    if about and not want and not write:
        raise Wrong(f"files.json has no SHA-256 for {filename} of {name}: run this with --write-hashes")
    if (sha256 != want) if want else (git_id(data) != known):
        raise Wrong(f"{filename} of {name} is not the file it should be. Nothing more was copied.")
    if about:
        about.update(bytes=len(data), sha256=sha256)
    print(f"{sha256}  {name}/{filename}")
    return data


def lay_out(name: str, version: str, files: dict, write: bool, out: Path, packed: "dict | None" = None) -> None:
    if name not in LICENCE:
        raise Wrong(f"{name} has no licence written here. Read its page first.")
    folder = out / "models" / name / version
    folder.mkdir(parents=True, exist_ok=True)
    for filename in [*files, "README.md"]:
        (folder / filename).write_bytes(checked(name, filename, files.get(filename), write))
    if packed is not None:
        from fetch_pii_model import pack
        pack(folder)
        for filename, about in packed.items():
            data = (folder / filename).read_bytes()
            sha256 = hashlib.sha256(data).hexdigest()
            if not write and sha256 != about["sha256"]:
                raise Wrong(f"{filename} of {name} came out differently packed than files.json says. If it is new, "
                            "run this with --write-hashes and upload what it wrote.")
            about.update(bytes=len(data), sha256=sha256)
            print(f"{sha256}  {name}/{filename} (packed)")
    licence = LICENCES / f"{LICENCE[name][0]}.txt"
    shutil.copyfile(licence, folder / "LICENSE.txt")
    (folder / "NOTICE.txt").write_text(notice(name, packed is not None), encoding="utf-8", newline="\n")


def main(argv: "list[str] | None" = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--write-hashes", action="store_true", help="Fill in what files.json has no SHA-256 for yet.")
    args = parser.parse_args(argv)

    before = LIST.read_text(encoding="utf-8")
    said = json.loads(before)
    try:
        for name, about in {**said["memory"], **said["hearing"]}.items():
            lay_out(name, about["version"], about["files"], args.write_hashes, args.out)
        for name, about in said["mirror"].items():
            lay_out(name, about["packed"], about["original"], args.write_hashes, args.out, packed=about["files"])
    except Wrong as exc:
        print(exc, file=sys.stderr)
        return 1
    after = as_written(said)
    if after != before:
        LIST.write_text(after, encoding="utf-8", newline="\n")
        print(f"wrote new hashes into {LIST}: commit it")
    return 0


def as_written(said: dict) -> str:
    """files.json's own form: one file to a line."""
    text = json.dumps(said, indent=2, ensure_ascii=False)
    return re.sub(r'\{\s+("bytes": \d+),\s+("sha256": "[0-9a-f]*")\s+\}', r"{\1, \2}", text) + "\n"


if __name__ == "__main__":
    sys.exit(main())
