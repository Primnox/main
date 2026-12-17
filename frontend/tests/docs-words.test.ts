import { readFileSync } from 'node:fs';
import path from 'node:path';
import { expect, it } from 'vitest';
import { SETTINGS_INDEX } from '../src/app/settings/settingsIndex';

it('has words in the documentation for every setting', () => {
  const words = JSON.parse(readFileSync(path.resolve(__dirname, '../../documentation/settings-words.json'), 'utf8')) as Record<string, string>;
  expect(SETTINGS_INDEX.map((e) => `${e.tab}/${e.label}`).filter((k) => !words[k])).toEqual([]);
});
