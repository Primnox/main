/* "Summarise into a fresh session" (/compact): what the fresh one is told, and that older sessions' summaries are still known as such. */
import { describe, expect, it } from 'vitest';
import { COMPACT_PROMPT, isCompactTurn } from '../src/app/code/SessionExtras';

const turn = (userText: string) => ({ userText }) as Parameters<typeof isCompactTurn>[0];

describe('/compact', () => {
  it('asks for the rules that were given, not only for the work', () => {
    for (const part of ['every rule and limit I gave', 'what not to touch', "what was tried and didn't work", 'exactly as they are', 'what is left to do']) {
      expect(COMPACT_PROMPT).toContain(part);
    }
  });

  it('knows its own turns, and those from before the prompt asked for more', () => {
    expect(isCompactTurn(turn(COMPACT_PROMPT))).toBe(true);
    expect(isCompactTurn(turn('Write a compact summary of this session so it can continue in a fresh one: the goal, what was decided, which files changed and how, where things stand now, and what is left to do. Plain and specific, no preamble.'))).toBe(true);
    expect(isCompactTurn(turn('Write a compact summary of the readme'))).toBe(false);
  });
});
