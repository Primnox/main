/* The first screen's question when nothing can answer yet (app/account/ChooseModel.tsx). */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { api } from '../src/lib/crs';
import { ChooseModel } from '../src/app/account/ChooseModel';
import { makeAccount, renderWithAccount } from './account-helpers';

const profiles = (models: unknown[], running = true) => ({
  profiles: [{ name: 'Ollama (local)', kind: 'ollama', base_url: 'http://127.0.0.1:11434/v1', api_type: 'openai', model: '', models: [], has_key: false, active: false }],
  active: null, keyring: true, notes: {}, favourites: [], ollama: { running, host: 'http://127.0.0.1:11434', models },
});
const codex = (state: string) => ({ clis: [{ id: 'codex', name: 'Codex', vendor: 'OpenAI', state, version: null, install_command: '', sign_in_command: '', profile: 'Codex', problem: null }] });

const credits = (over: object = {}) => ({ has: false, paused_until: null, request: null, can_ask: false, in_use: false, ...over });
const answers = (...all: { status?: number; body: unknown }[]) => {
  const f = vi.fn(async (..._a: unknown[]) => {
    const next = all.length > 1 ? all.shift()! : all[0]!;
    return new Response(JSON.stringify(next.body), { status: next.status ?? 200, headers: { 'content-type': 'application/json' } });
  });
  vi.stubGlobal('fetch', f);
  return f;
};

beforeEach(() => {
  answers({ body: credits() });
  vi.spyOn(api, 'subscriptionClis').mockResolvedValue(codex('not_installed') as never);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('choosing a first model', () => {
  it('offers a model Ollama already has, and one press uses it', async () => {
    vi.spyOn(api, 'models').mockResolvedValue(profiles([{ name: 'gemma4:9b' }]));
    const use = vi.spyOn(api, 'useModel').mockResolvedValue({} as never);
    const activate = vi.spyOn(api, 'activateModel').mockResolvedValue({});
    const done = vi.fn();
    renderWithAccount(<ChooseModel onDone={done} />, makeAccount());
    await userEvent.click(await screen.findByRole('button', { name: 'Use gemma4:9b' }));
    await waitFor(() => expect(done).toHaveBeenCalledOnce());
    expect(use).toHaveBeenCalledWith('Ollama (local)', 'gemma4:9b');
    expect(activate).toHaveBeenCalledWith('Ollama (local)');
  });

  it('says how to get one when there is none, and looks again when asked', async () => {
    const models = vi.spyOn(api, 'models').mockResolvedValue(profiles([], false));
    renderWithAccount(<ChooseModel onDone={() => undefined} />, makeAccount());
    expect(await screen.findByRole('link', { name: 'Get Ollama' })).toHaveAttribute('href', 'https://ollama.com/download');
    models.mockResolvedValue(profiles([{ name: 'qwen3.5:4b' }]));
    await userEvent.click(screen.getAllByRole('button', { name: 'Look again' })[0]);
    expect(await screen.findByRole('button', { name: 'Use qwen3.5:4b' })).toBeEnabled();
  });

  it('a plan that is signed in is one press, and what goes wrong is said', async () => {
    vi.spyOn(api, 'models').mockResolvedValue(profiles([], false));
    vi.mocked(api.subscriptionClis).mockResolvedValue(codex('ready') as never);
    const act = vi.spyOn(api, 'subscriptionCliAction').mockRejectedValueOnce(new Error('Codex is not signed in. Sign in first.')).mockResolvedValue({});
    const done = vi.fn();
    renderWithAccount(<ChooseModel onDone={done} />, makeAccount());
    await userEvent.click(await screen.findByRole('button', { name: 'Use my plan' }));
    expect(await screen.findByText(/Codex is not signed in/)).toBeVisible();
    expect(done).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Use my plan' }));
    await waitFor(() => expect(done).toHaveBeenCalledOnce());
    expect(act).toHaveBeenLastCalledWith('codex', 'use');
  });

  it('asks Primnox for AI credits, and says that it has', async () => {
    vi.spyOn(api, 'models').mockResolvedValue(profiles([], false));
    const f = answers({ body: credits({ can_ask: true }) }, { body: credits({ request: { state: 'pending', at: '2026-12-28T10:00:00Z', answered_at: null } }) });
    renderWithAccount(<ChooseModel onDone={() => undefined} />, makeAccount());
    await userEvent.click(await screen.findByRole('button', { name: 'Ask for credits' }));
    expect(await screen.findByText(/You’ve asked/)).toBeVisible();
    expect(String(f.mock.calls.at(-1)![0])).toMatch(/\/web\/beta-credit\/request$/);
  });

  it('credits in use on another PC are moved only when asked to', async () => {
    vi.spyOn(api, 'models').mockResolvedValue(profiles([], false));
    const f = answers({ body: credits({ has: true }) }, { status: 409, body: { detail: 'Your AI credits are being used on another PC. Use them here instead, and that PC stops.' } }, { body: credits({ has: true, in_use: true }) });
    const done = vi.fn();
    renderWithAccount(<ChooseModel onDone={done} />, makeAccount());
    await userEvent.click(await screen.findByRole('button', { name: 'Use my credits' }));
    expect(await screen.findByText(/being used on another PC/)).toBeVisible();
    expect(done).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Use them here instead' }));
    await waitFor(() => expect(done).toHaveBeenCalledOnce());
    expect(JSON.parse((f.mock.calls.at(-1)![1] as RequestInit).body as string)).toEqual({ replace: true });
  });

  it('can be left for later', async () => {
    vi.spyOn(api, 'models').mockResolvedValue(profiles([], false));
    const done = vi.fn();
    renderWithAccount(<ChooseModel onDone={done} />, makeAccount());
    await userEvent.click(await screen.findByRole('button', { name: 'Later' }));
    expect(done).toHaveBeenCalledOnce();
  });
});
