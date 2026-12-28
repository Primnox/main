"""Write `latest.json`, the file installed copies of Primnox ask for updates,
once for each place they ask (frontend/src-tauri/tauri.conf.json,
`plugins.updater`):

    cloudflare/latest.json   https://downloads.primnox.workers.dev/latest.json
    github/latest.json       https://github.com/Primnox/public/releases/latest/download/latest.json

They are the same but for the installer's address: each names the copy in its
own place, so that when one place is down the other needs nothing from it.
GitHub serves its path from whichever release is marked latest, so that file is
uploaded with every release. In both places it goes up last, after the
installer it points at.

    python scripts/release/update_manifest.py \\
        --installer frontend/src-tauri/target/release/bundle/nsis/Primnox_2.0.1_x64-setup.exe \\
        --version 2.0.1 --tag v2.0.1 --out-dir release

The signature is the `.sig` the Tauri bundler writes beside the installer when
`TAURI_SIGNING_PRIVATE_KEY` is set. The app checks it against its built-in
public key before installing anything, so a wrong or missing one fails here
rather than on every tester's machine.

Release notes come from the annotated tag's message (`git tag -a v2.0.1`),
or, when the tag has none, from the commit subjects since the previous tag.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = "Primnox/public"
CLOUDFLARE = "https://downloads.primnox.workers.dev"
# Semantic versions only: the updater compares them, and "2.0.1b" would not parse.
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
# More than a tester reads in an update dialog.
NOTES_MAX_LINES = 40


def asset_url(repo: str, tag: str, installer: Path) -> str:
    # GitHub stores an uploaded asset's spaces as dots.
    return f"https://github.com/{repo}/releases/download/{tag}/{installer.name.replace(' ', '.')}"


def cloudflare_url(tag: str, installer: Path) -> str:
    # Named as on GitHub, so that one file goes to both.
    return f"{CLOUDFLARE}/releases/{tag}/{installer.name.replace(' ', '.')}"


def manifest(version: str, signature: str, url: str, notes: str, published: datetime) -> dict:
    if not SEMVER.match(version):
        raise ValueError(f"{version!r} is not a semantic version like 2.0.1 or 2.0.1-beta.1")
    signature = signature.strip()
    if not signature:
        raise ValueError("the installer's .sig is empty: was TAURI_SIGNING_PRIVATE_KEY set for the build?")
    platform = {"signature": signature, "url": url}
    return {
        "version": version,
        "notes": notes.strip(),
        "pub_date": published.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        # The plain key is what the updater looks for; the -nsis one is its
        # installer-specific fallback, kept so either lookup finds it.
        "platforms": {"windows-x86_64": platform, "windows-x86_64-nsis": platform},
    }


def _git(*args: str) -> str:
    done = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else ""


def notes_from_git(tag: str) -> str:
    # %(contents) of a lightweight tag is the commit's message; only an
    # annotated tag's own message counts as notes.
    if _git("cat-file", "-t", tag) == "tag":
        # subject and body, without a signed tag's signature block
        message = _git("tag", "-l", "--format=%(contents:subject)%0a%0a%(contents:body)", tag)
        if message:
            return message
    previous = _git("describe", "--tags", "--abbrev=0", f"{tag}^")
    span = f"{previous}..{tag}" if previous else tag
    subjects = _git("log", span, "--no-merges", "--format=- %s").splitlines()
    if not subjects:
        return ""
    shown = subjects[:NOTES_MAX_LINES]
    if len(subjects) > len(shown):
        shown.append(f"- and {len(subjects) - len(shown)} more changes")
    return "\n".join(shown)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--installer", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--repo", default=REPO)
    parser.add_argument("--notes-file", type=Path, help="Notes to use instead of the tag's.")
    parser.add_argument("--out-dir", type=Path, required=True,
                        help="Gets cloudflare/latest.json and github/latest.json.")
    args = parser.parse_args(argv)

    if args.version not in args.installer.name:
        print(f"{args.installer.name} is not the installer for {args.version}", file=sys.stderr)
        return 1
    sig = args.installer.with_name(args.installer.name + ".sig")
    if not sig.is_file():
        print(f"no signature beside the installer: {sig}", file=sys.stderr)
        return 1
    notes = (args.notes_file.read_text(encoding="utf-8") if args.notes_file
             else notes_from_git(args.tag))
    published, signature = datetime.now(timezone.utc), sig.read_text(encoding="utf-8")
    urls = {"cloudflare": cloudflare_url(args.tag, args.installer),
            "github": asset_url(args.repo, args.tag, args.installer)}
    try:
        written = {place: manifest(args.version, signature, url, notes, published) for place, url in urls.items()}
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 1
    for place, data in written.items():
        out = args.out_dir / place / "latest.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {out} for {args.version}: {urls[place]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
