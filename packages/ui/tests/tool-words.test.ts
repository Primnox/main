import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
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

  /* "Couldn’t finish: saving to memory" stood there with a red triangle when memory had only left it to the person (2026-12-31). */
  it('says that memory kept nothing, not that it broke', () => {
    expect(toolWords('remember', 'error', {}, 'ask_first').text).toBe('Not saved to memory');
    expect(toolWords('remember', 'error').text).toBe('Couldn’t finish: saving to memory');
  });

  /* 58 of 92 tools had none, and a chat said "Ask user", "Gmail search", "Click element" (2026-12-22). The list is
     the one the documentation is written from, which stops if a tool is missing there. Code has rows of its own. */
  it('has words for every tool a chat can use', () => {
    const list = readFileSync(resolve(__dirname, '../../../documentation/tool_words.py'), 'utf8');
    const names = [...list.matchAll(/^\s*"([a-z_]+)":\s*"/gm)].map((m) => m[1]!).filter((n) => !n.startsWith('code_') && !SHOWN_ELSEWHERE.has(n));
    expect(names.length).toBeGreaterThan(70);
    const raw = (n: string) => n.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase());
    expect(names.filter((n) => toolWords(n, 'success').text === raw(n))).toEqual([]);
    // Nothing left hanging when the call says nothing of itself.
    expect(names.filter((n) => /undefined|\bfor$|“”|\s$|#$/.test(toolWords(n, 'running').text.replace('…', '')))).toEqual([]);
  });

  it('never shows what it typed into another window', () => {
    expect(toolWords('type_into', 'running', { ref: 'e1', text: 'hunter2' }).text).toBe('Typing…');
  });

  it('falls back to the name in words', () => {
    expect(toolWords('some_new_tool', 'success')).toEqual({ icon: 'tool', text: 'Some new tool' });
  });

  it('leaves artifacts to their card', () => {
    expect(SHOWN_ELSEWHERE.has('artifact_create')).toBe(true);
  });
});
