import { describe, expect, it, vi } from 'vitest';
import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '../src/components/PrimnoxFluentProvider';
import {
  AssetChips,
  ComputerTimeline,
  ExecutionRun,
  PlanNote,
  Reasoning,
  ToolCallRow,
} from '../src/components/FluentProcessBlocks';
import type { ComputerSession, Execution } from '../src/types';

const wrap = (ui: React.ReactElement) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);

const session = (over: Partial<ComputerSession> = {}): ComputerSession => ({
  id: 's1',
  handle: 'win_1',
  label: 'Outlook',
  process: 'OUTLOOK.EXE',
  scope: 'act',
  ttlS: 300,
  startedAt: Date.now(),
  endedAt: null,
  endReason: null,
  actions: [
    { id: 'a1', kind: 'click', description: 'Clicked Reply', status: 'done', detail: '', at: 1 },
    { id: 'a2', kind: 'type', description: 'Typed a message', status: 'failed', detail: 'Field was read-only', at: 2 },
  ],
  ...over,
});

const execution = (over: Partial<Execution> = {}): Execution => ({
  id: 'x1',
  runtime: 'python',
  status: 'completed',
  summary: 'python (safe tier) · network: offline',
  output: ['loaded 42 rows', 'mean = 3.14'],
  changes: { created: ['out.csv'], modified: [], deleted: ['tmp.txt'] },
  artifacts: [{ asset_id: 'as1', name: 'out.csv', path: 'out.csv', bytes: 100 }],
  ...over,
});

describe('Reasoning', () => {
  /* An empty "Thinking" shell above every reply from a model that never
     reasons is noise, so blank reasoning must render nothing. */
  it('renders nothing when there is no reasoning', () => {
    wrap(<Reasoning thinking="   " live={false} />);
    expect(screen.queryByText(/Reasoning|Thinking/)).not.toBeInTheDocument();
  });

  it('is collapsed by default so it does not push the answer down', () => {
    wrap(<Reasoning thinking="First consider the base case." live={false} />);
    expect(screen.getByText('Reasoning')).toBeInTheDocument();
    expect(screen.queryByText('First consider the base case.')).not.toBeInTheDocument();
  });

  it('says it is still thinking while the turn is live', () => {
    wrap(<Reasoning thinking="partial…" live />);
    expect(screen.getByText('Thinking…')).toBeInTheDocument();
  });
});

describe('PlanNote', () => {
  /* A plan is a few lines meant to be read before the work, so unlike
     reasoning it is not hidden behind a disclosure. */
  it('shows the plan text without needing to expand', () => {
    wrap(<PlanNote plan="1. Read the file\n2. Summarise it" />);
    expect(screen.getByText(/Read the file/)).toBeInTheDocument();
  });

  it('renders nothing for an empty plan', () => {
    wrap(<PlanNote plan="  " />);
    expect(screen.queryByText('Plan')).not.toBeInTheDocument();
  });
});

describe('ToolCallRow', () => {
  it('says what it did in words, with the tool and its summary on hover', () => {
    const { container } = wrap(
      <ToolCallRow call={{ name: 'search_files', status: 'completed', summary: 'found 3 matches', arguments: { query: 'tax' } }} />,
    );
    expect(screen.getByText('Searched your files for “tax”')).toBeInTheDocument();
    expect(screen.queryByText('search_files')).toBeNull();
    expect(container.querySelector('[title]')?.getAttribute('title')).toBe('search_files · found 3 matches');
  });

  it('shows the summary when it failed', () => {
    wrap(<ToolCallRow call={{ name: 'run_python', status: 'error', summary: 'NameError: x' }} />);
    expect(screen.getByText('NameError: x')).toBeInTheDocument();
  });

  it('is calm about what memory left to the person, and red only when something broke', () => {
    const { container, unmount } = wrap(<ToolCallRow call={{ name: 'remember', status: 'error', code: 'ask_first', summary: 'you haven’t told Primnox this yourself' }} />);
    expect(screen.getByText('Not saved to memory')).toBeInTheDocument();
    expect(screen.getByText('you haven’t told Primnox this yourself')).toBeInTheDocument();
    const calm = container.querySelector('svg')!.outerHTML;
    unmount();
    const broke = wrap(<ToolCallRow call={{ name: 'remember', status: 'error', summary: 'x' }} />).container.querySelector('svg')!.outerHTML;
    expect(calm).not.toBe(broke);
  });

  it('leaves a made artifact to its card', () => {
    const { container } = wrap(<ToolCallRow call={{ name: 'artifact_create', status: 'completed' }} />);
    expect(container.textContent).toBe('');
  });
});

describe('ExecutionRun', () => {
  it('says in words what was run and what came of it, and keeps what the sandbox allowed inside', async () => {
    wrap(<ExecutionRun execution={execution()} />);
    expect(screen.queryByText(/safe tier/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByText(/^Ran Python code, made /));
    expect(await screen.findByText(/safe tier/)).toBeInTheDocument();
  });

  it('keeps output collapsed until opened, then shows it', async () => {
    wrap(<ExecutionRun execution={execution()} />);
    expect(screen.queryByText(/mean = 3.14/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByText(/^Ran Python code/));
    expect(await screen.findByText(/mean = 3.14/)).toBeInTheDocument();
  });

  it('opens an artifact by id', async () => {
    const onOpenArtifact = vi.fn();
    wrap(<ExecutionRun execution={execution()} onOpenArtifact={onOpenArtifact} />);
    await userEvent.click(screen.getByText(/^Ran Python code/));
    await userEvent.click(await screen.findByText('out.csv'));
    expect(onOpenArtifact).toHaveBeenCalledWith('as1', 'out.csv');
  });
});

describe('ComputerTimeline', () => {
  /* The rule this component exists for. A click in someone's mail client is
     only interceptable AS it happens, so a live session is open by default. */
  it('is expanded while the session is live', () => {
    wrap(<ComputerTimeline session={session()} />);
    expect(screen.getByText('Clicked Reply')).toBeInTheDocument();
    expect(screen.getByText(/Controlling Outlook/)).toBeInTheDocument();
  });

  it('is collapsed once the session has ended', () => {
    wrap(<ComputerTimeline session={session({ endedAt: Date.now(), endReason: 'task finished' })} />);
    expect(screen.getByText(/Controlled Outlook/)).toBeInTheDocument();
    expect(screen.queryByText('Clicked Reply')).not.toBeInTheDocument();
  });

  it('collapses itself when a live session ends', () => {
    const { rerender } = wrap(<ComputerTimeline session={session()} />);
    expect(screen.getByText('Clicked Reply')).toBeInTheDocument();
    rerender(
      <PrimnoxFluentProvider>
        <ComputerTimeline session={session({ endedAt: Date.now() })} />
      </PrimnoxFluentProvider>,
    );
    expect(screen.queryByText('Clicked Reply')).not.toBeInTheDocument();
  });

  /* Opening a panel and having it shut a second later is the betrayal the
     original component guarded against. Once the user has touched it, the
     session ending must not close it on them. */
  it('does not snap shut if the user opened it themselves', async () => {
    const { rerender } = wrap(<ComputerTimeline session={session()} />);
    const header = screen.getByText(/Controlling Outlook/);
    await userEvent.click(header); // user closes it
    await userEvent.click(header); // …and reopens it
    rerender(
      <PrimnoxFluentProvider>
        <ComputerTimeline session={session({ endedAt: Date.now() })} />
      </PrimnoxFluentProvider>,
    );
    expect(screen.getByText('Clicked Reply')).toBeInTheDocument();
  });

  it('surfaces why an action failed, since nothing here can be undone', () => {
    wrap(<ComputerTimeline session={session()} />);
    expect(screen.getByText('Field was read-only')).toBeInTheDocument();
    expect(screen.getByText(/1 failed/)).toBeInTheDocument();
  });

  it('marks a read-only grant as such', () => {
    wrap(<ComputerTimeline session={session({ scope: 'read' })} />);
    expect(screen.getByText(/read only/)).toBeInTheDocument();
  });

  it('counts the grant down and stops once it has ended', () => {
    vi.useFakeTimers();
    const started = Date.now();
    wrap(<ComputerTimeline session={session({ startedAt: started, ttlS: 90 })} />);
    expect(screen.getByText('1:30')).toBeInTheDocument();
    act(() => {
      vi.advanceTimersByTime(65_000);
    });
    expect(screen.getByText('0:25')).toBeInTheDocument();
    vi.useRealTimers();
  });
});

describe('AssetChips', () => {
  it('renders nothing when a turn produced no files', () => {
    const { container } = wrap(<AssetChips assets={[]} />);
    expect(container.textContent).toBe('');
  });

  it('opens a file by id', async () => {
    const onOpen = vi.fn();
    wrap(<AssetChips assets={[{ id: 'f1', name: 'report.pdf', kind: 'pdf' }]} onOpen={onOpen} />);
    await userEvent.click(screen.getByText('report.pdf'));
    expect(onOpen).toHaveBeenCalledWith('f1', 'report.pdf');
  });
});
