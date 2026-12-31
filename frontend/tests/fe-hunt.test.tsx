/* Front-end bug hunt, 2026-09-24 — four testers on real local models found
 * these through the UI. Each probe states what a user saw and what must hold
 * instead, and was written to fail against the code as it stood. */
import { resetDraftStore } from '../src/app/data/draftStore';
import { beforeAll, afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, renderHook, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PermissionPrompt, PrimnoxFluentProvider } from '@primnox/ui';
import { api, emptyState, emptyTurn, reduce, turnsFromHistory, type ConversationState, type Turn } from '../src/lib/crs';
import { useChat } from '../src/app/data/useChat';
import { ChatView, messageStamp } from '../src/app/views/ChatView';
import { MarkdownMessage } from '../src/app/MarkdownMessage';
import { richMarkdown } from '../src/app/richMarkdown';
import { protectCurrency } from '../src/app/markdownText';
import { dayGroup } from '../src/app/RecentsPanel';
import { GlobalSearch } from '../src/app/GlobalSearch';
import { NameDialog } from '../src/app/NameDialog';
import { AdvancedTab } from '../src/app/settings/AdvancedTab';

// Fetched on their own (richMarkdown.ts); tests/rich-markdown.test.tsx has what is shown before.
beforeAll(() => richMarkdown.preload());

class FakeWS {
  static instances: FakeWS[] = [];
  readyState = 0;
  sent: any[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((m: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  onerror: (() => void) | null = null;
  constructor(public url: string) {
    FakeWS.instances.push(this);
  }
  send(s: string) {
    this.sent.push(JSON.parse(s));
  }
  close() {
    this.readyState = 3;
    this.onclose?.();
  }
}

beforeEach(() => {
  FakeWS.instances = [];
  vi.stubGlobal('WebSocket', FakeWS as unknown as typeof WebSocket);
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })));
});

afterEach(() => {
  // One test's unsent words came back in the next one's box, when the PC was slow enough to have saved them.
  resetDraftStore();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const turn = (id: string, over: Partial<Turn> = {}): Turn => ({ ...emptyTurn(id, `question ${id}`, Date.now()), ...over });
const chatState = (turns: Turn[], over: Partial<ConversationState> = {}): ConversationState => ({
  ...emptyState(), id: 'c1', turns, connected: true, synced: true, ...over,
});

function renderChat(state: ConversationState) {
  const props = {
    conversationTitle: 'Chat',
    onSend: vi.fn(async () => {}),
    onCancel: vi.fn(async () => {}),
    onRetry: vi.fn(async () => {}),
    onOpenSearch: () => {},
    onOpenMemory: () => {},
    contextOpen: false,
    onToggleContext: () => {},
    onResume: () => {},
    onEndIncognito: () => {},
    onManageModels: () => {},
    onRenameConversation: async () => {},
    onStartIncognito: () => {},
    onDeleteConversation: () => {},
    railCollapsed: false,
    onExpandRail: () => {},
    onOpenToolSettings: () => {},
  };
  const view = (s: ConversationState) => (
    <PrimnoxFluentProvider>
      <ChatView state={s} {...props} />
    </PrimnoxFluentProvider>
  );
  const utils = render(view(state));
  return { ...utils, ...props, rerenderWith: (s: ConversationState) => utils.rerender(view(s)) };
}

const composer = () => screen.getByRole('textbox', { name: 'Message' }) as HTMLTextAreaElement;

// ── replies ──────────────────────────────────────────────────────────────────
describe('reply rendering', () => {
  it('two prices in one sentence stay prices, and real maths still renders', () => {
    const { container } = render(
      <PrimnoxFluentProvider>
        <MarkdownMessage text={'The apple costs $5 and the pear costs $10 today.\n\nArea: $x^2$'} />
      </PrimnoxFluentProvider>,
    );
    expect(container.textContent).toContain('The apple costs $5 and the pear costs $10 today.');
    expect(container.querySelectorAll('.katex')).toHaveLength(1);
  });

  it('a price inside code is left alone', () => {
    expect(protectCurrency('run `echo $1` then\n```\nexport A=$2\n```\ncosts $3')).toBe(
      'run `echo $1` then\n```\nexport A=$2\n```\ncosts \\$3',
    );
  });

  it('"each on its own line" renders on separate lines', () => {
    const { container } = render(
      <PrimnoxFluentProvider>
        <MarkdownMessage text={'1: One\n2: Two\n3: Three'} />
      </PrimnoxFluentProvider>,
    );
    expect(container.querySelectorAll('br')).toHaveLength(2);
  });
});

// ── what a turn showed comes back after a reload ─────────────────────────────
describe('history', () => {
  it('rebuilds tool steps, reasoning, grants and notices from the stored reply', () => {
    const [t] = turnsFromHistory([
      {
        turn_id: 't1', status: 'completed', user_message: { text: 'hi', created_at: 1 },
        assistant_message: {
          text: 'Done.',
          blocks: [
            { type: 'thinking', text: 'Planning.' },
            { type: 'permission', id: 'p1', action: 'run_python', detail: 'Runs code', code: 'print(1)', options: [], auto: true, resolved: 'allow_auto' },
            { type: 'tool_call', name: 'remember', status: 'success', summary: 'saved to memory' },
            { type: 'tool_call', name: 'remember', status: 'error', code: 'ask_first', summary: 'you haven’t told Primnox this yourself' },
            { type: 'notice', code: 'step_limit', message: 'Stopped after 8 tool steps.' },
          ],
        },
        error: null,
      },
    ]);
    expect(t.thinking).toBe('Planning.');
    expect(t.toolCalls).toEqual([{ name: 'remember', status: 'success', arguments: undefined, summary: 'saved to memory' },
      // Left to the person, not failed, and still that in a chat opened again.
      { name: 'remember', status: 'error', arguments: undefined, summary: 'you haven’t told Primnox this yourself', code: 'ask_first' }]);
    expect(t.permissions[0]).toMatchObject({ id: 'p1', code: 'print(1)', resolved: 'allow_auto', auto: true });
    expect(t.notices).toEqual([{ code: 'step_limit', message: 'Stopped after 8 tool steps.' }]);
  });

  it('a live notice lands on its turn', () => {
    const s = reduce(chatState([turn('t1')]), {
      event_id: 'e1', sequence: 1, ts: 0, scope: 'conversation', conversation_id: 'c1', turn_id: 't1',
      kind: 'turn.notice', payload: { code: 'repeating', message: 'Stopped the model repeating itself.' },
    });
    expect(s.turns[0].notices).toEqual([{ code: 'repeating', message: 'Stopped the model repeating itself.' }]);
  });
});

// ── dates ────────────────────────────────────────────────────────────────────
describe('dates', () => {
  it('a message from yesterday says so', () => {
    const now = new Date(2026, 8, 24, 18, 30);
    const yesterday = new Date(2026, 8, 23, 23, 47).getTime();
    expect(messageStamp(yesterday, now)).toMatch(/23/);
    expect(messageStamp(now.getTime(), now)).not.toMatch(/Sep|23|24/);
  });

  it('a chat from 11:47 last night is Yesterday at 6:30 this evening', () => {
    const now = new Date(2026, 8, 24, 18, 30);
    expect(dayGroup(new Date(2026, 8, 23, 23, 47).getTime(), now)).toBe('Yesterday');
    expect(dayGroup(new Date(2026, 8, 24, 0, 5).getTime(), now)).toBe('Today');
  });
});

// ── the composer ─────────────────────────────────────────────────────────────
describe('the composer', () => {
  it('each chat keeps its own draft, and an incognito draft never reaches another chat', async () => {
    const { rerenderWith } = renderChat(chatState([turn('t1', { status: 'completed', assistantText: 'Hi.' })]));
    await userEvent.type(composer(), 'my important draft');

    rerenderWith(chatState([turn('t2', { status: 'completed', assistantText: 'Hi.' })], { id: 'c2' }));
    expect(composer().value).toBe('');

    rerenderWith(chatState([turn('t3', { status: 'completed', assistantText: 'Hi.' })], { id: 'inc', incognito: true }));
    await userEvent.type(composer(), 'incognito secret');
    rerenderWith(chatState([turn('t2', { status: 'completed', assistantText: 'Hi.' })], { id: 'c2' }));
    expect(composer().value).toBe('');

    rerenderWith(chatState([turn('t1', { status: 'completed', assistantText: 'Hi.' })], { id: 'c1' }));
    expect(composer().value).toBe('my important draft');
  });

  it('home is the greeting and the composer, with no starter cards (the user cut them, 2026-11-25)', () => {
    renderChat(chatState([]));
    expect(composer()).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Explain a concept|Write code|Brainstorm ideas/ })).not.toBeInTheDocument();
  });

  it('the "/" menu is a list the composer points at', async () => {
    renderChat(chatState([turn('t1', { status: 'completed', assistantText: 'Hi.' })]));
    await userEvent.type(composer(), '/');
    // The menu can arrive a tick late on a busy machine.
    const list = await screen.findByRole('listbox', { name: 'Commands' });
    await waitFor(() => {
      expect(composer().getAttribute('aria-controls')).toBe(list.id);
      const active = composer().getAttribute('aria-activedescendant');
      expect(document.getElementById(active!)).toHaveAttribute('aria-selected', 'true');
    });
  });
});

// ── how a turn ended ─────────────────────────────────────────────────────────
describe('turn endings', () => {
  it('a stopped turn of blank lines reads as stopped before replying (2026-12-20)', () => {
    renderChat(chatState([turn('t1', { status: 'cancelled', assistantText: '\n'.repeat(31), partial: true })]));
    expect(screen.getByText(/Stopped before replying/)).toBeInTheDocument();
    expect(screen.queryByText(/this reply is incomplete/)).not.toBeInTheDocument();
  });

  it('a stopped reply says it is incomplete', () => {
    renderChat(chatState([turn('t1', { status: 'cancelled', assistantText: 'The early machines we', partial: true })]));
    expect(screen.getByText(/Stopped — this reply is incomplete/)).toBeInTheDocument();
  });

  it('a step-limit notice is shown beside the reply, not inside it', () => {
    renderChat(chatState([turn('t1', {
      status: 'completed', assistantText: 'Here is what I found.',
      notices: [{ code: 'step_limit', message: 'Stopped after 8 tool steps.' }],
    })]));
    expect(screen.getByText('Stopped after 8 tool steps.')).toBeInTheDocument();
    expect(screen.queryByText(/\[Stopped/)).not.toBeInTheDocument();
  });
});

// ── permissions ──────────────────────────────────────────────────────────────
describe('the permission card', () => {
  it('shows the code as code', () => {
    const code = 'def f(n):\n    return n\nprint(f(17))';
    const { container } = render(
      <PrimnoxFluentProvider>
        <PermissionPrompt
          request={{ id: 'p1', action: 'run_python', detail: 'Runs Python.', code,
                     options: [{ id: 'allow', label: 'Allow' }, { id: 'deny', label: "Don't allow" }] }}
          onResolve={async () => {}}
        />
      </PrimnoxFluentProvider>,
    );
    expect(container.querySelector('pre')?.textContent).toBe(code);
  });

  /* Since b749b64 an automatic grant renders no card at all — the execution row
     already shows what ran — so its internal id can't leak into the chat. */
  it('renders nothing for an automatic grant, so its internal id never shows', () => {
    const { container } = render(
      <PrimnoxFluentProvider>
        <PermissionPrompt
          request={{ id: 'p1', action: 'run_python', detail: 'Runs Python.', code: 'print(1)', options: [], auto: true, resolved: 'allow_auto' }}
          onResolve={async () => {}}
        />
      </PrimnoxFluentProvider>,
    );
    expect(container.textContent).toBe('');
    expect(container.textContent).not.toContain('allow_auto');
  });

  it('Settings shows the approval mode actually in force when nothing is saved', async () => {
    vi.spyOn(api, 'describeSettings').mockResolvedValue({
      stored: {}, effective: {}, defaults: { 'sandbox.auto_approve': 'all' }, allowed: {},
      api_key_present: false, env_file: '.env',
      status: { model: 'm', sandbox: 's', database: 'd', schema_version: 10, privacy_model: 'p' },
    } as never);
    render(
      <PrimnoxFluentProvider>
        <AdvancedTab />
      </PrimnoxFluentProvider>,
    );
    expect(await screen.findByRole('radio', { name: 'Never ask' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'Ask for shell only' })).not.toBeChecked();
  });
});

// ── search ───────────────────────────────────────────────────────────────────
describe('search', () => {
  it('finds a chat by a word in its replies and opens it from the keyboard', async () => {
    vi.spyOn(api, 'assets').mockResolvedValue({ assets: [] });
    vi.spyOn(api, 'workspaces').mockResolvedValue({ workspaces: [] });
    vi.spyOn(api, 'memories').mockResolvedValue({ memories: [], stats: { total: 0, forgotten: 0, by_category: {} }, categories: [] });
    vi.spyOn(api, 'search').mockResolvedValue({
      conversations: [{ id: 'kyoto', title: 'Trip to Kyoto', archived: false, snippet: 'Start at Fushimi Inari' }],
      documents: [],
    });
    const open = vi.fn();
    render(
      <PrimnoxFluentProvider>
        <GlobalSearch open onClose={() => {}} conversations={[]} folders={[]} onOpenConversation={open} onOpenDocument={() => {}} onNavigate={() => {}} />
      </PrimnoxFluentProvider>,
    );
    expect(screen.getByRole('dialog', { name: 'Search' })).toBeInTheDocument();
    const box = screen.getByRole('combobox', { name: /Search chats/ });
    await userEvent.type(box, 'fushimi');
    // The matched word is marked, so the snippet spans several elements: read it whole.
    const snippet = await screen.findByText((_, el) => el?.tagName === 'SPAN' && el.textContent === 'Start at Fushimi Inari');
    expect(snippet.querySelector('mark')?.textContent).toBe('Fushimi');
    await userEvent.keyboard('{ArrowDown}{ArrowUp}{Enter}');
    expect(open).toHaveBeenCalledWith('kyoto', 'fushimi');
  });
});

// ── renaming ─────────────────────────────────────────────────────────────────
describe('renaming', () => {
  it('saving an unchanged name writes nothing', async () => {
    const submit = vi.fn(async () => {});
    const close = vi.fn();
    render(
      <PrimnoxFluentProvider>
        <NameDialog open title="Rename chat" label="Title" initial="Reply with a fenced python code block…" onSubmit={submit} onClose={close} />
      </PrimnoxFluentProvider>,
    );
    await userEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(submit).not.toHaveBeenCalled();
    expect(close).toHaveBeenCalled();
  });
});

// ── conversations ────────────────────────────────────────────────────────────
describe('conversations', () => {
  it('New chat goes back to an empty chat that already exists rather than making another', async () => {
    vi.spyOn(api, 'listConversations').mockResolvedValue({
      conversations: [{ id: 'full', title: 'Full', turn_count: 3 }, { id: 'empty', title: 'New Chat', turn_count: 0 }],
      folders: [],
    } as never);
    vi.spyOn(api, 'history').mockImplementation(async (id: string) =>
      ({ turns: id === 'full' ? [{ turn_id: 't', status: 'completed', user_message: { text: 'q' }, assistant_message: { text: 'a' }, error: null }] : [], head: 1, incognito: false, gone: false }) as never);
    const create = vi.spyOn(api, 'createConversation').mockResolvedValue({ id: 'new' } as never);
    const { result } = renderHook(() => useChat());
    await waitFor(() => expect(result.current.conversationsLoaded).toBe(true));
    await act(async () => {
      await result.current.openConversation('full');
    });
    await act(async () => {
      await result.current.newChat();
    });
    expect(create).not.toHaveBeenCalled();
    expect(result.current.state.id).toBe('empty');
  });

  it('leaving an incognito chat ends it, and a leftover one is ended at startup', async () => {
    vi.spyOn(api, 'listConversations').mockResolvedValue({
      conversations: [{ id: 'left-over', title: 'Incognito', incognito: 1, turn_count: 1 }, { id: 'A', title: 'A', turn_count: 1 }],
      folders: [],
    } as never);
    vi.spyOn(api, 'history').mockImplementation(async (id: string) =>
      ({ turns: [], head: 1, incognito: id === 'inc', gone: false }) as never);
    const closed = vi.spyOn(api, 'closeConversation').mockResolvedValue({} as never);
    const { result } = renderHook(() => useChat());
    await waitFor(() => expect(closed).toHaveBeenCalledWith('left-over'));

    await act(async () => {
      await result.current.openConversation('inc');
    });
    await act(async () => {
      await result.current.openConversation('A');
    });
    expect(closed).toHaveBeenCalledWith('inc');
  });
});
