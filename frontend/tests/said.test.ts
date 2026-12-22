import { describe, expect, it } from 'vitest';
import { httpDevicesApi } from '../src/web/devices';
import { said } from '../src/web/said';

const OURS = 'Primnox’s server didn’t take that. Try again.';

describe('what a refusal says to a person', () => {
  it('is the server’s own sentence when it wrote one', () => {
    expect(said({ error: 'Managers can add and remove beta testers. Ask an admin to change admins and managers.' }, OURS)).toMatch(/^Managers can/);
    expect(said({ error: 'account_full', message: 'Your account’s storage is full. Delete some chats to make room.' }, OURS)).toMatch(/^Your account’s storage/);
  });

  it('is never a code, a bare word or a route', () => {
    for (const raw of [{ error: 'not found' }, { error: 'Not Found', message: 'Route GET:/account/devices not found' }, { error: 'rate_limited' }, { error: { a: 1 } }, {}, null, '<html>'])
      expect(said(raw, OURS)).toBe(OURS);
  });

  it('holds for the list of signed-in devices', async () => {
    const api = httpDevicesApi('https://x.test', async () => 't', (async () => Response.json({ error: 'not found' }, { status: 404 })) as unknown as typeof fetch);
    await expect(api.list()).rejects.toThrow(OURS);
  });
});
