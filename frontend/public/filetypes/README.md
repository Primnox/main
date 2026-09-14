# File-type icons

Icons for file kinds shown in Library and the chat Context panel's Files tab.

**Source:** [Icons8](https://icons8.com) — "Color" icon set, 96px PNG.

Vendored rather than hotlinked, and covered by the same Icons8 attribution
already rendered under Settings > About. See `../integrations/README.md` for
the full licensing note — it applies to these files too.

| File          | Maps to `kind`          |
| ------------- | ----------------------- |
| `pdf.png`     | PDF                     |
| `markdown.png`| Markdown                |
| `word.png`    | Word                    |
| `image.png`   | Image                   |
| `python.png`  | Python                  |
| `csv.png`     | Spreadsheet             |
| `zip.png`     | Archive                 |
| `file.png`    | fallback for any other  |

`word.png` is Icons8's `microsoft-word-2019`, renamed to match the `kind`
value it serves. The mapping itself lives in `src/app/fileIcons.ts`.
