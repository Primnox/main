/* A GFM table's column alignment reaches its heading, not only its cells. */
import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { MarkdownMessage } from '../src/app/MarkdownMessage';

const md = '| Region | Revenue | Mid |\n|:--|--:|:-:|\n| North | $12,400,000 | x |';

describe('table headings', () => {
  it('line up with their column', () => {
    const { container } = render(
      <PrimnoxFluentProvider>
        <MarkdownMessage text={md} />
      </PrimnoxFluentProvider>,
    );
    const labels = [...container.querySelectorAll('th > div')] as HTMLElement[];
    expect(labels.map((l) => l.style.justifyContent)).toEqual(['flex-start', 'flex-end', 'center']);
  });
});
