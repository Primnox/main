/* Each place's drawing, and the tile it stands on. */
import { describe, expect, it } from 'vitest';
import { readdirSync, readFileSync } from 'node:fs';
import { render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { EmptyState } from '../src/app/PageChrome';
import { Scene, SCENE_NAMES, sceneColour } from '../src/app/desk/Scene';
import { COLOURS } from '../src/app/desk/colours';
import { fileIcon } from '../src/app/fileIcons';
import { kindTile } from '../src/app/artifactMeta';

describe('drawings', () => {
  it.each(SCENE_NAMES)('%s is ink on one of the desk’s colours, with one line that draws itself', (name) => {
    const { container } = render(<Scene name={name} />);
    expect(COLOURS).toContain(sceneColour(name));
    expect(container.querySelectorAll('.pnx-draw')).toHaveLength(1);
    expect(container.innerHTML).not.toMatch(/#[0-9a-f]{3,6}/i);
  });

  it('an empty place says what it is for and offers one thing to do', () => {
    render(<PrimnoxFluentProvider><EmptyState scene="notes" title="Nothing written yet" action={<button>Write a note</button>}>Start a note.</EmptyState></PrimnoxFluentProvider>);
    const tile = screen.getByRole('status');
    expect(tile).toHaveTextContent('Nothing written yetStart a note.Write a note');
    expect(tile.querySelector('svg')).toHaveAttribute('aria-hidden', 'true');
  });

  it('every file kind has an icon of Primnox’s own', () => {
    const have = new Set(readdirSync('public/filetypes'));
    for (const name of ['a.pdf', 'a.docx', 'a.csv', 'a.png', 'a.py', 'a.zip', 'a.md', 'a.pptx', 'a.xyz']) {
      const icon = fileIcon('', name).split('/').pop()!;
      expect(have.has(icon), `${name} → ${icon}`).toBe(true);
      expect(readFileSync(`public/filetypes/${icon}`, 'utf8')).toContain('viewBox="0 0 48 48"');
    }
  });

  it('every kind of artifact has a solid colour', () => {
    for (const kind of ['html', 'markdown', 'svg', 'mermaid', 'code', 'sheet', 'board', 'slides', 'design', 'new-kind']) expect(COLOURS).toContain(kindTile(kind));
  });
});
