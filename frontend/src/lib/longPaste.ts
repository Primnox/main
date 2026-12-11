/* A very long paste becomes a file chip, as it does in Claude: the message box
 * stays a place to type, and the question isn't buried under what was pasted. */

export const LONG_PASTE_CHARS = 4000;
export const LONG_PASTE_LINES = 100;

/** The paste as a text file, or null when it should stay in the box. */
export function pastedAsFile(text: string): File | null {
  if (!text.trim()) return null;
  // A pasted command still has to run as one.
  if (text.startsWith('/')) return null;
  if (text.length < LONG_PASTE_CHARS && text.split('\n').length < LONG_PASTE_LINES) return null;
  return new File([text], 'pasted-text.txt', { type: 'text/plain' });
}
