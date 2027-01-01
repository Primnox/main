# Third-party notice

This skill is the **pptx** skill by Anthropic, licensed under the Apache
License, Version 2.0 (`LICENSE.txt`).

Changes made for Primnox:

- `SKILL.md` — the frontmatter is rewritten in Primnox's format (`name`,
  `description`, `triggers`), and a "Running this skill in Primnox" section is
  added at the top. The rest of the file is unchanged.
- `scripts/` — unchanged.

Other Primnox files that use material from this skill:

- `backend/primnox2/tools/pptx_text.py` — adapted from `scripts/slide_text.py`.
- `backend/primnox2/sandbox/doc_themes.py` — the topic palettes take their
  colours from the skill's palette table, and the builder's design rules follow
  the skill's guidance.
- `backend/primnox2/sandbox/node_vendor/` — `pptxgenjs` and its dependencies,
  each under its own licence (see each package's LICENSE file).
  `pptxgenjs/primnox.js`, and the line in its package.json that names it, are
  Primnox's own.
