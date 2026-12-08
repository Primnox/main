import { describe, expect, it } from 'vitest';
import { describeSchedule, fmtSecs, parseLoop } from '../src/app/code/ProjectSetup';
import { COMMANDS } from '../src/app/code/CodeComposer';

describe('/loop', () => {
  it('reads an interval and a prompt', () => {
    expect(parseLoop('10m run the tests')).toEqual({ every: '10m', prompt: 'run the tests', until: undefined });
    expect(parseLoop('1h30m check CI')).toEqual({ every: '1h30m', prompt: 'check CI', until: undefined });
    expect(parseLoop('10 make it faster')).toBeNull();
    expect(parseLoop('2 hours  tidy up')).toEqual({ every: '2hours', prompt: 'tidy up', until: undefined });
  });
  it('reads a stop phrase in quotes', () => {
    expect(parseLoop('5m run the tests until "ALL PASS"')).toEqual({ every: '5m', prompt: 'run the tests', until: 'ALL PASS' });
    expect(parseLoop('5m fix it until “DONE”')).toEqual({ every: '5m', prompt: 'fix it', until: 'DONE' });
  });
  it('refuses what is not a schedule', () => {
    expect(parseLoop('')).toBeNull();
    expect(parseLoop('run the tests')).toBeNull();
    expect(parseLoop('10m')).toBeNull();
    expect(parseLoop('10m   ')).toBeNull();
  });
  it('is an action that takes what follows', () => {
    const loop = COMMANDS.find((c) => c.name === 'loop');
    expect(loop?.action).toBe('loop');
    expect(loop?.takesArgs).toBe(true);
    const names = COMMANDS.map((c) => c.name);
    expect(new Set(names).size).toBe(names.length);
  });
});

describe('schedule labels', () => {
  it('words intervals', () => {
    expect(fmtSecs(60)).toBe('1 minute');
    expect(fmtSecs(900)).toBe('15 minutes');
    expect(fmtSecs(7200)).toBe('2 hours');
    expect(fmtSecs(86400)).toBe('1 day');
    expect(fmtSecs(90)).toBe('90 s');
  });
  it('describes one', () => {
    const base = { id: 's', conversation_id: 'c', prompt: 'p', enabled: true, runs: 0, last_run: null, last_status: null, ended: null };
    expect(describeSchedule({ ...base, kind: 'every', every_s: 900, until: 'PASS', times_left: 1 })).toBe('every 15 minutes, until “PASS”, 1 run left');
    expect(describeSchedule({ ...base, kind: 'watch', watch: 'src/**', until: null, times_left: null })).toBe('when src/** changes');
  });
});

import { waitingText } from '../src/app/code/ProjectSetup';
describe('waitingText', () => {
  it('names each kind that waits', () => {
    expect(waitingText({ rules: 1, hooks: 1, servers: 1 })).toBe('1 allow rule, 1 hook and 1 MCP server');
    expect(waitingText({ rules: 0, hooks: 2, servers: 0 })).toBe('2 hooks');
    expect(waitingText({ rules: 3, hooks: 0, servers: 2 })).toBe('3 allow rules and 2 MCP servers');
  });
});
