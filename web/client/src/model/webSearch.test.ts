import { describe, expect, it } from 'vitest';
import { isOpenRouter, WEB_SEARCH_TOOL, webSearchPrompt, withWebSearch } from './webSearch';

describe('web search on OpenRouter', () => {
  it('only OpenRouter gets the tool', () => {
    expect(isOpenRouter('https://openrouter.ai/api/v1')).toBe(true);
    expect(isOpenRouter('https://eu.openrouter.ai/api/v1')).toBe(true);
    expect(isOpenRouter('https://api.openai.com/v1')).toBe(false);
    expect(isOpenRouter('https://openrouter.ai.evil.example/v1')).toBe(false);
    expect(isOpenRouter('not a url')).toBe(false);
  });

  it('adds the tool beside what Jev already sends, keeping both', () => {
    expect(withWebSearch({ reasoning: { effort: 'low' } })).toEqual({ reasoning: { effort: 'low' }, tools: [WEB_SEARCH_TOOL] });
    expect(withWebSearch(undefined)).toEqual({ tools: [WEB_SEARCH_TOOL] });
  });

  it('names a cheap engine and caps searches, so a capped key is checked before each one', () => {
    expect(WEB_SEARCH_TOOL.parameters).toMatchObject({ engine: 'parallel', max_uses: 3, max_total_results: 10 });
  });

  it('tells the model the date and to cite', () => {
    const p = webSearchPrompt(new Date('2026-12-15T10:00:00Z'));
    expect(p).toContain('Today is 2026-12-15');
    expect(p).toContain('cannot open links directly');
  });
});
