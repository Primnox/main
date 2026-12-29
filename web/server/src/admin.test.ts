import { describe, expect, it } from 'vitest';
import { mayChange, normEmail } from './admin-rules.js';

const admin = { email: 'boss@example.com', role: 'admin' as const };
const manager = { email: 'mgr@example.com', role: 'manager' as const };

describe('who may change roles', () => {
  it('an admin gives and removes any role', () => {
    expect(mayChange(admin, { email: 'a@x.io', current: null }, 'manager').ok).toBe(true);
    expect(mayChange(admin, { email: 'a@x.io', current: 'manager' }, 'admin').ok).toBe(true);
    expect(mayChange(admin, { email: 'a@x.io', current: 'admin' }, null).ok).toBe(true);
  });

  it('an admin can’t remove their own admin role', () => {
    const out = mayChange(admin, { email: 'boss@example.com', current: 'admin' }, 'manager');
    expect(out).toEqual({ ok: false, reason: expect.stringContaining('your own admin role') });
  });

  it('a manager adds and removes beta testers, and nothing else', () => {
    expect(mayChange(manager, { email: 'a@x.io', current: null }, 'beta_tester').ok).toBe(true);
    expect(mayChange(manager, { email: 'a@x.io', current: 'beta_tester' }, null).ok).toBe(true);
    expect(mayChange(manager, { email: 'a@x.io', current: null }, 'manager').ok).toBe(false);
    expect(mayChange(manager, { email: 'a@x.io', current: 'admin' }, null).ok).toBe(false);
    expect(mayChange(manager, { email: 'a@x.io', current: 'manager' }, 'beta_tester').ok).toBe(false);
  });

  it('beta testers and people with no role change nothing', () => {
    expect(mayChange({ email: 't@x.io', role: 'beta_tester' }, { email: 'a@x.io', current: null }, 'beta_tester').ok).toBe(false);
    expect(mayChange({ email: 't@x.io', role: null }, { email: 't@x.io', current: null }, 'admin').ok).toBe(false);
  });

  it('emails are trimmed, lower-cased and checked', () => {
    expect(normEmail('  Someone@Example.COM ')).toBe('someone@example.com');
    expect(normEmail('not an email')).toBeNull();
    expect(normEmail(42)).toBeNull();
  });
});

import { isAdmin, isStaff, parseLimit, parseTurnStat } from './admin-rules.js';

describe('credit, chats and reply stats', () => {
  it('credit and chats are admins’ alone; managers are staff', () => {
    expect(isAdmin('admin')).toBe(true);
    expect(isAdmin('manager')).toBe(false);
    expect(isStaff('manager')).toBe(true);
    expect(isStaff('beta_tester')).toBe(false);
  });

  it('a limit is dollars from 0 to 100, or null for the default', () => {
    expect(parseLimit(undefined)).toBeUndefined();
    expect(parseLimit(null)).toBeNull();
    expect(parseLimit('')).toBeNull();
    expect(parseLimit('0.255')).toBe(0.26);
    expect(() => parseLimit(-1)).toThrow('0.01 to 100');
    expect(() => parseLimit('lots')).toThrow('0.01 to 100');
    // A window with a limit of 0 is one without a limit (tester-limits.ts), the opposite of what an admin means by it.
    for (const nothing of [0, '0', 0.001]) expect(() => parseLimit(nothing)).toThrow('switch their AI credits off');
  });

  it('a reply summary keeps numbers and a model, never text', () => {
    const s = parseTurnStat({ model: ' openrouter/auto ', status: 'completed', input_tokens: 812.4, output_tokens: 90, first_token_ms: 640, total_ms: 2100, text: 'my secret question' });
    expect(s).toEqual({
      model: 'openrouter/auto',
      input_tokens: 812,
      output_tokens: 90,
      first_token_ms: 640,
      total_ms: 2100,
      status: 'completed',
      error_code: null,
      tier: null,
      rerouted: false,
      served_model: null,
      reason: null,
    });
    // Fields older clients send (Jev's tier and switches, until 2026-12-18) are still read.
    expect(
      parseTurnStat({ model: 'Jev · low', status: 'completed', tier: 'low', rerouted: true, served_model: 'qwen/qwen3-32b', reason: 'free models busy', extra: 'x' }),
    ).toMatchObject({ tier: 'low', rerouted: true, served_model: 'qwen/qwen3-32b', reason: 'free models busy' });
    expect(parseTurnStat({ model: 'm', status: 'completed', tier: 'high', rerouted: 'yes' })).toMatchObject({ tier: null, rerouted: false });
    expect(JSON.stringify(s)).not.toContain('secret');
    expect(parseTurnStat({ model: 'm', status: 'failed', error_code: 'provider_auth; drop table' })?.error_code).toBe('provider_authdroptable');
    expect(parseTurnStat({ model: '', status: 'completed' })).toBeNull();
    expect(parseTurnStat({ model: 'm', status: 'weird' })).toBeNull();
  });
});
