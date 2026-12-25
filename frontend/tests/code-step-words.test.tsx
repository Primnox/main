import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { toolInfo } from '../src/app/settings/toolInfo';

/* A step in a Code session said "artifact create": the tool's name with the underscore taken out. */
describe('the words of a step', () => {
  it('are words for every tool a Code session can call', () => {
    const python = readFileSync('../backend/primnox2/coding/tools.py', 'utf8');
    const names = [...python.matchAll(/_spec\(name="(code_\w+)"/g)].map((m) => m[1]!);
    expect(names.length).toBeGreaterThan(12);
    const view = readFileSync('src/app/views/CodeView.tsx', 'utf8');
    for (const name of [...names, 'artifact_create', 'artifact_update', 'web_search', 'read_skill']) {
      const own = view.includes(`case '${name}'`) || name === 'code_plan';
      const label = toolInfo(name).label;
      expect(own || (/^[A-Z]/.test(label) && !label.includes('_') && label.toLowerCase() !== name.replace(/_/g, ' ')), `${name}: ${label}`).toBe(true);
    }
  });
});
