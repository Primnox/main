import { describe, expect, it } from 'vitest';
import { browserCallsIn } from '../src/app/code/SessionExtras';

/* 2026-12-22: Code can look at an .html file by its path. As an address it would
   have opened https://index.html in the browser beside the session. */
const turn = (url: string) => ({ items: [{ k: 'tool', name: 'code_browser', args: { url }, output: [] }] }) as never;

describe('pages the agent opened', () => {
  it.each([
    // A file has no address here: it shows where the browser is the one Primnox shares.
    ['index.html', ['']],
    ['pages/about.html', ['']],
    ['5173', ['http://localhost:5173']],
    ['5173/index.html', ['http://localhost:5173/index.html']],
    ['http://localhost:8000/index.html', ['http://localhost:8000/index.html']],
  ])('%s', (url, opened) => {
    expect(browserCallsIn([turn(url)])).toEqual(opened);
  });
});
