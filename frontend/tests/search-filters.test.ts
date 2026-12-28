/* The filters typed into Search (src/lib/searchFilters.ts). */
import { describe, expect, it } from 'vitest';
import { parseSearch, span, withFilter, type Place } from '../src/lib/searchFilters';

const NOW = new Date(2026, 11, 30, 15, 0); // Wednesday, 30 December 2026
const at = (y: number, m: number, d: number) => new Date(y, m - 1, d).getTime();
const places: Place[] = [{ id: 'a', title: 'Trip to Hampi' }, { id: 'b', title: 'Trip' }, { id: 'c', title: 'Fix login', folder: 'C:\\work\\shop-website' }];
const read = (line: string) => parseSearch(line, places, NOW);

describe('the filters in a search', () => {
  it('are taken out, and the words are left', () => {
    const got = read('from:me train in:chats has:link "night train"');
    expect(got).toMatchObject({ words: 'train "night train"', from: 'me', kinds: ['chats'], has: ['link'], places: null, filtered: true });
    expect(read('just words')).toMatchObject({ words: 'just words', filtered: false, typing: null });
  });

  it('leave an address and a word with a colon alone', () => {
    expect(read('https://example.com note:this login:me')).toMatchObject({ words: 'https://example.com note:this login:me', filtered: false });
  });

  it('name a chat, a session or a project, the exact name first', () => {
    expect(read('in:"Trip to Hampi" x').places).toEqual(['a']);
    expect(read('in:trip x').places).toEqual(['b']);
    expect(read('in:hampi x').places).toEqual(['a']);
    expect(read('in:shop-website x').places).toEqual(['c']);
    expect(read('in:nowhere x').places).toEqual([]);
    expect(read('in:trip in:code x')).toMatchObject({ places: ['b'], kinds: ['code'] });
  });

  it('read days as a person means them', () => {
    expect(read('before:2026-12-24 ').before).toBe(at(2026, 12, 24));
    expect(read('after:2026-12-24 ').after).toBe(at(2026, 12, 25));
    expect(read('during:yesterday ')).toMatchObject({ after: at(2026, 12, 29), before: at(2026, 12, 30) });
    expect(read('after:2026-12-01 before:2026-12-10 ')).toMatchObject({ after: at(2026, 12, 2), before: at(2026, 12, 10) });
    expect(span('week', NOW)).toEqual([at(2026, 12, 28), at(2027, 1, 4)]);
    expect(span('last month', NOW)).toEqual([at(2026, 11, 1), at(2026, 12, 1)]);
    expect(span('2026-02', NOW)).toEqual([at(2026, 2, 1), at(2026, 3, 1)]);
    expect(span('24 dec', NOW)).toEqual([at(2026, 12, 24), at(2026, 12, 25)]);
    expect(span('Dec 31', NOW)).toEqual([at(2025, 12, 31), at(2026, 1, 1)]);
    expect(span('march 2024', NOW)).toEqual([at(2024, 3, 1), at(2024, 4, 1)]);
    for (const no of ['soon', '2026-02-30', '2026-13', 'decade', '']) expect(span(no, NOW)).toBeNull();
  });

  it('say which one says nothing', () => {
    expect(read('before:soon from:riya cake').unclear).toEqual([{ key: 'before', value: 'soon' }, { key: 'from', value: 'riya' }]);
    expect(read('before:soon cake').filtered).toBe(false);
  });

  it('know which is being typed, and are filled in there', () => {
    expect(read('cake from:').typing).toEqual({ key: 'from', value: '', at: 5 });
    expect(read('cake in:"Trip to').typing).toEqual({ key: 'in', value: 'Trip to', at: 5 });
    expect(read('cake from:me ').typing).toBeNull();
    expect(read('cake in:"Trip to Hampi"').typing).toBeNull();
    expect(withFilter('cake fr', 'from')).toBe('cake fr from:');
    expect(withFilter('cake in:tri', 'in', 'Trip to Hampi')).toBe('cake in:"Trip to Hampi" ');
    expect(withFilter('', 'has', 'link')).toBe('has:link ');
  });
});
