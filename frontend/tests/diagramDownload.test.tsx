import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';

/* Drawing needs the real Mermaid; this checks the control is wired to SVG. */
describe('diagram download', () => {
  it('offers the drawn SVG as a file', () => {
    const src = readFileSync(resolve(process.cwd(), 'src/app/DiagramBlock.tsx'), 'utf8');
    expect(src).toContain("saveArtifact('Diagram', 'svg', null, drawn)");
    expect(src).toContain('Download diagram as SVG');
  });
});
