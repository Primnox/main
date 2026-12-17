import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { BatchBoard, CodeSheet, type SheetName } from '../src/app/code/CodeSheets';
import { COMMANDS } from '../src/app/code/CodeComposer';
import { hookKind } from '../src/app/code/ProjectSetup';
import { projectOf } from '../src/app/views/CodeView';
import { api, type CodeBatch } from '../src/lib/crs';

const open = (name: SheetName, args?: string, onFix = vi.fn()) => {
  render(<FluentProvider theme={webLightTheme}><CodeSheet name={name} args={args} sessionId="c1" onClose={vi.fn()} onFix={onFix} /></FluentProvider>);
  return onFix;
};
beforeEach(() => vi.restoreAllMocks());

describe('the sheets', () => {
  it('import leaves what runs by itself for the person to tick', async () => {
    const item = (id: string, more: object) => ({ id, app: 'Claude Code', kind: 'command', name: id, about: '', runs: false, here: false, ...more });
    vi.spyOn(api, 'codeImportScan').mockResolvedValue({ apps: ['Claude Code'], items: [item('ship', {}), item('Stop', { kind: 'hook', runs: true }), item('old', { here: true })] });
    const bring = vi.spyOn(api, 'codeImport').mockResolvedValue({ done: [{ name: 'ship' }], skipped: [] });
    open('import');
    expect(await screen.findByRole('checkbox', { name: /^ship/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /^Stop/ })).not.toBeChecked();
    expect(screen.getByRole('checkbox', { name: /^old/ })).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Bring 1' }));
    expect(await screen.findByText(/Brought over 1/)).toBeInTheDocument();
    expect(bring).toHaveBeenCalledWith(['ship']);
  });

  it('doctor offers the command that fixes each thing', async () => {
    vi.spyOn(api, 'codeDoctor').mockResolvedValue({ bad: 1, warn: 0, rows: [{ state: 'bad', title: 'No model is chosen', detail: '', command: 'model' }, { state: 'ok', title: 'Git', detail: '', command: null }] });
    const fix = open('doctor');
    expect(await screen.findByText('1 thing is broken')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Fix' }));
    expect(fix).toHaveBeenCalledWith('model');
  });

  it('a folder that cannot be added says why, over the ones there are', async () => {
    vi.spyOn(api, 'addCodeDir').mockRejectedValue(new Error('That folder is already part of this project.'));
    vi.spyOn(api, 'codeDirs').mockResolvedValue({ folders: [{ folder: 'C:\\work\\lib', exists: true }] });
    open('add-dir', './src');
    expect(await screen.findByText(/already part of this project/)).toBeInTheDocument();
    expect(await screen.findByText('lib')).toBeInTheDocument();
  });

  it('only commands that just look are ticked to stop asking', async () => {
    vi.spyOn(api, 'codeAllow').mockResolvedValue({ own: [], suggestions: [{ rule: 'Bash(git status:*)', label: 'git status', times: 4, safe: true }, { rule: 'Bash(npm install:*)', label: 'npm install', times: 3, safe: false }] });
    const save = vi.spyOn(api, 'setCodeAllow').mockResolvedValue({ own: [], suggestions: [] });
    open('fewer-permission-prompts');
    expect(await screen.findByRole('checkbox', { name: /git status/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /npm install/ })).not.toBeChecked();
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    expect(save).toHaveBeenCalledWith('c1', ['Bash(git status:*)']);
  });
});

describe('a batch', () => {
  const part = (title: string, status: string, state: 'open' | 'merged' = 'open') => ({ conversation_id: title, title, state, status, files: 1, insertions: 2, deletions: 0 });
  it('merges the ready parts, and says one reason once', async () => {
    const b: CodeBatch = { id: 'b1', goal: 'New inputs', created_at: 1, units: [part('Login', 'completed'), part('Signup', 'completed'), part('Profile', 'running')] };
    vi.spyOn(api, 'codeBatches').mockResolvedValue({ batches: [b] });
    const merge = vi.spyOn(api, 'mergeCodeBatch').mockResolvedValue({ ...b, problems: [{ title: 'Login', why: 'Commit first.' }, { title: 'Signup', why: 'Commit first.' }] });
    render(<FluentProvider theme={webLightTheme}><BatchBoard sessionId="c1" tick={0} onOpenSession={vi.fn()} /></FluentProvider>);
    expect(await screen.findByText('0 of 3 merged, 2 ready')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'Merge' })).toHaveLength(2);
    fireEvent.click(screen.getByRole('button', { name: 'Merge all 2' }));
    await waitFor(() => expect(merge).toHaveBeenCalledWith('b1'));
    expect(await screen.findByText('Login, Signup: Commit first.')).toBeInTheDocument();
  });
  it('is asked about twice before work that is not merged is thrown away', async () => {
    vi.spyOn(api, 'codeBatches').mockResolvedValue({ batches: [{ id: 'b1', goal: 'x', created_at: 1, units: [part('A', 'completed')] }] });
    const drop = vi.spyOn(api, 'discardCodeBatch').mockResolvedValue({ batch: null });
    render(<FluentProvider theme={webLightTheme}><BatchBoard sessionId="c1" tick={0} onOpenSession={vi.fn()} /></FluentProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Stop the batch' }));
    expect(drop).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: /Throw away what/ }));
    expect(drop).toHaveBeenCalledWith('b1');
  });
});

it('every command a sheet can offer is there', () => {
  for (const name of ['model', 'init', 'memory', 'permissions', 'mcp', 'agents', 'output-style', 'add-dir', 'check', 'fewer-permission-prompts', 'race', 'compact']) expect(COMMANDS.some((c) => c.name === name), name).toBe(true);
});
it('lists a worktree with its project', () => {
  expect(projectOf('C:\\work\\app\\.primnox\\worktrees\\batch-1')).toBe('C:\\work\\app');
  expect(projectOf('/home/me/app/.primnox/worktrees/x')).toBe('/home/me/app');
  expect(projectOf('C:\\work\\app')).toBe('C:\\work\\app');
});
it('says what kind of hook it is', () => {
  expect(hookKind({ event: 'Stop', matcher: '', command: 'https://x', source: '', type: 'http' })).toContain('address');
  expect(hookKind({ event: 'Stop', matcher: '', command: 'x', source: '' })).toBe('');
});
