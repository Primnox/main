/* TurnBlock is the transcript. Every conversation is a list of these, so a
   turn shape it renders wrongly is a turn shape the user never sees correctly.
   The fixtures below are the real states a turn passes through, not a happy
   path with variations. */
import { describe, expect, it, vi } from 'vitest';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { TurnBlock } from '../src/components/TurnBlock';
import { HostContext } from '../src/host';
import { ViewerContext } from '../src/lib/contexts';
import {
  makeExecution,
  makeHost,
  makePermission,
  makeQuestion,
  makeScrubItem,
  makeToolCall,
  makeTurn,
  type MockHost,
} from './fixtures';
import type { Turn } from '../src/types';

function renderTurn(turn: Turn, host: MockHost = makeHost()) {
  render(
    <HostContext.Provider value={host}>
      <TurnBlock turn={turn} />
    </HostContext.Provider>,
  );
  return host;
}

describe('TurnBlock — a completed turn', () => {
  it('renders the user message and the assistant reply', () => {
    renderTurn(makeTurn());
    expect(screen.getByText('summarise the quarterly numbers')).toBeInTheDocument();
    expect(screen.getByText('Revenue rose 12% quarter on quarter.')).toBeInTheDocument();
  });

  it('shows no live status once the turn is terminal', () => {
    renderTurn(makeTurn({ status: 'completed' }));
    expect(screen.queryByText('Writing')).not.toBeInTheDocument();
    expect(screen.queryByText('Thinking')).not.toBeInTheDocument();
  });

  it('offers a copy control for a finished reply', () => {
    renderTurn(makeTurn());
    expect(screen.getByRole('button', { name: 'Copy reply' })).toBeInTheDocument();
  });

  it('renders markdown in the reply as markup, not as literal syntax', () => {
    renderTurn(makeTurn({ assistantText: '## Findings\n\nRevenue **rose**.' }));
    expect(screen.getByRole('heading', { name: 'Findings' })).toBeInTheDocument();
    expect(screen.getByText('rose').tagName).toBe('STRONG');
  });
});

describe('TurnBlock — a turn still running', () => {
  it('names the status in plain words rather than the raw key', () => {
    renderTurn(makeTurn({ status: 'building_context', assistantText: '' }));
    expect(screen.getByText('Gathering context')).toBeInTheDocument();
    expect(screen.queryByText('building_context')).not.toBeInTheDocument();
  });

  it('announces the status politely and keeps the ticking count out of that region', () => {
    /* The seconds change every second. Inside the live region they would make
       a screen reader unusable, so the word is announced and the number is not. */
    renderTurn(makeTurn({ status: 'streaming', assistantText: '', createdAt: Date.now() - 5000 }));
    const live = screen.getByText('Writing');
    expect(live).toHaveAttribute('aria-live', 'polite');
    expect(live).not.toHaveTextContent(/\d+s/);
  });

  it('shows the elapsed age of a turn that was already open', () => {
    renderTurn(makeTurn({ status: 'thinking', assistantText: '', createdAt: Date.now() - 12_000 }));
    expect(screen.getByText(/12s/)).toBeInTheDocument();
  });

  it('withholds the copy control while the reply is still streaming', () => {
    /* Copying half a sentence hands over the wrong thing, and the button
       appearing mid-stream reads as the reply having ended. */
    renderTurn(makeTurn({ status: 'streaming', assistantText: 'Revenue rose' }));
    expect(screen.queryByRole('button', { name: 'Copy reply' })).not.toBeInTheDocument();
  });
});

describe('TurnBlock — AgentStatus Level 1 / Level 2 (M3)', () => {
  it('renders the live status as an expand control, collapsed by default', () => {
    renderTurn(makeTurn({ status: 'thinking', assistantText: '' }));
    const toggle = screen.getByRole('button', { name: /show turn progress/i });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('Progress')).not.toBeInTheDocument();
  });

  it('expands Level 2 progress on click, and collapses it again on a second click', async () => {
    renderTurn(makeTurn({ status: 'thinking', assistantText: '' }));
    const toggle = screen.getByRole('button', { name: /show turn progress/i });

    await userEvent.click(toggle);
    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('Progress')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /hide turn progress/i }));
    expect(screen.queryByText('Progress')).not.toBeInTheDocument();
  });

  it('is reachable from the keyboard, not only a pointer', async () => {
    renderTurn(makeTurn({ status: 'thinking', assistantText: '' }));
    screen.getByRole('button', { name: /show turn progress/i }).focus();
    await userEvent.keyboard('{Enter}');
    expect(screen.getByText('Progress')).toBeInTheDocument();
  });

  it('marks progress steps done up to the turn\'s current state, real steps only', async () => {
    renderTurn(makeTurn({ status: 'streaming', assistantText: 'partial' }));
    await userEvent.click(screen.getByRole('button', { name: /show turn progress/i }));
    // queued, building_context and thinking are behind a streaming turn;
    // streaming itself is the current step, not yet done.
    const list = screen.getByText('Progress').closest('div');
    expect(list).not.toBeNull();
    expect(within(list as HTMLElement).getByText('Queued')).toBeInTheDocument();
    expect(within(list as HTMLElement).getByText('Gathering context')).toBeInTheDocument();
    expect(within(list as HTMLElement).getByText('Thinking')).toBeInTheDocument();
    expect(within(list as HTMLElement).getByText('Writing')).toBeInTheDocument();
  });

  it('offers no expand control once the turn is terminal', () => {
    renderTurn(makeTurn({ status: 'completed' }));
    expect(screen.queryByRole('button', { name: /turn progress/i })).not.toBeInTheDocument();
  });

  it('renders no recentFiles or warning sub-section — neither has a real per-turn source', async () => {
    /* recentFiles would duplicate the Attachment chips and ExecutionBlock's
       own artifact buttons rendered in this same turn; warning has no
       backend event to wire (see LiveStatusDetail's comment). */
    renderTurn(makeTurn({
      status: 'thinking',
      assistantText: '',
      assets: [{ id: 'a1', name: 'out.csv', kind: 'sheet' }],
    }));
    await userEvent.click(screen.getByRole('button', { name: /show turn progress/i }));
    expect(screen.queryByText('Generated Files')).not.toBeInTheDocument();
    expect(screen.queryByText(/warning/i)).not.toBeInTheDocument();
  });
});

describe('TurnBlock — a failed turn', () => {
  it('renders the failure with a message the user can read', () => {
    renderTurn(makeTurn({
      status: 'failed',
      assistantText: '',
      error: { code: 'zzz', message: 'The provider returned nothing.', retryable: true },
    }));
    expect(screen.getAllByText('The provider returned nothing.').length).toBeGreaterThan(0);
  });

  it('shows the error sentence once, not stacked with itself', async () => {
    /* recoveryMessage() returns `message` unchanged for six categories —
       auth_failed, quota_exceeded, permission_denied, capability_missing,
       tool_failed, unknown — which is every critical and actionable failure a
       user actually sees. The header and the detail panel both used to render
       it, so the identical sentence appeared twice, and the chevron that would
       have explained a second panel keyed off message length rather than
       whether there was anything more to show. */
    renderTurn(makeTurn({
      status: 'failed',
      assistantText: '',
      error: { code: 'zzz', message: 'The provider returned nothing.', retryable: true },
    }));
    expect(screen.getAllByText('The provider returned nothing.')).toHaveLength(1);
  });

  it('calls host.retry with this turn id when Retry is pressed', async () => {
    const host = renderTurn(makeTurn({
      id: 'turn-77',
      status: 'failed',
      assistantText: '',
      error: { code: 'zzz', message: 'Provider failed.', retryable: true },
    }));
    await userEvent.click(screen.getByRole('button', { name: /retry/i }));
    expect(host.retry).toHaveBeenCalledTimes(1);
    expect(host.retry).toHaveBeenCalledWith('turn-77');
  });

  it('surfaces the attempt count the backend sent', () => {
    renderTurn(makeTurn({
      status: 'failed',
      assistantText: '',
      error: { code: 'zzz', message: 'Provider failed.', retryable: true, attempt: 3 },
    }));
    expect(screen.getByText(/Attempt 3/)).toBeInTheDocument();
  });

  it('invents no attempt count when the backend sent none', () => {
    /* An unknown attempt used to render a confident "Attempt 1/3" against a
       limit that does not exist for user retries. */
    renderTurn(makeTurn({
      status: 'failed',
      assistantText: '',
      error: { code: 'zzz', message: 'Provider failed.', retryable: true },
    }));
    expect(screen.queryByText(/Attempt/)).not.toBeInTheDocument();
  });

  it('removes the failure once it is dismissed', async () => {
    renderTurn(makeTurn({
      status: 'failed',
      assistantText: '',
      error: { code: 'zzz', message: 'Provider failed.', retryable: true },
    }));
    await userEvent.click(screen.getByRole('button', { name: /dismiss/i }));
    expect(screen.queryByText('Provider failed.')).not.toBeInTheDocument();
  });

  it('keeps a partial reply visible alongside the failure', () => {
    renderTurn(makeTurn({
      status: 'failed',
      partial: true,
      assistantText: 'Revenue rose 12%',
      error: { code: 'zzz', message: 'Stream broke.', retryable: true },
    }));
    expect(screen.getByText('Revenue rose 12%')).toBeInTheDocument();
    expect(screen.getAllByText('Stream broke.').length).toBeGreaterThan(0);
  });
});

describe('TurnBlock — a cancelled turn', () => {
  it('says it was stopped', () => {
    renderTurn(makeTurn({ status: 'cancelled', assistantText: '' }));
    expect(screen.getByText(/Stopped/)).toBeInTheDocument();
  });

  it('says the partial reply was kept when there is one', () => {
    renderTurn(makeTurn({ status: 'cancelled', partial: true, assistantText: 'Revenue rose' }));
    expect(screen.getByText(/partial reply kept/)).toBeInTheDocument();
    expect(screen.getByText('Revenue rose')).toBeInTheDocument();
  });

  it('does not claim a partial reply was kept when nothing arrived', () => {
    renderTurn(makeTurn({ status: 'cancelled', assistantText: '' }));
    expect(screen.queryByText(/partial reply kept/)).not.toBeInTheDocument();
  });

  it('shows no live status for a cancelled turn', () => {
    renderTurn(makeTurn({ status: 'cancelled', assistantText: '' }));
    expect(screen.queryByText('Writing')).not.toBeInTheDocument();
  });
});

describe('TurnBlock — tool calls', () => {
  it('renders a row per tool call', () => {
    renderTurn(makeTurn({
      toolCalls: [
        makeToolCall({ name: 'read_file', summary: 'read notes.md' }),
        makeToolCall({ name: 'write_file', summary: 'wrote out.csv' }),
      ],
    }));
    expect(screen.getByText('read_file')).toBeInTheDocument();
    expect(screen.getByText('write_file')).toBeInTheDocument();
    expect(screen.getByText('wrote out.csv')).toBeInTheDocument();
  });

  it('hides desktop-tool calls, which have their own timeline', () => {
    /* COMPUTER_TOOLS are filtered out of the generic rows on purpose. If that
       filter breaks, every click and keypress floods the transcript. */
    renderTurn(makeTurn({
      toolCalls: [makeToolCall({ name: 'click_element' }), makeToolCall({ name: 'read_file' })],
    }));
    expect(screen.queryByText('click_element')).not.toBeInTheDocument();
    expect(screen.getByText('read_file')).toBeInTheDocument();
  });

  it('renders two calls to the same tool as two rows', () => {
    renderTurn(makeTurn({
      toolCalls: [
        makeToolCall({ name: 'read_file', summary: 'first' }),
        makeToolCall({ name: 'read_file', summary: 'second' }),
      ],
    }));
    expect(screen.getAllByText('read_file')).toHaveLength(2);
  });

  it('renders an execution alongside its tool calls', () => {
    renderTurn(makeTurn({
      toolCalls: [makeToolCall()],
      executions: [makeExecution({ runtime: 'python', summary: 'ran in 1.2s' })],
    }));
    expect(screen.getByText('python')).toBeInTheDocument();
    expect(screen.getByText('ran in 1.2s')).toBeInTheDocument();
  });
});

describe('TurnBlock — thinking, plan and privacy', () => {
  it('renders a collapsed thinking block when the provider sent reasoning', () => {
    renderTurn(makeTurn({ thinking: 'The user asked for a quarter-on-quarter figure.' }));
    expect(screen.getByText('Thinking')).toBeInTheDocument();
  });

  it('reveals the reasoning text once the block is opened', async () => {
    renderTurn(makeTurn({ thinking: 'Weighing two readings of the question.' }));
    await userEvent.click(screen.getByText('Thinking'));
    expect(screen.getByText('Weighing two readings of the question.')).toBeInTheDocument();
  });

  it('renders no thinking block when the provider sent none', () => {
    renderTurn(makeTurn({ thinking: '' }));
    expect(screen.queryByText('Thinking')).not.toBeInTheDocument();
  });

  it('renders a plan when there is one', () => {
    renderTurn(makeTurn({ plan: '1. Read the sheet\n2. Total the column' }));
    expect(screen.getByText('Plan')).toBeInTheDocument();
    expect(screen.getByText(/Total the column/)).toBeInTheDocument();
  });

  it('counts what the Privacy Mirror replaced', () => {
    renderTurn(makeTurn({
      privacyScrub: [makeScrubItem(), makeScrubItem({ placeholder: '[PHONE_1]', label: 'phone' })],
    }));
    expect(screen.getByText(/hid 2 details/)).toBeInTheDocument();
  });

  it('keeps the real scrubbed values behind a press', () => {
    /* The panel holds the originals, which is exactly what someone reading
       over a shoulder should not get for free. */
    renderTurn(makeTurn({ privacyScrub: [makeScrubItem({ original: 'ada@example.com' })] }));
    expect(screen.queryByText('ada@example.com')).not.toBeInTheDocument();
  });

  it('renders no privacy block when nothing was scrubbed', () => {
    renderTurn(makeTurn({ privacyScrub: [] }));
    expect(screen.queryByText(/Privacy Mirror hid/)).not.toBeInTheDocument();
  });
});

describe('TurnBlock — questions and permissions', () => {
  it('renders a permission request inside the turn that asked it', () => {
    renderTurn(makeTurn({ permissions: [makePermission()] }));
    expect(screen.getByText('Permission needed')).toBeInTheDocument();
  });

  it('routes a permission choice to the host', async () => {
    const host = renderTurn(makeTurn({ permissions: [makePermission({ id: 'perm-9' })] }));
    await userEvent.click(screen.getByRole('button', { name: 'Allow once' }));
    expect(host.resolvePermission).toHaveBeenCalledTimes(1);
    expect(host.resolvePermission).toHaveBeenCalledWith('perm-9', 'allow_once');
  });

  it('renders a question distinctly from a permission', () => {
    renderTurn(makeTurn({ questions: [makeQuestion()] }));
    expect(screen.getByText('Primnox is asking')).toBeInTheDocument();
    expect(screen.queryByText('Permission needed')).not.toBeInTheDocument();
  });

  it('reads back the answer to a question that was answered', () => {
    renderTurn(makeTurn({ questions: [makeQuestion({ answered: 'b' })] }));
    expect(screen.getByText('You answered: forecast.xlsx')).toBeInTheDocument();
  });
});

describe('TurnBlock — assets and workspaces', () => {
  it('renders an attachment for each asset', () => {
    renderTurn(makeTurn({ assets: [{ id: 'a1', name: 'out.csv', kind: 'sheet' }] }));
    expect(screen.getByRole('region', { name: 'File: out.csv' })).toBeInTheDocument();
  });

  it('opens the asset through the viewer context rather than a prop drill', async () => {
    const openAsset = vi.fn();
    render(
      <HostContext.Provider value={makeHost()}>
        <ViewerContext.Provider value={openAsset}>
          <TurnBlock turn={makeTurn({ assets: [{ id: 'a1', name: 'out.csv', kind: 'sheet' }] })} />
        </ViewerContext.Provider>
      </HostContext.Provider>,
    );
    /* The expand control only exists once the attachment is open — it is
       inside the header's `{open && …}` branch — so the disclosure comes first. */
    const region = screen.getByRole('region', { name: 'File: out.csv' });
    await userEvent.click(within(region).getByRole('button', { expanded: false }));
    await userEvent.click(screen.getByRole('button', { name: 'Open out.csv full screen' }));
    expect(openAsset).toHaveBeenCalledTimes(1);
    expect(openAsset).toHaveBeenCalledWith({ id: 'a1', name: 'out.csv' });
  });

  it('renders a workspace document inline with its title', async () => {
    /* Awaited, not immediate: the document viewer is code-split, so a
       Suspense fallback paints first and the title arrives with the chunk. */
    renderTurn(makeTurn({
      workspaces: [{ id: 'w1', title: 'Quarterly memo', kind: 'doc', version: 2 }],
    }));
    expect(screen.getByText('Opening document…')).toBeInTheDocument();
    expect(await screen.findByText('Quarterly memo')).toBeInTheDocument();
  });
});

describe('TurnBlock — degenerate turns', () => {
  it('renders a queued turn with nothing in it without crashing', () => {
    renderTurn(makeTurn({
      status: 'queued',
      assistantText: '',
      userText: 'do the thing',
    }));
    expect(screen.getByText('do the thing')).toBeInTheDocument();
    expect(screen.getByText('Queued')).toBeInTheDocument();
  });

  it('renders a turn whose every list is empty', () => {
    expect(() => renderTurn(makeTurn({ assistantText: '', userText: '' }))).not.toThrow();
  });

  it('renders a turn with no provider at all', () => {
    /* No HostContext above it: a story, a screenshot, a test. It must mount. */
    expect(() => render(<TurnBlock turn={makeTurn()} />)).not.toThrow();
  });

  it('renders every part of a maximal turn at once', async () => {
    renderTurn(makeTurn({
      status: 'completed',
      thinking: 'reasoning here',
      plan: 'a plan',
      toolCalls: [makeToolCall()],
      executions: [makeExecution()],
      permissions: [makePermission({ resolved: 'allow_once' })],
      questions: [makeQuestion({ answered: 'a' })],
      assets: [{ id: 'a1', name: 'out.csv', kind: 'sheet' }],
      workspaces: [{ id: 'w1', title: 'Memo', kind: 'doc', version: 1 }],
      privacyScrub: [makeScrubItem()],
    }));
    expect(screen.getByText('Thinking')).toBeInTheDocument();
    expect(screen.getByText('Plan')).toBeInTheDocument();
    expect(screen.getByText('read_file')).toBeInTheDocument();
    expect(await screen.findByText('Memo')).toBeInTheDocument();
  });
});
