/* The web gives its model the desktop's own skills (src/web/skills.ts). */
import { describe, expect, it } from 'vitest';
import loader from '../../backend/primnox2/skills/loader.py?raw';
import { CARDS, lookFor } from '../src/web/looks';
import { MAKING, pick, SKILLS, skillPrompt } from '../src/web/skills';

const names = (t: string) => pick(t).map((s) => s.name);
describe('skills on the web', () => {
  it('reads every one whole', () => {
    expect(SKILLS.map((s) => s.name)).toEqual(['ui-design', 'ui-feel', 'apple-style', 'backend-building', 'diagrams', 'write-an-article']);
    for (const s of SKILLS) {
      expect(s.triggers.length).toBeGreaterThan(5);
      expect(s.body.length).toBeGreaterThan(900);
      // The web has none of the desktop's tools.
      expect(s.body).not.toMatch(/run_python|create_workspace|artifact_create|read_skill/);
    }
  });
  it.each([
    ['Build a calculator for tips', ['ui-design', 'ui-feel']],
    ['make it look better', ['ui-design', 'ui-feel']],
    ['write a REST API for bookings', ['backend-building']],
    ['build a full stack app for a library', ['ui-design', 'ui-feel', 'backend-building']],
    ['the menu feels sluggish', ['ui-feel']],
    ['a habit page in apple style', ['apple-style', 'ui-design', 'ui-feel']],
    ['draw a flowchart of signing in', ['diagrams']],
    ['what is the capital of Peru', []],
    ['explain recursion', []],
    ['suit yourself', []],
  ])('%s', (text, want) => expect(names(text)).toEqual(want));
  it('goes by `making` when the words name no page', async () => {
    expect(await skillPrompt('something to track my water')).toBe('');
    expect(await skillPrompt('something to track my water', true)).toContain('Designing a screen');
    expect(await skillPrompt('write a poem about rain', true)).toBe('');
  });
});

describe('the nineteen looks on the web', () => {
  const both = (t: string) => pick(t, lookFor(t)).map((s) => s.name);
  it('are the desktop\'s, one card each', () => {
    expect(CARDS).toHaveLength(19);
    // The same words decide whether something is to be made (skills/loader.py).
    const theirs = [.../_MAKING = re\.compile\(([\s\S]*?), re\.IGNORECASE\)/.exec(loader)![1]!.matchAll(/r"([^"]*)"/g)].map((m) => m[1]).join('');
    expect(MAKING.source).toBe(theirs.replaceAll('\\A', '^'));
  });
  it.each([
    ['make a page for my tea shop that looks drawn by hand', 'looseleaf: paper and pen'],
    ['show my mug in 3D so people can turn it', 'three-js: an object to turn round'],
    ['a landing page with frosted glass buttons', 'liquid-glass: controls of glass'],
    ['unslop this page', 'unslop: a screen that exists'],
  ])('%s', async (text, card) => {
    const said = await skillPrompt(text);
    expect(said).toContain(`# ${card}`);
    expect(said.match(/^# [a-z/-]+: /gm)).toHaveLength(1);
    expect(said).toContain('Designing a screen');
    expect(said).toContain('## The floor, under every look');
  });
  it('bring nothing the web hasn\'t got: no tools, no installing', () => {
    for (const card of CARDS) {
      const { body } = lookFor(`make a page, ${card.triggers[0]}`)!;
      expect(body, card.name).toContain(`# ${card.name === 'shadcn-ui' ? 'shadcn/ui' : card.name}: `);
      expect(body, card.name).not.toMatch(/run_python|create_workspace|artifact_create|read_skill|code_browser|## In a Code session|## Another card|npx /);
      // An example that calls the kit comes with what the kit is.
      expect(body.includes('## The kit'), card.name).toBe(card.body.includes('Looks.'));
    }
  });
  it('offer the table when no look is named', () => {
    const { body } = lookFor('make my site stand out')!;
    expect(body).toContain('## Choose');
    expect(body).not.toMatch(/read_skill|code_browser/);
  });
  it('stay out of what isn\'t asked for', () => {
    expect(both('why are clouds white?')).toEqual([]);
    expect(both('Build a calculator for tips')).toEqual(['ui-design', 'ui-feel']);
    expect(both('a page in apple style with frosted glass')).toEqual(['standout-looks', 'ui-design', 'ui-feel', 'apple-style']);
  });
});

it('has the one for articles, which needs no tools', () => {
  expect(names('write a blog post about tea')).toEqual(['write-an-article']);
  expect(names('summarise this essay about love')).toEqual([]);
});
