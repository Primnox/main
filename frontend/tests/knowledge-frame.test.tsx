import { render, screen, waitFor } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, expect, it, vi } from 'vitest';
import { KnowledgeGraph } from '../src/app/knowledge/KnowledgeGraph';

/* The graph is a page from the backend, which answers only with the window's key. A frame pointed at
   its address can't say the key, so the page is fetched and handed to the frame, shut in as before. */
afterEach(() => vi.unstubAllGlobals());

function answer(view: Response) {
  vi.stubGlobal('fetch', async (url: string) =>
    String(url).includes('/knowledge/view')
      ? view
      : new Response(JSON.stringify({ scopes: [{ scope: 's', label: 'Notes', nodes: 2 }] }), { headers: { 'content-type': 'application/json' } }));
  render(<FluentProvider theme={webDarkTheme}><KnowledgeGraph initialScope="s" /></FluentProvider>);
}

it('shows the graph in a frame that cannot reach the app', async () => {
  answer(new Response('<p>the graph</p>'));
  const frame = await screen.findByTitle('Knowledge graph');
  expect(frame.getAttribute('srcdoc')).toBe('<p>the graph</p>');
  expect(frame.hasAttribute('src')).toBe(false);
  expect(frame.getAttribute('sandbox')).toBe('allow-scripts allow-popups allow-downloads');
});

it('says so when it cannot be drawn', async () => {
  answer(new Response(JSON.stringify({ detail: 'That scope is gone.' }), { status: 404, headers: { 'content-type': 'application/json' } }));
  await waitFor(() => expect(screen.getByText(/That scope is gone/)).toBeInTheDocument());
});
