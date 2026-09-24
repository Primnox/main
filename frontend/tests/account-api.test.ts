import { afterEach, describe, expect, it, vi } from 'vitest';
import { API, ApiError, api } from '../src/lib/crs';

const reply = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

describe('account API client', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('calls every account route with POST except the read', async () => {
    const fetchMock = vi.fn(async () => reply(200, { state: 'signed_out' }));
    vi.stubGlobal('fetch', fetchMock);
    await api.account();
    await api.signinPassword('ada@example.com', 'pw');
    await api.signupPassword('ada@example.com', 'pw');
    await api.signinGithub();
    await api.signinCancel();
    await api.signout();
    await api.githubConnect();
    await api.githubOpen();
    await api.githubCancel();
    await api.githubDisconnect();
    await api.backupEnable();
    await api.backupDisable();
    await api.backupRun();
    await api.backupConfirmOwner();
    await api.openAccountPage('install');
    const calls = fetchMock.mock.calls.map(([url, init]) => `${(init as RequestInit | undefined)?.method ?? 'GET'} ${String(url).replace(API, '')}`);
    expect(calls).toEqual([
      'GET /account',
      'POST /account/signin/password',
      'POST /account/signup/password',
      'POST /account/signin/github',
      'POST /account/signin/cancel',
      'POST /account/signout',
      'POST /account/github/connect',
      'POST /account/github/open',
      'POST /account/github/cancel',
      'POST /account/github/disconnect',
      'POST /account/backup/enable',
      'POST /account/backup/disable',
      'POST /account/backup/run',
      'POST /account/backup/confirm_owner',
      'POST /account/open',
    ]);
  });

  it('sends credentials as JSON in the body, never in the URL', async () => {
    const fetchMock = vi.fn(async () => reply(200, { state: 'signed_in' }));
    vi.stubGlobal('fetch', fetchMock);
    await api.signinPassword('ada@example.com', 'hunter2');
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).not.toContain('hunter2');
    expect(url).not.toContain('ada%40example.com');
    expect(JSON.parse(String(init.body))).toEqual({ email: 'ada@example.com', password: 'hunter2' });
    expect((init.headers as Record<string, string>)['Content-Type']).toBe('application/json');
  });

  it('surfaces {code, message} refusals intact', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => reply(409, {
      detail: { code: 'vault_off', message: 'Turn on encryption first.' },
    })));
    const err = await api.backupEnable().catch((e) => e);
    expect(err).toBeInstanceOf(ApiError);
    expect(err).toBeInstanceOf(Error);
    expect(err.code).toBe('vault_off');
    expect(err.status).toBe(409);
    expect(err.message).toBe('Turn on encryption first.');
  });

  it('keeps plain string details working for every older route', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => reply(400, { detail: 'text is required' })));
    const err = await api.vault().catch((e) => e);
    expect(err.message).toBe('text is required');
    expect(err.code).toBeNull();
  });
});
