import { describe, expect, it } from 'vitest';
import { SHOWN_ELSEWHERE, toolWords } from '../src/components/toolWords';

/* A chat step reads as what it did, not as the tool's name. */
describe('toolWords', () => {
  it('says what a web search looked for, while running and after', () => {
    expect(toolWords('web_search', 'running', { query: 'rust async' }).text).toBe('Searching the web for “rust async”…');
    expect(toolWords('web_search', 'success', { query: 'rust async' }).text).toBe('Searched the web for “rust async”');
    // The web version doesn't learn what OpenRouter searched for: no dangling "for".
    expect(toolWords('web_search', 'success', {}).text).toBe('Searched the web');
  });

  it('names the page it read by its site', () => {
    expect(toolWords('fetch_url', 'success', { url: 'https://www.example.com/a/b' }).text).toBe('Read example.com');
  });

  it('names a file by its name, not its path', () => {
    expect(toolWords('read_file', 'success', { path: 'C:\\Users\\me\\notes.md' }).text).toBe('Read notes.md');
  });

  it('shortens a long query', () => {
    const t = toolWords('web_search', 'success', { query: 'x'.repeat(200) }).text;
    expect(t.length).toBeLessThan(80);
    expect(t).toContain('…');
  });

  it('says plainly when it failed', () => {
    expect(toolWords('run_python', 'error').text).toBe('Couldn’t finish: running Python');
  });

  it('falls back to the name in words', () => {
    expect(toolWords('some_new_tool', 'success')).toEqual({ icon: 'tool', text: 'Some new tool' });
  });

  it('leaves artifacts to their card', () => {
    expect(SHOWN_ELSEWHERE.has('artifact_create')).toBe(true);
  });
});
