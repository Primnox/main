import { describe, expect, it } from 'vitest';
import { startIdeas } from '../src/app/code/startIdeas';

const repo = (files: number, extra: object = {}) => ({
  repo: true as const, branch: 'main', ahead: 0, behind: 0, truncated: false,
  files: Array.from({ length: files }, (_, i) => ({ path: `f${i}.ts`, status: 'modified', code: ' M' })),
  ...extra,
});
const keys = (f: Parameters<typeof startIdeas>[0]) => startIdeas(f).map((i) => i.key);

describe('what a new Code session offers first', () => {
  it('offers to review and commit only when something is uncommitted, and says how much', () => {
    const ideas = startIdeas({ git: repo(3), instructions: 'PRIMNOX.md', hasTests: false });
    expect(ideas[0]).toMatchObject({ key: 'review', why: '3 files changed on main' });
    expect(ideas.map((i) => i.key)).toContain('commit');
    expect(keys({ git: repo(0), instructions: 'PRIMNOX.md', hasTests: false })).not.toContain('review');
  });

  it('offers a pull request description for a clean branch that is ahead', () => {
    expect(startIdeas({ git: repo(0, { ahead: 2 }), instructions: 'x', hasTests: false })[0]).toMatchObject({ key: 'pr', why: '2 commits not pushed yet' });
  });

  it('offers tests only where there are tests, and PRIMNOX.md only where there is none', () => {
    expect(keys({ git: null, instructions: null, hasTests: true })).toEqual(['test', 'init', 'explain']);
    expect(keys({ git: null, instructions: 'PRIMNOX.md', hasTests: false })).toEqual(['explain']);
  });

  it('never offers more than four, and every idea has a prompt', () => {
    const ideas = startIdeas({ git: repo(5, { truncated: true }), instructions: null, hasTests: true });
    expect(ideas).toHaveLength(4);
    expect(ideas[0].why).toBe('5+ files changed on main');
    expect(ideas.every((i) => i.prompt.length > 20)).toBe(true);
  });
});
