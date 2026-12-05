/* Errors on screen keep what the backend said; only the browser's words for
 * "nothing is listening" turn into a sentence. */
import { describe, expect, it } from 'vitest';
import { ApiError, SERVICE_DOWN, errorText } from '../src/lib/crs';

describe('errorText', () => {
  it('puts a refused connection in words, in every browser’s phrasing', () => {
    for (const m of ['Failed to fetch', 'NetworkError when attempting to fetch resource.', 'Load failed']) {
      expect(errorText(new TypeError(m), 'x')).toBe(SERVICE_DOWN);
    }
  });

  it('keeps the backend’s reason, a bug’s text, and the fallback for nothing', () => {
    expect(errorText(new ApiError('name: too long', 422, null), 'x')).toBe('name: too long');
    expect(errorText(new TypeError("Cannot read properties of undefined (reading 'id')"), 'x')).toMatch(/Cannot read/);
    expect(errorText('boom', 'Could not load files.')).toBe('Could not load files.');
    expect(errorText(new Error(''), 'Could not load files.')).toBe('Could not load files.');
  });
});
