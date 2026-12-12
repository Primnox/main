import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const css = readFileSync(resolve(process.cwd(), 'src/styles/contrast.css'), 'utf8');
const main = readFileSync(resolve(process.cwd(), 'src/main.tsx'), 'utf8');

describe('high contrast stylesheet', () => {
  it('is loaded', () => expect(main).toContain("./styles/contrast.css"));
  it('only acts under forced colors, and never sets a font size', () => {
    expect(css).toContain('@media (forced-colors: active)');
    expect(css).not.toMatch(/font-size/);
  });
  it('uses system colors, not hex', () => {
    expect(css).not.toMatch(/#[0-9a-f]{3,6}\b/i);
  });
});
