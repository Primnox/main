"""Get the memory search models ready for Primnox's own downloads.

    python scripts/release/copy_models.py --out release

fetches each file at its fixed version from Hugging Face, checks it, and lays it
out under release/models/ as the app asks for it (backend/primnox2/models/hub.py),
with the model's licence, its page and where it came from beside it. Upload that
folder (docs/releasing.md). It uploads nothing itself and needs no key.

A file is checked against the SHA-256 in hub.py. With --write-hashes, one that has
none there yet is checked against the id Hugging Face's own list gave for it
(GIT_IDS, read 2026-12-25), and its SHA-256 is written into hub.py.

The Privacy Mirror's model is not copied: it comes inside the installer.
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from primnox2.models import hub  # noqa: E402

HUGGING_FACE = "https://huggingface.co"
LICENCES = Path(__file__).resolve().parent / "model_licences"

# What each model's page says it may be used under. Read 2026-12-25, at the versions in hub.py.
LICENCE = {
    "sentence-transformers/all-MiniLM-L6-v2": (
        "Apache-2.0", "Made from nreimers/MiniLM-L6-H384-uncased, which its page gives under the MIT licence."),
    "thenlper/gte-small": (
        "MIT", "Its page says MIT and names no copyright holder. Paper: arXiv:2308.03281."),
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
}


def git_id(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def fetch(name: str, filename: str) -> bytes:
    url = f"{HUGGING_FACE}/{name}/resolve/{hub.VERSIONS[name]}/{filename}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Primnox"}), timeout=60) as said:
        return said.read()


def notice(name: str) -> str:
    licence, more = LICENCE[name]
    return (f"{name}\n{HUGGING_FACE}/{name}/tree/{hub.VERSIONS[name]}\n\n"
            f"Licence: {licence} (LICENSE.txt). {more}\n"
            "The files are copies, unchanged. The model's own page is README.md.\n")


def write_hash(source: str, name: str, filename: str, sha256: str) -> str:
    """hub.py's text with `filename`'s empty hash filled in, under `name` in SHA256."""
    at = source.index(f'"{name}": {{', source.index("SHA256:"))
    end = source.index("}", at)
    empty = f'"{filename}": ""'
    if empty not in source[at:end]:
        raise ValueError(f"no empty line for {filename} of {name} in hub.py")
    return source[:at] + source[at:end].replace(empty, f'"{filename}": "{sha256}"') + source[end:]


def main(argv: "list[str] | None" = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--write-hashes", action="store_true", help="Fill in what hub.py has no SHA-256 for yet.")
    args = parser.parse_args(argv)

    new: "list[tuple[str, str, str]]" = []
    for name, files in hub.SHA256.items():
        if name not in LICENCE:
            print(f"{name} has no licence written here. Read its page first.", file=sys.stderr)
            return 1
        folder = args.out / "models" / name / hub.VERSIONS[name]
        folder.mkdir(parents=True, exist_ok=True)
        for filename in [*files, "README.md"]:
            data, want = fetch(name, filename), files.get(filename)
            sha256, known = hashlib.sha256(data).hexdigest(), GIT_IDS[name].get(filename)
            if not want and filename in files and not args.write_hashes:
                print(f"hub.py has no SHA-256 for {filename} of {name}: run this with --write-hashes", file=sys.stderr)
                return 1
            if (sha256 != want) if want else (git_id(data) != known):
                print(f"{filename} of {name} is not the file it should be. Nothing more was copied.", file=sys.stderr)
                return 1
            if not want and filename in files:
                new.append((name, filename, sha256))
            (folder / filename).write_bytes(data)
            print(f"{sha256}  {name}/{filename}")
        shutil.copyfile(LICENCES / f"{LICENCE[name][0]}.txt", folder / "LICENSE.txt")
        (folder / "NOTICE.txt").write_text(notice(name), encoding="utf-8", newline="\n")
    if new:
        at = Path(hub.__file__)
        source = at.read_text(encoding="utf-8")
        for one in new:
            source = write_hash(source, *one)
        at.write_text(source, encoding="utf-8", newline="\n")
        print(f"wrote {len(new)} hashes into {at}: commit it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
