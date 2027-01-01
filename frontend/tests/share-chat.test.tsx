import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { ShareChat } from '../src/app/ShareChat';
import { SharedChatsSection } from '../src/app/settings/SharedChatsSection';
import { chatToShare, linkOf, makeShare, openShare, readShareLink, renewShare, stopSharesOf, type SharedChat as Chat } from '../src/lib/shareChat';
import { WEB_API, WebBackend } from '../src/web/backend';
import { httpSharesApi } from '../src/web/shares';
import { memoryKV } from '../src/web/store';
import { hashToPlace } from '../src/web/place';
import { SharedChat } from '../src/web/SharedChat';

/* The app's own side of it (the PC's backend, or the page's), which answers as the server would. */
let sent: { method: string; path: string; body: any }[] = [];
let list: unknown[] = [];
const kept = new Map<string, unknown>();
beforeEach(() => {
  sent = [];
  list = [];
  kept.clear();
  localStorage.clear();
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
    const path = String(url).replace(/^https?:\/\/[^/]+/, '');
    const body = init.body ? JSON.parse(String(init.body)) : undefined;
    const method = init.method ?? 'GET';
    sent.push({ method, path: String(url), body });
    const json = (o: unknown, status = 200) => new Response(JSON.stringify(o), { status, headers: { 'content-type': 'application/json' } });
    if (path.endsWith('/web/shares') && method === 'POST') {
      kept.set(body.id, body.body);
      return json({ id: body.id, expires_at: '2027-01-30T00:00:00Z' });
    }
    if (path.endsWith('/web/shares')) return json({ shares: list });
    if (/\/web\/shares\/[\w-]{22}$/.test(path) && method === 'PUT') {
      kept.set(path.split('/').pop()!, body.body);
      return json({ ok: true });
    }
    if (path.endsWith('/conversations')) return json({ conversations: [{ id: 'conv_1', title: 'Trains to Pune' }] });
    const id = /\/shares\/([\w-]{22})$/.exec(path)?.[1];
    if (id && method === 'GET') return kept.has(id) ? json({ body: kept.get(id) }) : json({ error: 'This link doesn’t work any more.' }, 404);
    return json({ ok: true });
  }));
});
afterEach(() => vi.unstubAllGlobals());

const turn = (userText: string, assistantText: string, more = {}) => ({ userText, assistantText, ...more });
const chat = chatToShare('Trains to Pune', [turn('Which train?', 'The **Shatabdi**.', { createdAt: 5 }), turn('And back?', 'At 17:50.')], 1000);
const at = (link: string) => new URL(link);

describe('a link', () => {
  it('opens what was shared, and only the whole of it does', async () => {
    const made = await makeShare('conv_1', chat, 30);
    const id = made.id;
    const read = readShareLink(at(linkOf(made)));
    expect(read).toEqual({ id, key: expect.stringMatching(/^[\w-]{43}$/) });
    expect(await openShare('https://s.example', read as never)).toEqual(chat);
    const other = { id, key: 'A'.repeat(43) };
    await expect(openShare('https://s.example', other)).rejects.toThrow(/can’t open the chat/);
    await expect(openShare('https://s.example', { id: 'B'.repeat(22), key: other.key })).rejects.toThrow(/doesn’t work any more/);
  });

  it('shows the chat as it is now once it is updated, and is the same link', async () => {
    const made = await makeShare('conv_1', chat, 30);
    const before = JSON.stringify(kept.get(made.id));
    await renewShare(made, { ...chat, turns: [...chat.turns, { you: 'Thanks', primnox: 'Safe journey.' }] }, 'all');
    expect(JSON.stringify(kept.get(made.id))).not.toBe(before);
    expect((await openShare('https://s.example', readShareLink(at(linkOf(made))) as never)).turns.at(-1)).toEqual({ you: 'Thanks', primnox: 'Safe journey.' });
  });

  it('can’t be given another’s copy: each opens under its own number', async () => {
    const [a, b] = [await makeShare('conv_1', chat, 1), await makeShare('conv_1', { ...chat, title: 'Another' }, 1)];
    kept.set(a.id, kept.get(b.id));
    await expect(openShare('https://s.example', readShareLink(at(linkOf(a))) as never)).rejects.toThrow(/can’t open/);
  });

  it('is told from the app’s own addresses, and from a broken one', () => {
    expect(readShareLink({ search: '', hash: '#/chat/conv_1' })).toBeNull();
    expect(readShareLink({ search: '?reset=1', hash: '#access_token=x' })).toBeNull();
    expect(readShareLink({ search: `?share=${'A'.repeat(22)}`, hash: '' })).toBe('broken');
    expect(readShareLink({ search: '?share=x', hash: `#${'k'.repeat(43)}` })).toBe('broken');
    expect(hashToPlace(`#${'k'.repeat(43)}`)).toBeNull();
  });
});

describe('what goes into it', () => {
  it('is what was said, and no file’s name, step, thinking or anything else', () => {
    const got = chatToShare('New Chat', [
      turn('', 'It is a rent agreement.', { assets: [{ name: 'rent-sam.pdf', sent: true }], thinking: 'secret thought', tools: [{ name: 'recall_memory' }] } as never),
      turn('Go on', 'Done.', { questions: [{ question: 'Which city?', answered: 'o1', options: [{ id: 'o1', label: 'Pune' }] }, { question: 'Skipped?', answered: null }], notes: [{ text: 'Quickly please' }] }),
      turn('', ''),
      turn('A PDF of it', '', { assets: [{ sent: false }] }),
    ], 7);
    expect(got).toEqual({ v: 1, title: 'A chat with Primnox', made: 7, turns: [{ you: '(Sent a file)', primnox: 'It is a rent agreement.' }, { you: 'Go on\n\nWhich city?\nPune\n\nQuickly please', primnox: 'Done.' }, { you: 'A PDF of it', primnox: '(Made a file)' }] });
  });
});

const show = (ui: React.ReactNode) => render(<PrimnoxFluentProvider>{ui}</PrimnoxFluentProvider>);
const turns = [turn('Which train?', 'The Shatabdi.'), turn('And back?', 'At 17:50.')];

describe('the window', () => {
  it('sends nothing until it is asked to, and then gives the link once', async () => {
    show(<ShareChat open onClose={() => {}} conversationId="conv_1" title="Trains to Pune" turns={turns} />);
    expect(await screen.findByText(/The whole chat, 2 messages/)).toBeInTheDocument();
    expect(sent.some((s) => s.method === 'POST')).toBe(false);
    await userEvent.click(screen.getByRole('radio', { name: /Only the last message/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Make a link' }));
    const box = (await screen.findByRole('textbox', { name: 'Link to this chat' })) as HTMLInputElement;
    const got = await openShare('https://s.example', readShareLink(at(box.value)) as never);
    expect(got.turns).toEqual([{ you: 'And back?', primnox: 'At 17:50.' }]);
    expect(sent.find((s) => s.method === 'POST')!.body.days).toBe(30);
    expect(screen.getByRole('button', { name: 'Update link' })).toBeInTheDocument();
  });

  it('has the link again when the chat is shared already: to copy, update and stop', async () => {
    const made = await makeShare('conv_1', chat, null, 'last');
    list = [made];
    sent = [];
    const copied = vi.fn(async () => undefined);
    Object.defineProperty(navigator, 'clipboard', { value: { writeText: copied }, configurable: true });
    show(<ShareChat open onClose={() => {}} conversationId="conv_1" title="Trains" turns={[...turns, turn('Thanks', 'Safe journey.')]} />);
    const box = (await screen.findByRole('textbox', { name: 'Link to this chat' })) as HTMLInputElement;
    expect(at(box.value).hash.slice(1)).toBe(made.key);
    expect(screen.getByRole('radio', { name: /Only the last message/ })).toBeChecked();
    await userEvent.click(screen.getByRole('button', { name: 'Copy' }));
    expect(copied).toHaveBeenCalledWith(box.value);
    await userEvent.click(screen.getByRole('button', { name: 'Update link' }));
    expect(await screen.findByText(/shows the chat as it is now/)).toBeInTheDocument();
    expect((await openShare('https://s.example', readShareLink(at(box.value)) as never)).turns).toEqual([{ you: 'Thanks', primnox: 'Safe journey.' }]);
    await userEvent.click(screen.getByRole('button', { name: 'Stop sharing' }));
    expect(await screen.findByText(/Nobody can open that link any more/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Make a link' })).toBeInTheDocument();
    expect(sent.filter((s) => s.method === 'DELETE').map((s) => s.path.split('/').pop())).toEqual([made.id]);
  });

  it('says of a link from another device that it can be stopped here, and copied there', async () => {
    list = [{ id: 'A'.repeat(22), conversation_id: 'conv_1', created_at: '2026-12-31T00:00:00Z', expires_at: null }, { id: 'B'.repeat(22), conversation_id: 'conv_2', created_at: '2026-12-31T00:00:00Z', expires_at: null }];
    show(<ShareChat open onClose={() => {}} conversationId="conv_1" title="Trains" turns={turns} />);
    await userEvent.click(await screen.findByRole('button', { name: 'Stop that link' }));
    await waitFor(() => expect(sent.filter((s) => s.method === 'DELETE').map((s) => s.path.split('/').pop())).toEqual(['A'.repeat(22)]));
  });
});

/* What leaves the browser for Primnox's server: this is the line the whole promise stands on. */
describe('Primnox Web', () => {
  it('sends the sealed copy and never the key, a word of the chat or its title; the key stays with the person’s settings', async () => {
    const out: string[] = [];
    const ids: string[] = [];
    const server = vi.fn(async (url: string, init: RequestInit = {}) => {
      out.push(`${init.method} ${url} ${JSON.stringify(init.headers)} ${String(init.body ?? '')}`);
      if (init.method === 'POST') ids.push(JSON.parse(String(init.body)).id);
      const answer = init.method === 'GET' ? { shares: ids.map((id) => ({ id, conversation_id: 'conv_1', created_at: '2026-12-31T00:00:00Z', expires_at: null })) } : { ok: true, expires_at: null };
      return new Response(JSON.stringify(answer), { status: 200, headers: { 'content-type': 'application/json' } });
    });
    const backend = new WebBackend({ kv: memoryKV(), shares: httpSharesApi('https://s.example', async () => 'token', server as never) });
    vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
      const r = await backend.handle(init.method ?? 'GET', new URL(url, WEB_API), init.body ? JSON.parse(String(init.body)) : undefined);
      return new Response(JSON.stringify(r.json), { status: r.status, headers: { 'content-type': 'application/json' } });
    });
    const made = await makeShare('conv_1', chat, 30, 'last');
    await renewShare(made, chat, 'all');
    const got = await fetch(`${WEB_API}/web/shares`).then((r) => r.json());
    expect(got.shares[0]).toMatchObject({ id: made.id, key: made.key, what: 'all' });
    expect(out.map((l) => l.split(' ')[0])).toEqual(['POST', 'PUT', 'GET']);
    for (const word of [made.key, 'Pune', 'Shatabdi', 'Which train', 'title', 'what']) expect(out.join('\n')).not.toContain(word);
    await fetch(`${WEB_API}/web/shares/${made.id}`, { method: 'DELETE' });
    expect(JSON.stringify((await fetch(`${WEB_API}/web/shares`).then((r) => r.json())).shares)).not.toContain(made.key);
  });
});

describe('Settings', () => {
  it('lists the links by their chat’s name, and stops one', async () => {
    list = [{ id: 'A'.repeat(22), conversation_id: 'conv_1', created_at: '2026-12-31T00:00:00Z', expires_at: null }, { id: 'B'.repeat(22), conversation_id: 'conv_gone', created_at: '2026-12-31T00:00:00Z', expires_at: '2027-01-30T00:00:00Z' }];
    show(<SharedChatsSection />);
    expect(await screen.findByText('Trains to Pune')).toBeInTheDocument();
    expect(screen.getByText('A chat that isn’t in your list')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Stop sharing Trains to Pune' }));
    await waitFor(() => expect(screen.queryByText('Trains to Pune')).toBeNull());
  });

  it('a deleted chat’s links are stopped, and no other chat is told of', async () => {
    stopSharesOf('conv_private');
    expect(sent).toEqual([]);
    await makeShare('conv_1', chat, 1);
    stopSharesOf('conv_1');
    await waitFor(() => expect(sent.at(-1)).toMatchObject({ method: 'DELETE', path: expect.stringMatching(/\/of\/conv_1$/) }));
  });
});

describe('the page others see', () => {
  const page = async (c: Chat | Record<string, unknown>) => {
    const made = await makeShare('conv_1', c as Chat, 1);
    return show(<SharedChat link={readShareLink(at(linkOf(made))) as never} base="https://s.example" />);
  };

  it('shows it, says who didn’t check it, and reports it only after a second press', async () => {
    await page(chat);
    expect(await screen.findByRole('heading', { name: 'Trains to Pune' })).toBeInTheDocument();
    expect(await screen.findByText('Shatabdi')).toBeInTheDocument();
    expect(screen.getByText(/Primnox hasn’t checked what is in it/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Report this chat' }));
    expect(sent.some((s) => s.path.endsWith('/report'))).toBe(false);
    await userEvent.click(screen.getByRole('button', { name: 'Report it' }));
    expect(await screen.findByText(/Thank you/)).toBeInTheDocument();
  });

  it('runs nothing, asks for nothing and fetches nothing that is written in it', async () => {
    const evil = '<script>window.pwned=1</script><img src=x onerror="window.pwned=1"><iframe src="https://evil.example"></iframe><form action="https://evil.example"><input name="password" type="password"></form>\n\n[Sign in](javascript:alert(1)) ![p](https://evil.example/p.png)';
    const { container } = await page({ v: 1, title: evil, made: 1, turns: [{ you: evil, primnox: evil }] });
    await screen.findByRole('heading', { level: 1 });
    // Once its HTML is drawn as HTML. The password box is by then what a list's tick is: a box nobody can write in.
    await waitFor(() => expect(container.querySelector('input')).not.toBeNull(), { timeout: 8000 });
    expect([...container.querySelectorAll('input')].every((i) => i.type === 'checkbox' && i.disabled)).toBe(true);
    expect((window as any).pwned).toBeUndefined();
    expect(container.querySelector('script, iframe, form, img[src^="http"], a[href^="javascript"]')).toBeNull();
  });

  it.each([[{ v: 2, turns: [] }], [{ v: 1, turns: 'x' }], [{ v: 1 }]])('says so when it is no chat it knows: %j', async (c) => {
    await page(c);
    expect(await screen.findByText(/newer Primnox/)).toBeInTheDocument();
  });

  it('says what is wrong with a link that isn’t whole, or doesn’t work any more', async () => {
    const { unmount } = show(<SharedChat link="broken" base="https://s.example" />);
    expect(await screen.findByText(/isn’t whole/)).toBeInTheDocument();
    unmount();
    show(<SharedChat link={{ id: 'Z'.repeat(22), key: 'k'.repeat(43) }} base="https://s.example" />);
    expect(await screen.findByText(/doesn’t work any more/)).toBeInTheDocument();
  });
});
