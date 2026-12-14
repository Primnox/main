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
