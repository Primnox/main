#!/usr/bin/env bash
# Puts together what runs on Lambda (handler.py): build/files.zip. Needs Python 3.13 with pip, and nothing of AWS.
set -euo pipefail
cd "$(dirname "$0")"
OUT="${OUT:-build}"
rm -rf "$OUT/files" "$OUT/files.zip"
mkdir -p "$OUT/files"
python3 -m pip install -q --disable-pip-version-check --platform manylinux2014_x86_64 --platform manylinux_2_28_x86_64 --implementation cp --python-version 3.13 --only-binary=:all: --target "$OUT/files" -r requirements.txt
# Lambda takes 250 MB unpacked. Tests, headers and programs are of no use there.
find "$OUT/files" -type d \( -name tests -o -name test -o -name __pycache__ -o -name include -o -name bin \) -prune -exec rm -r {} +
find "$OUT/files" -name '*.pyi' -delete -o -name '*.pyx' -delete -o -name '*.a' -delete
cp handler.py "$OUT/files/"
cp ../../../backend/primnox2/sandbox/doc_themes.py "$OUT/files/primnox_docs.py"
# What its PDFs write Indian languages with: the same files as in the browser, by the same list.
python3 fonts.py "$OUT/files/fonts"
# Compiled here: the folder can't be written to there, and each script would do it again.
python3 -m compileall -q --invalidation-mode unchecked-hash "$OUT/files" || true
(cd "$OUT/files" && python3 -c "import shutil; shutil.make_archive('../files', 'zip', '.')")
du -sm "$OUT/files" "$OUT/files.zip"
