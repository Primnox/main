import { describe, expect, it } from 'vitest';
import { defaultRaceModels } from '../src/app/code/RaceDialog';
import type { ModelProfileRow } from '../src/lib/crs';

const p = (name: string, o: Partial<ModelProfileRow> = {}): ModelProfileRow => ({
  name, base_url: '', api_type: 'openai', model: name, kind: 'cloud', has_key: true, active: false, ...o,
});

describe('defaultRaceModels', () => {
  it('starts with the model in use, then favourites, up to four', () => {
    const profiles = [p('a'), p('b'), p('c', { active: true }), p('d'), p('e'), p('f')];
    expect(defaultRaceModels(profiles, ['e', 'a'])).toEqual(['c', 'e', 'a', 'b']);
  });
  it('leaves out models that cannot run, and favourites that are not set up', () => {
    const profiles = [p('a', { has_key: false, base_url: 'https://api.example.com/v1' }), p('b'),
      p('local', { has_key: false, base_url: 'http://127.0.0.1:11434/v1' })];
    expect(defaultRaceModels(profiles, ['gone', 'a'])).toEqual(['b', 'local']);
  });
  it('counts the model in use and keyless local gateways', () => {
    const profiles = [p('gw', { has_key: false, active: true, base_url: 'http://127.0.0.1:20128/v1' }),
      p('ollama', { has_key: false, base_url: 'http://localhost:11434/v1' })];
    expect(defaultRaceModels(profiles, [])).toEqual(['gw', 'ollama']);
  });
  it('gives fewer than two when fewer are set up', () => {
    expect(defaultRaceModels([p('only', { active: true })], [])).toEqual(['only']);
    expect(defaultRaceModels([], [])).toEqual([]);
  });
});
