/* One thing that can't be drawn costs only its own place. There was no net anywhere: any error while
 * drawing left a blank window, and a reply that did it left one each time its chat was opened. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { emptyState, emptyTurn, type Turn } from '../src/lib/crs';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { nestedTooDeep } from '../src/app/markdownText';
import { SafetyNet, Trouble } from '../src/app/SafetyNet';
import { ChatView } from '../src/app/views/ChatView';


const show = (node: React.ReactNode) => render(<PrimnoxFluentProvider>{node}</PrimnoxFluentProvider>);

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
  // React says every caught error on the console too.
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe('a reply that nests thousands deep', () => {
  const DEEP = { quotes: '>'.repeat(3000), 'spaced quotes': '> '.repeat(3000), lists: '1. '.repeat(2000), tags: '<b>'.repeat(3000), 'tags in a line': `see ${'<span>'.repeat(3000)}` };
  it.each(Object.entries(DEEP))('%s: its words are shown as they are', (_, text) => {
    const { container } = show(<MarkdownMessage text={text} />);
    expect(container.textContent).toContain(text);
    expect(screen.getByText(/Shown as plain text/)).toBeTruthy();
  });

  it('is known without trying, and ordinary replies are not mistaken for one', () => {
    for (const text of Object.values(DEEP)) expect(nestedTooDeep(text)).toBe(true);
    const ordinary = [
      `${'- '.repeat(80)}\n\nafter a rule`, '* * * '.repeat(30), `${'> '.repeat(12)}a quote in a quote`,
      Array.from({ length: 400 }, (_, i) => `${i + 1}. step`).join('\n'), '<b>bold</b> '.repeat(500), '<br>'.repeat(900), '<br/>'.repeat(900),
      'a < b and c > d '.repeat(300),
    ];
    for (const text of ordinary) expect(nestedTooDeep(text), text.slice(0, 20)).toBe(false);
  });
});

const turn = (id: string, over: Partial<Turn> = {}): Turn => ({ ...emptyTurn(id, `question ${id}`, 1_758_600_000_000), status: 'completed', assistantText: `reply to ${id}`, ...over });

describe('a message that can\'t be drawn', () => {
  it('leaves the rest of the chat, and its own words', () => {
    // A turn whose saved parts are not the shape its drawing expects.
    const broken = turn('t2');
    Object.defineProperty(broken, 'workspaces', { get: () => { throw new Error('boom'); } });
    show(
      <SafetyNet instead={() => <p>the whole page went</p>}>
        <Chat turns={[turn('t1'), broken, turn('t3')]} />
      </SafetyNet>,
    );
    expect(screen.queryByText('the whole page went')).toBeNull();
    for (const id of ['t1', 't2', 't3']) expect(screen.getByText(`reply to ${id}`)).toBeTruthy();
    expect(screen.getByText(/Something in this message couldn't be shown/)).toBeTruthy();
  });
});

function Chat({ turns }: { turns: Turn[] }) {
  const no = () => undefined;
  const later = async () => undefined;
  return (
    <ChatView
      state={{ ...emptyState(), id: 'c1', turns, connected: true, synced: true }}
      conversationTitle="Chat" onSend={later} onCancel={later} onRetry={later} onOpenSearch={no} onOpenMemory={no}
      contextOpen={false} onToggleContext={no} onResume={no} onEndIncognito={no} onManageModels={no} onRenameConversation={later}
      onStartIncognito={no} onDeleteConversation={no} railCollapsed={false} onExpandRail={no} onOpenToolSettings={no}
    />
  );
}

describe('a page that can\'t be drawn', () => {
  const Page = ({ bad }: { bad: { now: boolean } }) => {
    if (bad.now) throw new Error('boom');
    return <p>the page</p>;
  };
  const net = (of: string, bad: { now: boolean }) => (
    <PrimnoxFluentProvider>
      <p>the sidebar</p>
      <SafetyNet of={of} instead={(retry, error) => <Trouble what="page" error={error} retry={retry} />}><Page bad={bad} /></SafetyNet>
    </PrimnoxFluentProvider>
  );

  it('says so, keeps what is around it, and comes back with Try again', () => {
    const bad = { now: true };
    render(net('memory', bad));
    expect(screen.getByText('the sidebar')).toBeTruthy();
    expect(screen.getByRole('alert').textContent).toMatch(/This page ran into a problem.*Nothing you saved was changed/);
    bad.now = false;
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(screen.getByText('the page')).toBeTruthy();
  });

  it('does not follow you to the next page', () => {
    const bad = { now: true };
    const { rerender } = render(net('memory', bad));
    bad.now = false;
    rerender(net('library', bad));
    expect(screen.getByText('the page')).toBeTruthy();
  });

  it('asks for a reload when its code never came', () => {
    show(<Trouble what="page" error={new TypeError('Failed to fetch dynamically imported module: https://x/a.js')} retry={() => undefined} />);
    expect(screen.getByText("This page didn't load")).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Reload' })).toBeTruthy();
  });
});
