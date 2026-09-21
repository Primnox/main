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
    await api.signinStart();
    await api.signinOpen();
    await api.signinCancel();
    await api.signout();
    await api.backupEnable();
    await api.backupDisable();
    await api.backupRun();
    await api.backupConfirmOwner();
    const calls = fetchMock.mock.calls.map(([url, init]) => `${(init as RequestInit | undefined)?.method ?? 'GET'} ${String(url).replace(API, '')}`);
    expect(calls).toEqual([
      'GET /account',
      'POST /account/signin/start',
      'POST /account/signin/open',
      'POST /account/signin/cancel',
      'POST /account/signout',
      'POST /account/backup/enable',
      'POST /account/backup/disable',
      'POST /account/backup/run',
      'POST /account/backup/confirm_owner',
    ]);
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
