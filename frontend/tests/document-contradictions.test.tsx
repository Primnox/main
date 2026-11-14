/* Where two uploaded documents disagree: listed with the "about you" graph,
 * which draws each one as a Contradiction node (knowledge/contradictions.py). */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { KnowledgeGraph } from '../src/app/knowledge/KnowledgeGraph';

const clash = {
  kind: 'value', about: 'the budget of Atlas',
  a: { asset_id: 'asset_a', name: 'Atlas plan.docx', text: 'The budget for Atlas is $50,000.' },
  b: { asset_id: 'asset_b', name: 'Board update.pdf', text: 'The budget for Atlas is $75,000.' },
};

function backend(scopes: unknown[]) {
  vi.stubGlobal('fetch', vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const body = url.includes('/knowledge/scopes') ? { scopes }
      : url.includes('/knowledge/contradictions') ? { contradictions: [clash] } : {};
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } });
  }));
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('documents that disagree', () => {
  it('are listed beside the graph of what Primnox knows, with both sentences', async () => {
    backend([{ scope: 'facts', label: 'What Primnox knows about you', kind: 'facts', nodes: 3 }]);
    render(<PrimnoxFluentProvider><KnowledgeGraph /></PrimnoxFluentProvider>);
    const list = await screen.findByRole('region', { name: 'Documents that disagree' });
    expect(within(list).getByText('Your documents disagree on one thing')).toBeInTheDocument();
    expect(within(list).getByText('The budget of Atlas')).toBeInTheDocument();
    // Each file's name over what it says, side by side.
    expect(within(list).getByText('Atlas plan.docx')).toBeInTheDocument();
    expect(within(list).getByText('The budget for Atlas is $50,000.')).toBeInTheDocument();
    expect(within(list).getByText('Board update.pdf')).toBeInTheDocument();
    expect(within(list).getByText('The budget for Atlas is $75,000.')).toBeInTheDocument();
  });

  it('are not listed over an indexed folder or a conversation', async () => {
    backend([{ scope: 'corpus:notes', label: 'notes', kind: 'corpus', nodes: 40 }]);
    render(<PrimnoxFluentProvider><KnowledgeGraph /></PrimnoxFluentProvider>);
    await waitFor(() => expect(screen.getByTitle('Knowledge graph')).toBeInTheDocument());
    expect(screen.queryByRole('region', { name: 'Documents that disagree' })).toBeNull();
  });
});
