/* The first screens (app/setup): who gets them, what each answer changes, and that nothing is kept that nobody agreed to. */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { api } from '../src/lib/crs';
import { AccountGate } from '../src/app/account/AccountGate';
import { forgetDeskFirst, inOrder } from '../src/app/desk/first';
import { STARTERS } from '../src/app/desk/things';
import { showCalled } from '../src/app/called';
import { showSetup } from '../src/app/setup/state';
import { connected, makeAccount, signedOut } from './account-helpers';

let stored: Record<string, unknown>;
let chats: { id: string; turn_count: number }[];
let answers: string;
const tunables = vi.fn(async (_: Record<string, number>) => ({}));

beforeEach(() => {
  localStorage.clear();
  forgetDeskFirst();
  showCalled('');
  showSetup(false);
  stored = {};
  chats = [];
  answers = 'http://127.0.0.1:11434/v1';
  tunables.mockClear();
  vi.spyOn(api, 'account').mockResolvedValue(makeAccount({}, { state: 'ready' }, connected));
  vi.spyOn(api, 'settings').mockImplementation(async () => ({ stored: { ...stored } }));
  vi.spyOn(api, 'writeSettings').mockImplementation(async (v) => { Object.assign(stored, v); return { stored: v, rejected: {} }; });
  vi.spyOn(api, 'listConversations').mockImplementation(async () => ({ conversations: chats, folders: [] }));
  vi.spyOn(api, 'health').mockImplementation(async () => ({ model: { model: 'gemma4:9b', base_url: answers } }) as never);
  vi.spyOn(api, 'tunables').mockResolvedValue({ tunables: [{ key: 'memory.paused', value: 0 }] } as never);
  vi.spyOn(api, 'setTunables').mockImplementation(tunables as never);
  vi.spyOn(api, 'parts').mockResolvedValue({ mirror: { status: 'ready', bytes: 1 }, memory: { status: 'ready', bytes: 1 } } as never);
});
afterEach(() => vi.restoreAllMocks());

const open = () =>
  render(
    <PrimnoxFluentProvider>
      <AccountGate>
        <div>the app</div>
      </AccountGate>
    </PrimnoxFluentProvider>,
  );
const press = async (name: string | RegExp) => userEvent.click(await screen.findByRole('button', { name }));
const heading = (name: string) => screen.findByRole('heading', { level: 1, name });

describe('who gets them', () => {
  it('somebody with nothing in Primnox yet, once', async () => {
    const first = open();
    await heading('Hello. What should Primnox call you?');
    expect(screen.queryByText('the app')).not.toBeInTheDocument();
    await press('Skip the rest');
    expect(await screen.findByText('the app')).toBeInTheDocument();
    expect(stored['setup.done']).toBe('yes');
    first.unmount();
    localStorage.clear();                       // the engine remembers too
    open();
    expect(await screen.findByText('the app')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('nobody who has a chat, and nobody whose engine can\u2019t say', async () => {
    chats = [{ id: 'c', turn_count: 3 }];
    const had = open();
    expect(await screen.findByText('the app')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    had.unmount();
    localStorage.clear();
    chats = [];
    vi.mocked(api.settings).mockRejectedValue(new Error('no'));
    open();
    expect(await screen.findByText('the app')).toBeInTheDocument();
  });

  it('asks only what isn\u2019t settled: a model where nothing answers, a copy where there is none', async () => {
    open();
    expect(await screen.findByRole('img', { name: 'Step 1 of 3' })).toBeInTheDocument();
  });

  it('straight after the first sign-in, with both of the old questions among them', async () => {
    answers = 'local://echo';
    vi.mocked(api.account).mockResolvedValue(signedOut());
    vi.spyOn(api, 'signinPassword').mockResolvedValue(makeAccount());
    vi.spyOn(api, 'models').mockResolvedValue({ profiles: [], active: null } as never);
    vi.spyOn(api, 'subscriptionClis').mockResolvedValue({ clis: [] } as never);
    open();
    await userEvent.type(await screen.findByLabelText(/Email/), 'ada@example.com');
    await userEvent.type(screen.getByLabelText(/Password/), 'hunter2');
    await press('Sign in');
    expect(await screen.findByRole('img', { name: 'Step 1 of 5' })).toBeInTheDocument();
    await press('Continue');
    await press('Continue');
    await press('Continue');
    await heading('What should answer you?');
    await press('Choose later');
    await heading('Keep a copy');
    expect(screen.getByRole('button', { name: 'Turn on backup' })).toBeInTheDocument();
    await press('Not now');
    expect(await screen.findByText('the app')).toBeInTheDocument();
    expect(screen.queryByText('Keep an encrypted backup on GitHub?')).not.toBeInTheDocument();
  });
});

describe('what the answers do', () => {
  it('the name on Home changes as it is typed, and is kept', async () => {
    open();
    const box = await screen.findByLabelText('Your name');
    expect(box).toHaveValue('Ada');
    await userEvent.clear(box);
    await userEvent.type(box, 'Countess{Enter}');
    await heading('Choose how it looks');
    await waitFor(() => expect(stored['person.name']).toBe('Countess'));
  });

  it('a name that was only offered isn\u2019t kept when it is skipped', async () => {
    open();
    await screen.findByLabelText('Your name');
    await press('Skip the rest');
    await screen.findByText('the app');
    expect(stored).not.toHaveProperty('person.name');
  });

  it('what it is for puts those ways to start first, in the order they were pressed', async () => {
    open();
    await press(/^Coding/);
    await press(/^Learning/);
    expect(JSON.parse(localStorage.getItem('primnox.deskFirst')!)).toEqual(['code', 'learn']);
    expect(inOrder(STARTERS, ['code', 'learn']).map((t) => t.id)).toEqual(['code', 'learn', 'plan', 'make', 'day']);
    await press(/^Coding/);
    expect(JSON.parse(localStorage.getItem('primnox.deskFirst')!)).toEqual(['learn']);
  });

  it('what it does by itself can be switched off, and one that isn\u2019t saved goes back and says so', async () => {
    open();
    await press('Continue');
    await press('Continue');
    await heading('What it does by itself');
    const memory = await screen.findByRole('switch', { name: 'Remembers what you tell it' });
    expect(memory).toBeChecked();
    await userEvent.click(memory);
    expect(tunables).toHaveBeenCalledWith({ 'memory.paused': 1 });
    const names = screen.getByRole('switch', { name: 'Hides names from cloud models' });
    vi.mocked(api.writeSettings).mockResolvedValueOnce({ stored: {}, rejected: { 'privacy.mirror_enabled': 'no' } });
    await userEvent.click(names);
    expect(await screen.findByRole('alert')).toHaveTextContent('That wasn\u2019t saved.');
    expect(names).toBeChecked();
  });

  it('says so when the part that finds names was left out', async () => {
    vi.mocked(api.parts).mockResolvedValue({ mirror: { status: 'declined', bytes: 1 }, memory: { status: 'ready', bytes: 1 } } as never);
    open();
    await press('Continue');
    await press('Continue');
    expect(await screen.findByText(/You left out the part that finds names/)).toBeInTheDocument();
  });

  it('goes on where somebody left to get a model', async () => {
    answers = 'local://echo';
    vi.spyOn(api, 'models').mockResolvedValue({ profiles: [], active: null } as never);
    vi.spyOn(api, 'subscriptionClis').mockResolvedValue({ clis: [] } as never);
    const first = open();
    await press('Continue');
    await press('Continue');
    await press('Continue');
    await heading('What should answer you?');
    first.unmount();
    open();
    await heading('What should answer you?');
  });
});

it('comes again from Settings over the app, which stays, and Escape closes it', async () => {
  localStorage.setItem('primnox.setupDone', '1');
  open();
  const app = await screen.findByText('the app');
  showSetup(true);
  const over = await screen.findByRole('dialog', { name: 'Setting up Primnox' });
  expect(within(over).getByRole('button', { name: 'Close' })).toBeInTheDocument();
  expect(app).toBeInTheDocument();
  await userEvent.keyboard('{Escape}');
  await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  expect(app).toBeInTheDocument();
});
