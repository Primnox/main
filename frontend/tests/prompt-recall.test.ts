import { describe, expect, it } from 'vitest';
import { lastPrompt, wantsRecall } from '../src/app/promptRecall';

const key = (over = {}) => ({ key: 'ArrowUp', shiftKey: false, altKey: false, ctrlKey: false, metaKey: false, ...over });

describe('recalling the last prompt', () => {
  it('takes the newest non-blank prompt, skipping ones Primnox wrote', () => {
    expect(lastPrompt(['a', 'b', 'Continue from where you stopped.'], ['Continue from where you stopped.'])).toBe('b');
    expect(lastPrompt([])).toBeNull();
    expect(lastPrompt(['  ', ''])).toBeNull();
  });
  it('only on a bare Up in an empty box', () => {
    expect(wantsRecall(key(), '')).toBe(true);
    expect(wantsRecall(key(), ' ')).toBe(false);
    expect(wantsRecall(key({ key: 'ArrowDown' }), '')).toBe(false);
    for (const m of ['shiftKey', 'altKey']) expect(wantsRecall(key({ [m]: true }), '')).toBe(false);
  });
  it('Ctrl+Up or Cmd+Up also brings it back, but never over typed text', () => {
    expect(wantsRecall(key({ ctrlKey: true }), '')).toBe(true);
    expect(wantsRecall(key({ metaKey: true }), '  ')).toBe(true);
    expect(wantsRecall(key({ ctrlKey: true }), 'half a thought')).toBe(false);
    expect(wantsRecall(key({ ctrlKey: true, shiftKey: true }), '')).toBe(false);
  });
});
