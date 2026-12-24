import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';
import { pickVoice, pieces, speakable, useReadAloud } from '../src/app/speech';

/* Tracker 1.12: read a reply aloud, with a voice on this device only. */

describe('speakable', () => {
  it('a code block is named, not spelled out', () => {
    const s = speakable('Try this:\n\n```js\nconst x = a?.b ?? {};\n```\n\nDone.');
    expect(s).toContain('(A code block.)');
    expect(s).not.toContain('??');
  });
  it('says which of a list are done and which are not', () => {
    expect(speakable('- [x] Book the van\n- [ ] Buy boxes')).toBe('• Done: Book the van\n• To do: Buy boxes');
  });
  it('an unclosed code block (reply cut short) is still left out', () => {
    expect(speakable('Here:\n```py\nprint(1)')).not.toContain('print');
  });
  it('links read as their words, bare addresses as "a link"', () => {
    const s = speakable('See [the docs](https://x.dev/a) or https://y.dev/b now.');
    expect(s).toBe('See the docs or a link now.');
  });
  it('emphasis and headings read as words', () => {
    expect(speakable('# Plan\n\n**Bold** and _soft_.')).toBe('Plan\n\nBold and soft.');
  });
  it('empty stays empty', () => {
    expect(speakable('')).toBe('');
    expect(speakable('```\n```')).toBe('(A code block.)');
  });
});

describe('pieces', () => {
  it('short text is one piece', () => {
    expect(pieces('One. Two.')).toEqual(['One. Two.']);
  });
  it('long text splits at sentences, none over the limit', () => {
    const text = Array.from({ length: 30 }, (_, i) => `Sentence number ${i} is here.`).join(' ');
    const p = pieces(text, 100);
    expect(p.length).toBeGreaterThan(5);
    expect(p.every((x) => x.length <= 100)).toBe(true);
    expect(p.join(' ').replace(/\s+/g, ' ')).toBe(text);
  });
  it('one huge sentence with no stops is cut at spaces', () => {
    const p = pieces('word '.repeat(200).trim(), 50);
    expect(p.every((x) => x.length <= 50 && !x.startsWith(' '))).toBe(true);
    expect(p.join(' ').split(' ').length).toBe(200);
  });
  it('a word longer than the limit is still cut, not looped on', () => {
    const p = pieces('x'.repeat(130), 50);
    expect(p.join('')).toBe('x'.repeat(130));
  });
  it('paragraphs are separate pieces', () => {
    expect(pieces('First para.\n\nSecond para.')).toEqual(['First para.', 'Second para.']);
  });
  it('nothing → nothing', () => {
    expect(pieces('')).toEqual([]);
    expect(pieces('   ')).toEqual([]);
  });
});

describe('pickVoice', () => {
  const v = (name: string, lang: string, localService: boolean, isDefault = false) => ({ name, lang, localService, default: isDefault });
  it('never an online voice, even the only one in the language', () => {
    expect(pickVoice([v('Natural', 'en-US', false)], 'en-US')).toBeNull();
  });
  it('the local voice for the language, default first', () => {
    const voices = [v('Online', 'en-US', false, true), v('David', 'en-US', true), v('Zira', 'en-US', true, true), v('Hedda', 'de-DE', true)];
    expect(pickVoice(voices, 'en-US')?.name).toBe('Zira');
  });
  it('same language family when the region differs', () => {
    expect(pickVoice([v('Hedda', 'de-DE', true), v('George', 'en-GB', true)], 'en-US')?.name).toBe('George');
  });
  it('another local voice rather than none', () => {
    expect(pickVoice([v('Hedda', 'de-DE', true)], 'en-US')?.name).toBe('Hedda');
  });
  it('no voices at all → none', () => {
    expect(pickVoice([], 'en')).toBeNull();
  });
});

describe('useReadAloud', () => {
  let spoken: { text: string; voice: unknown; onend?: () => void }[];
  let voices: { name: string; lang: string; localService: boolean; default?: boolean }[];
  const cancel = vi.fn();
  beforeEach(() => {
    spoken = [];
    voices = [{ name: 'Zira', lang: 'en-US', localService: true, default: true }];
    cancel.mockReset();
    (globalThis as any).SpeechSynthesisUtterance = class {
      text: string; voice: unknown; lang = ''; onend?: () => void; onerror?: () => void;
      constructor(t: string) { this.text = t; }
    };
    (window as any).speechSynthesis = {
      getVoices: () => voices,
      speak: (u: any) => spoken.push(u),
      cancel,
      addEventListener: () => {},
      removeEventListener: () => {},
    };
  });
  afterEach(() => {
    delete (window as any).speechSynthesis;
  });

  it('reads in pieces with the local voice, and says when it is done', () => {
    const { result } = renderHook(() => useReadAloud('c1'));
    expect(result.current.available).toBe(true);
    act(() => result.current.toggle('t1', 'One. '.repeat(100)));
    expect(result.current.reading).toBe('t1');
    expect(spoken.length).toBeGreaterThan(1);
    expect((spoken[0].voice as any).name).toBe('Zira');
    act(() => spoken[spoken.length - 1].onend?.());
    expect(result.current.reading).toBeNull();
  });
  it('the same button again stops it', () => {
    const { result } = renderHook(() => useReadAloud('c1'));
    act(() => result.current.toggle('t1', 'Hello.'));
    act(() => result.current.toggle('t1', 'Hello.'));
    expect(result.current.reading).toBeNull();
    expect(cancel).toHaveBeenCalled();
  });
  it('another reply replaces the one being read; the old one ending later changes nothing', () => {
    const { result } = renderHook(() => useReadAloud('c1'));
    act(() => result.current.toggle('t1', 'First.'));
    const old = spoken[spoken.length - 1];
    act(() => result.current.toggle('t2', 'Second.'));
    act(() => old.onend?.());
    expect(result.current.reading).toBe('t2');
  });
  it('switching conversation stops reading', () => {
    const { result, rerender } = renderHook(({ c }) => useReadAloud(c), { initialProps: { c: 'c1' } });
    act(() => result.current.toggle('t1', 'Hello.'));
    rerender({ c: 'c2' });
    expect(result.current.reading).toBeNull();
  });
  it('only online voices: not offered, and nothing is spoken', () => {
    voices = [{ name: 'Natural', lang: 'en-US', localService: false }];
    const { result } = renderHook(() => useReadAloud('c1'));
    expect(result.current.available).toBe(false);
    act(() => result.current.toggle('t1', 'Hello.'));
    expect(spoken).toEqual([]);
  });
  it('a reply with nothing to say speaks nothing', () => {
    const { result } = renderHook(() => useReadAloud('c1'));
    act(() => result.current.toggle('t1', '   '));
    expect(spoken).toEqual([]);
    expect(result.current.reading).toBeNull();
  });
});

describe('no speech support at all', () => {
  it('is not offered and does not throw', () => {
    delete (window as any).speechSynthesis;
    const { result } = renderHook(() => useReadAloud('c1'));
    expect(result.current.available).toBe(false);
    expect(() => act(() => result.current.toggle('t1', 'Hi.'))).not.toThrow();
  });
});

describe('the engine refusing', () => {
  it('never leaves "Stop reading" up over silence', () => {
    (globalThis as any).SpeechSynthesisUtterance = class {
      set voice(_v: unknown) {
        throw new TypeError('not a SpeechSynthesisVoice');
      }
    };
    (window as any).speechSynthesis = {
      getVoices: () => [{ name: 'Z', lang: 'en-US', localService: true }],
      speak: () => {},
      cancel: () => {},
      addEventListener() {},
      removeEventListener() {},
    };
    const { result } = renderHook(() => useReadAloud('c1'));
    act(() => result.current.toggle('t1', 'Hello.'));
    expect(result.current.reading).toBeNull();
    delete (window as any).speechSynthesis;
  });
});
