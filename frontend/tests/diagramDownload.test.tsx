import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

/* Drawing needs the real Mermaid; this checks that a picture can be had wherever a diagram is. */
const read = (f: string) => readFileSync(resolve(process.cwd(), f), 'utf8');

describe('a diagram as a picture', () => {
  it('is offered under it, as PNG and SVG', () => {
    const src = read('src/app/DiagramBlock.tsx');
    expect(src).toContain("save('png')");
    expect(src).toContain("save('svg')");
  });
  it('is offered in an artifact’s Share, where only its source was', () => {
    const src = read('src/app/ArtifactPanel.tsx');
    expect(src).toContain("saveDiagram('png', e.currentTarget)");
    expect(src).toContain("saveDiagram('svg', e.currentTarget)");
  });
  it('that can’t be made is said out loud, not in a tooltip', () => {
    expect(read('src/app/DiagramBlock.tsx')).toContain("sayFailed('Could not make an image of the diagram.')");
  });
});
