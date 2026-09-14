import { describe, expect, it } from 'vitest';
import { OUTLINE_MIN_SECTIONS, extractOutline, hasStructure, slugForHeading } from '../src/lib/outline';

const STUDY_REPLY = `I've analyzed the document. Here's a complete breakdown.

## Key Concepts

1. String Matching — KMP, Z-Algorithm, Trie
2. Graph Algorithms — Shortest Path, MST

## Diagram

Some prose about the diagram.

## Python Example

\`\`\`python
# Build LPS array
# This is a comment, not a section
def kmp_search(text, pattern):
    pass
\`\`\`

## Practice Questions

1. Implement KMP.
`;

describe('extractOutline', () => {
  it('pulls each heading out in document order', () => {
    const items = extractOutline(STUDY_REPLY, 't1');
    expect(items.map((i) => i.text)).toEqual(['Key Concepts', 'Diagram', 'Python Example', 'Practice Questions']);
  });

  it('ignores "#" comments inside fenced code', () => {
    // The python block above contains two lines starting with "# ". Treating
    // those as sections would put "Build LPS array" in the plan.
    const items = extractOutline(STUDY_REPLY, 't1');
    expect(items.map((i) => i.text)).not.toContain('Build LPS array');
  });

  it('survives an unterminated code fence mid-stream', () => {
    // Replies arrive token by token, so a fence is routinely still open on the
    // last frame. An unclosed fence must not swallow the headings before it.
    const streaming = '## Overview\n\nText\n\n## Code\n\n```python\n# not a heading\ndef f():';
    const items = extractOutline(streaming, 't1');
    expect(items.map((i) => i.text)).toEqual(['Overview', 'Code']);
  });

  it('records heading depth and strips inline markup', () => {
    const items = extractOutline('# One\n## **Two**\n### `Three`', 't1');
    expect(items.map((i) => [i.level, i.text])).toEqual([
      [1, 'One'],
      [2, 'Two'],
      [3, 'Three'],
    ]);
  });

  it('ignores "#" that is not a heading', () => {
    expect(extractOutline('issue #42 is open\n#hashtag\n#', 't1')).toEqual([]);
  });

  it('issues ids that match the ones the renderer emits', () => {
    // MarkdownMessage derives each heading's id from its text with this same
    // helper. If they drift, every jump target in the plan silently misses.
    const items = extractOutline(STUDY_REPLY, 'turn-9');
    expect(items.map((i) => i.id)).toEqual([
      slugForHeading('turn-9', 'Key Concepts'),
      slugForHeading('turn-9', 'Diagram'),
      slugForHeading('turn-9', 'Python Example'),
      slugForHeading('turn-9', 'Practice Questions'),
    ]);
  });

  /* Regression: ids were once the heading's ordinal, assigned by a counter the
     renderer incremented as it drew. A React re-render reran the markdown
     against one closure, so the counter kept climbing — the fourth heading
     rendered as index 7 while the outline still pointed at 3, and every jump
     quietly landed nowhere. Ids must not depend on render count. */
  it('gives the same id no matter how many times it is derived', () => {
    const once = extractOutline(STUDY_REPLY, 't1');
    const twice = extractOutline(STUDY_REPLY, 't1');
    expect(twice.map((i) => i.id)).toEqual(once.map((i) => i.id));
    expect(slugForHeading('t1', 'Practice Questions')).toBe(slugForHeading('t1', 'Practice Questions'));
  });

  it('builds ids that are safe to use as DOM ids', () => {
    expect(slugForHeading('t1', 'Python Example (KMP)!')).toBe('s-t1-python-example-kmp');
    expect(slugForHeading('t1', '???')).toBe('s-t1-section');
  });
});

describe('hasStructure', () => {
  it('treats a sectioned answer as structured', () => {
    expect(hasStructure(extractOutline(STUDY_REPLY, 't1'))).toBe(true);
  });

  it('does not treat prose with one or two headings as a plan', () => {
    const light = extractOutline('## Summary\n\ntext\n\n## Notes\n\nmore', 't1');
    expect(light).toHaveLength(2);
    expect(hasStructure(light)).toBe(false);
  });

  it('does not treat an ordinary chat reply as a plan', () => {
    expect(hasStructure(extractOutline('Sure — a binary search tree is ordered.', 't1'))).toBe(false);
  });

  it('turns on exactly at the threshold', () => {
    const at = Array.from({ length: OUTLINE_MIN_SECTIONS }, (_, i) => `## H${i}`).join('\n');
    const below = Array.from({ length: OUTLINE_MIN_SECTIONS - 1 }, (_, i) => `## H${i}`).join('\n');
    expect(hasStructure(extractOutline(at, 't1'))).toBe(true);
    expect(hasStructure(extractOutline(below, 't1'))).toBe(false);
  });
});
