import { describe, expect, it } from 'vitest';
import { backendAddress } from '../src/lib/crs';

/* Which backend the screen talks to (src-tauri/src/backend.rs picks the port). */
describe('backendAddress', () => {
  it('uses the port the shell started the backend on', () => {
    expect(backendAddress('http://127.0.0.1:51234', undefined)).toBe('http://127.0.0.1:51234');
  });

  it('takes nothing from the window but a loopback address', () => {
    expect(backendAddress('https://evil.example', undefined)).toBe('http://127.0.0.1:4109');
    expect(backendAddress('http://127.0.0.1:4109/../x', undefined)).toBe('http://127.0.0.1:4109');
    expect(backendAddress(42, undefined)).toBe('http://127.0.0.1:4109');
  });

  it('without the shell: the dev setting, else 4109', () => {
    expect(backendAddress(undefined, 'http://127.0.0.1:4120/')).toBe('http://127.0.0.1:4120');
    expect(backendAddress(undefined, undefined)).toBe('http://127.0.0.1:4109');
  });
});
