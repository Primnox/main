import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { WebSourcesContext, siteOf, sourceIndex, sourceKey, type WebSource } from '../src/app/webSources';

/* Tracker 1.15: a reply's links to pages Primnox used are marked and previewed. */

describe('sourceKey', () => {
  it('the same page however it is written', () => {
    const k = sourceKey('https://example.com/a/b');
    for (const u of ['http://www.example.com/a/b/', 'https://EXAMPLE.com/a/b#part', 'https://example.com/a/b?utm_source=x&fbclid=1'])
      expect(sourceKey(u)).toBe(k);
  });
  it('a different path or a real query is another page', () => {
    expect(sourceKey('https://example.com/a')).not.toBe(sourceKey('https://example.com/a/b'));
    expect(sourceKey('https://example.com/s?q=1')).not.toBe(sourceKey('https://example.com/s?q=2'));
  });
  it('not a web address → nothing', () => {
    expect(sourceKey('mailto:a@b.c')).toBeNull();
    expect(sourceKey('javascript:alert(1)')).toBeNull();
    expect(sourceKey('not a url')).toBeNull();
    expect(sourceKey('')).toBeNull();
  });
});

describe('siteOf and sourceIndex', () => {
  it('the site as an address bar shows it', () => {
    expect(siteOf('https://www.bbc.co.uk/news/x')).toBe('bbc.co.uk');
    expect(siteOf('garbage')).toBe('garbage');
  });
  it('a page searched and then opened is one source: opened, with the search snippet', () => {
    const m = sourceIndex([
      { url: 'https://example.com/a', title: 'A', snippet: 'from search', opened: false },
      { url: 'http://www.example.com/a/', title: '', opened: true },
    ]);
    expect(m.size).toBe(1);
    expect([...m.values()][0]).toMatchObject({ title: 'A', snippet: 'from search', opened: true });
  });
  it('unusable addresses are skipped', () => {
    expect(sourceIndex([{ url: 'nope', title: 'x', opened: false }]).size).toBe(0);
  });
});

const reply = (text: string, sources: WebSource[]) =>
  render(
    <FluentProvider theme={webLightTheme}>
      <WebSourcesContext.Provider value={sourceIndex(sources)}>
        <MarkdownMessage text={text} turnId="t1" />
      </WebSourcesContext.Provider>
    </FluentProvider>,
  );

describe('in a reply', () => {
  const src: WebSource = { url: 'https://docs.example.org/guide', title: 'The guide', snippet: 'How to do the thing.', opened: false };

  it('a link to a source shows its preview on hover', async () => {
    reply('See [the guide](https://docs.example.org/guide/).', [src]);
    const link = screen.getByRole('link', { name: 'the guide' });
    fireEvent.mouseEnter(link);
    fireEvent.focus(link);
    expect(await screen.findByText('How to do the thing.')).toBeInTheDocument();
    expect(screen.getByText('docs.example.org')).toBeInTheDocument();
    expect(screen.getByText('The guide')).toBeInTheDocument();
    expect(screen.getByText(/did not open it/)).toBeInTheDocument();
    expect(link).toHaveAttribute('target', '_blank');
  });
  it('an opened page says so', async () => {
    reply('[x](https://docs.example.org/guide)', [{ ...src, opened: true }]);
    fireEvent.focus(screen.getByRole('link', { name: 'x' }));
    expect(await screen.findByText('Primnox opened this page.')).toBeInTheDocument();
  });
  it('a link Primnox never saw is a plain link, with no claim about it', () => {
    reply('[elsewhere](https://other.example.net/)', [src]);
    const link = screen.getByRole('link', { name: 'elsewhere' });
    fireEvent.focus(link);
    expect(screen.queryByText(/opened this page|did not open/)).toBeNull();
    expect(link.className).not.toMatch(/marked/);
  });
  it('a source with no snippet still previews its site and title', async () => {
    reply('[g](https://docs.example.org/guide)', [{ ...src, snippet: undefined }]);
    fireEvent.focus(screen.getByRole('link', { name: 'g' }));
    expect(await screen.findByText('The guide')).toBeInTheDocument();
  });
  it('in-reply anchors are untouched', () => {
    reply('[jump](#note)', [src]);
    expect(screen.getByRole('link', { name: 'jump' })).not.toHaveAttribute('target');
  });
});
