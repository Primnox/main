/* Words a person reads, where a machine's were (2026-12-22). */
import { describe, expect, it } from 'vitest';
import { hidSaid, hiddenKind } from '../src/lib/hidden';
import { pastRuns, runSaid } from '../src/lib/runs';

const run = (o: object = {}) => ({ id: 'r', runtime: 'node', status: 'destroyed', exit_code: 0, backend: 'appcontainer', ...o });

describe('what running code came to', () => {
  it('names what was made, and says when it failed', () => {
    expect(runSaid('node', 'completed', { created: ['deck.pptx'], modified: [], deleted: [] })).toBe('Ran JavaScript, made deck.pptx');
    expect(runSaid('python', 'completed', { created: ['a', 'b'], modified: [], deleted: [] })).toBe('Ran Python code, made 2 files');
    expect(runSaid('shell', 'completed', { created: [], modified: ['notes.md'], deleted: [] })).toBe('Ran a command, changed notes.md');
    expect(runSaid('python', 'running')).toBe('Running Python code…');
    expect(runSaid('shell', 'failed')).toBe('A command stopped with an error');
    expect(runSaid('python', 'cancelled')).toBe('Python code was stopped');
  });
  it('leaves out of a reopened chat what the steps already tell', () => {
    expect(pastRuns([run(), run({ id: 's' })], true)).toEqual([]);
    expect(pastRuns([run(), run({ id: 's' })], false).map((r) => r.text)).toEqual(['Ran JavaScript']);
  });
  it('tells of an error only when nothing after it worked, and always of a run outside the sandbox', () => {
    const bad = run({ id: 'b', status: 'failed', exit_code: 1 });
    expect(pastRuns([bad, run()], true)).toEqual([]);
    expect(pastRuns([run(), bad], true)).toEqual([{ key: 'b', text: 'JavaScript stopped with an error', failed: true, detail: 'Exit code 1, appcontainer' }]);
    expect(pastRuns([run({ backend: 'unsandboxed' })], true).map((r) => r.text)).toEqual(['Ran JavaScript, outside the sandbox']);
  });
});

it('what was hidden is counted and named in words', () => {
  expect([hidSaid(1), hidSaid(30)]).toEqual(['Privacy Mirror hid 1 detail', 'Privacy Mirror hid 30 details']);
  expect([hiddenKind('CITY'), hiddenKind('USERNAME'), hiddenKind('NEW_THING')]).toEqual(['A place', 'A name', 'A private detail']);
});
