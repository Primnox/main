import { describe, expect, it } from 'vitest';
import { LONG_PASTE_CHARS, pastedAsFile } from '../src/lib/longPaste';

describe('a very long paste', () => {
  it('becomes a text file with everything in it', async () => {
    const text = 'x'.repeat(LONG_PASTE_CHARS + 1);
    const file = pastedAsFile(text)!;
    expect(file.name).toBe('pasted-text.txt');
    expect(file.size).toBe(text.length);
  });

  it('counts many short lines as long too', () => {
    expect(pastedAsFile('a\n'.repeat(150))).not.toBeNull();
  });

  it('leaves ordinary pastes, commands and blank text in the box', () => {
    expect(pastedAsFile('a short sentence')).toBeNull();
    expect(pastedAsFile('/study ' + 'x'.repeat(LONG_PASTE_CHARS))).toBeNull();
    expect(pastedAsFile(' \n'.repeat(5000))).toBeNull();
  });
});
