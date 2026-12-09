import { describe, expect, it } from 'vitest';
import { allowOrigin, parseOrigins } from './cors.js';

describe('CLIENT_ORIGIN list', () => {
  const allowed = parseOrigins(' https://primnox-tester.onrender.com, https://tester.primnox.tech/ ');

  it('splits, trims and drops trailing slashes', () => {
    expect(allowed).toEqual(['https://primnox-tester.onrender.com', 'https://tester.primnox.tech']);
  });

  it('answers each listed site with its own origin', () => {
    expect(allowOrigin(allowed, 'https://tester.primnox.tech')).toBe('https://tester.primnox.tech');
    expect(allowOrigin(allowed, 'https://primnox-tester.onrender.com')).toBe(
      'https://primnox-tester.onrender.com',
    );
  });

  it('sends nothing to an unlisted site or a request with no origin', () => {
    expect(allowOrigin(allowed, 'https://evil.example')).toBeNull();
    expect(allowOrigin(allowed, undefined)).toBeNull();
  });

  it('keeps * meaning any site', () => {
    expect(allowOrigin(parseOrigins('*'), 'https://anything.example')).toBe('*');
  });
});
