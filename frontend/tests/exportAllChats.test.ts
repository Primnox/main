import { describe, expect, it } from 'vitest';
import { allChatsAsMarkdown } from '../src/lib/exportChat';

describe('allChatsAsMarkdown', () => {
  it('writes each chat under its title, separated by a rule', () => {
    const md = allChatsAsMarkdown([
      { title: 'Trip', turns: [{ userText: 'Where?', assistantText: 'Lisbon.' }] },
      { title: 'Budget', turns: [{ userText: 'How much?', assistantText: '' }] },
    ]);
    expect(md).toContain('# Trip');
    expect(md).toContain('## Primnox\n\nLisbon.');
    expect(md).toContain('\n\n---\n\n# Budget');
    expect(md).not.toContain('## Primnox\n\n\n');
  });
  it('lists chats it could not read instead of hiding them', () => {
    const md = allChatsAsMarkdown([{ title: 'A', turns: [] }], ['Old chat']);
    expect(md).toContain('Not exported (could not be read): Old chat');
  });
});

import { memoriesAsMarkdown } from '../src/lib/exportChat';

describe('memoriesAsMarkdown', () => {
  it('groups by category and skips empty rows', () => {
    const md = memoriesAsMarkdown([
      { text: 'Likes tea', category: 'preferences' },
      { text: '  ', category: 'preferences' },
      { text: 'Works in Pune', category: 'work_life' },
    ]);
    expect(md).toContain('## Preferences\n\n- Likes tea');
    expect(md).toContain('## Work life\n\n- Works in Pune');
    expect(md.match(/^- /gm)).toHaveLength(2);
  });
});
