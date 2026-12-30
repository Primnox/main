import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { EngineOptions, EngineStart, NOT_FOR_ENGINES, WhoWorks } from '../src/app/code/EnginePicker';
import { COMMANDS, CodeComposer } from '../src/app/code/CodeComposer';
import { stepSaid } from '../src/app/code/plainWords';
import { api, type CodeEngine } from '../src/lib/crs';

const engine = (state: CodeEngine['state']): CodeEngine => ({
  id: 'antigravity', name: 'Antigravity', vendor: 'Google', state, version: null, install_command: 'x', problem: null,
});
const inApp = (node: JSX.Element) => render(<FluentProvider theme={webLightTheme}>{node}</FluentProvider>);

describe('who works in a Code session', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('is a choice only for somebody who has Antigravity', async () => {
    const list = vi.spyOn(api, 'codeEngines').mockResolvedValue({ engines: [engine('not_installed')] });
    inApp(<WhoWorks value="primnox" onChange={() => undefined} />);
    await waitFor(() => expect(list).toHaveBeenCalled());
    expect(screen.queryByRole('button', { name: /Coding agent/ })).toBeNull();
  });

  it('gives the session to Antigravity, and not before it is signed in', async () => {
    const chose = vi.fn();
    vi.spyOn(api, 'codeEngines').mockResolvedValue({ engines: [engine('ready')] });
    inApp(<WhoWorks value="primnox" onChange={chose} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Coding agent: Primnox' }));
    fireEvent.click(await screen.findByRole('menuitemradio', { name: /Antigravity/ }));
    expect(chose).toHaveBeenCalledWith('antigravity');
    cleanup();
    vi.spyOn(api, 'codeEngines').mockResolvedValue({ engines: [engine('needs_sign_in')] });
    inApp(<WhoWorks value="primnox" onChange={chose} onManage={() => undefined} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Coding agent: Primnox' }));
    expect((await screen.findByRole('menuitemradio', { name: /Not signed in/ })).getAttribute('aria-disabled')).toBe('true');
    expect(screen.getByRole('menuitem', { name: /Set it up in Settings/ })).toBeTruthy();
  });

  it('offers Claude Code on an API key, and says what it needs without one', async () => {
    const claude = (state: CodeEngine['state']): CodeEngine => ({ ...engine(state), id: 'claude', name: 'Claude Code', vendor: 'Anthropic' });
    const chose = vi.fn();
    vi.spyOn(api, 'codeEngines').mockResolvedValue({ engines: [claude('ready')] });
    inApp(<WhoWorks value="primnox" onChange={chose} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Coding agent: Primnox' }));
    fireEvent.click(await screen.findByRole('menuitemradio', { name: /Claude Code.*your own Claude API key/ }));
    expect(chose).toHaveBeenCalledWith('claude');
    cleanup();
    vi.spyOn(api, 'codeEngines').mockResolvedValue({ engines: [claude('needs_key')] });
    inApp(<WhoWorks value="primnox" onChange={chose} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Coding agent: Primnox' }));
    expect((await screen.findByRole('menuitemradio', { name: /Needs your Claude API key/ })).getAttribute('aria-disabled')).toBe('true');
  });

  it('names the agent in its own menus', async () => {
    vi.spyOn(api, 'codeSessionEngine').mockResolvedValue({ engine: 'claude', options: [
      { id: 'model', name: 'Model', value: 'default', choices: [{ value: 'default', name: 'Default' }, { value: 'opus', name: 'Opus' }] }] });
    inApp(<EngineOptions sessionId="c1" engine="claude" settled={0} onError={() => undefined} />);
    expect((await screen.findByRole('button', { name: 'Model: Default' })).textContent).toContain('Claude Code');
  });

  it("asks it for its models when the menu opens, and keeps the person's choice", async () => {
    const choices = [{ value: 'a', name: 'Gemini A' }, { value: 'b', name: 'Gemini B' }];
    const ask = vi.spyOn(api, 'codeSessionEngine').mockImplementation(async (_id, asked) => ({
      engine: 'antigravity', options: asked ? [{ id: 'model', name: 'Model', value: 'a', choices }] : [],
    }));
    const set = vi.spyOn(api, 'setCodeSessionEngine').mockResolvedValue({ engine: 'antigravity', options: [{ id: 'model', name: 'Model', value: 'b', choices }] });
    inApp(<EngineOptions sessionId="c1" engine="antigravity" settled={0} onError={() => undefined} />);
    fireEvent.click(screen.getByRole('button', { name: /^Model: / }));
    fireEvent.click(await screen.findByRole('menuitemradio', { name: 'Gemini B' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Model: Gemini B' })).toBeTruthy());
    expect(ask).toHaveBeenLastCalledWith('c1', true);
    expect(set).toHaveBeenCalledWith('c1', 'model', 'b');
  });

  it('has its models to choose from before the session begins, with what it had last', async () => {
    const choices = [{ value: 'a', name: 'Gemini A' }, { value: 'b', name: 'Gemini B' }];
    const read = vi.spyOn(api, 'codeEngineOptions').mockImplementation(async (_id, ask) => ({
      engine: 'antigravity', options: ask ? [{ id: 'model', name: 'Model', value: 'b', choices }] : [],
    }));
    const chose = vi.fn();
    inApp(<EngineStart engine="antigravity" chosen={{}} onChange={chose} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Model: Gemini B' }));      // asked at once, not when the menu opens
    expect(read.mock.calls).toEqual([['antigravity', false], ['antigravity', true]]);
    fireEvent.click(await screen.findByRole('menuitemradio', { name: 'Gemini A' }));
    expect(chose).toHaveBeenCalledWith({ model: 'a' });
    cleanup();
    inApp(<EngineStart engine="antigravity" chosen={{ model: 'a' }} onChange={chose} />);
    expect(await screen.findByRole('button', { name: 'Model: Gemini A' })).toBeTruthy();
  });

  it('says why it has no models, and asks again', async () => {
    const ask = vi.spyOn(api, 'codeSessionEngine').mockImplementation(async (_id, asked) => {
      if (asked) throw new Error('Antigravity isn’t signed in.');
      return { engine: 'antigravity', options: [] };
    });
    inApp(<EngineOptions sessionId="c1" engine="antigravity" settled={0} onError={() => undefined} />);
    fireEvent.click(await screen.findByRole('button', { name: /^Model: / }));
    expect(await screen.findByText(/isn’t signed in/)).toBeTruthy();
    ask.mockResolvedValue({ engine: 'antigravity', options: [{ id: 'model', name: 'Model', value: 'a', choices: [{ value: 'a', name: 'Gemini A' }] }] });
    fireEvent.click(screen.getByRole('menuitem', { name: 'Try again' }));
    expect(await screen.findByRole('menuitemradio', { name: 'Gemini A' })).toBeTruthy();
  });

  it("sends a command that is Antigravity's own to it, and keeps Primnox's for Primnox", async () => {
    vi.spyOn(api, 'codeCommands').mockResolvedValue({ commands: [] } as never);
    const sent = vi.fn();
    const ran = vi.fn();
    const box = (text: string, without?: ReadonlySet<string>) => {
      cleanup();
      inApp(<CodeComposer sessionId="c1" value={text} onChange={() => undefined} onSend={sent} onCommand={ran} mode="ask" onMode={() => undefined} placeholder="Say it" without={without} />);
      fireEvent.click(screen.getByRole('button', { name: /^Send/ }));
    };
    box('/goal all tests pass', NOT_FOR_ENGINES);
    await waitFor(() => expect(sent).toHaveBeenCalledWith('/goal all tests pass', []));
    expect(ran).not.toHaveBeenCalled();
    box('/goal all tests pass');
    await waitFor(() => expect(ran).toHaveBeenCalledWith('goal', 'all tests pass'));
    // A name that left the list would silently hide nothing.
    for (const name of NOT_FOR_ENGINES) expect(COMMANDS.some((c) => c.name === name)).toBe(true);
  });

  it('says a step it has no card for in the words it came with', () => {
    expect(stepSaid({ k: 'tool', name: 'agent_step', args: { title: 'Manage task' }, status: 'success', output: [] })).toBe('Manage task');
  });
});
