/* The web gives its model the desktop's own skills (src/web/skills.ts). */
import { describe, expect, it } from 'vitest';
import { pick, SKILLS, skillPrompt } from '../src/web/skills';

const names = (t: string) => pick(t).map((s) => s.name);
describe('skills on the web', () => {
  it('reads every one whole', () => {
    expect(SKILLS.map((s) => s.name)).toEqual(['ui-design', 'backend-building', 'diagrams']);
    for (const s of SKILLS) {
      expect(s.triggers.length).toBeGreaterThan(5);
      expect(s.body.length).toBeGreaterThan(900);
      // The web has none of the desktop's tools.
      expect(s.body).not.toMatch(/run_python|create_workspace|artifact_create|read_skill/);
    }
  });
  it.each([
    ['Build a calculator for tips', ['ui-design']],
    ['make it look better', ['ui-design']],
    ['write a REST API for bookings', ['backend-building']],
    ['build a full stack app for a library', ['ui-design', 'backend-building']],
    ['draw a flowchart of signing in', ['diagrams']],
    ['what is the capital of Peru', []],
    ['explain recursion', []],
    ['suit yourself', []],
  ])('%s', (text, want) => expect(names(text)).toEqual(want));
  it('goes by Jev when the words name no page', () => {
    expect(skillPrompt('something to track my water')).toBe('');
    expect(skillPrompt('something to track my water', true)).toContain('Designing a screen');
    expect(skillPrompt('write a poem about rain', true)).toBe('');
  });
});
