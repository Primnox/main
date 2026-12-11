import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { MarkdownMessage } from '../src/app/MarkdownMessage';

const show = (text: string, streaming: boolean) =>
  render(<PrimnoxFluentProvider><MarkdownMessage text={text} streaming={streaming} /></PrimnoxFluentProvider>).container;

describe('a reply cut mid-marker', () => {
  it('while streaming, shows bold text and no raw asterisks', () => {
    const c = show('This is **important', true);
    expect(c.querySelector('strong')?.textContent).toBe('important');
    expect(c.textContent).not.toContain('**');
  });

  it('once finished, text is shown exactly as written', () => {
    const c = show('This is **important', false);
    expect(c.querySelector('strong')).toBeNull();
    expect(c.textContent).toContain('**important');
  });
});
