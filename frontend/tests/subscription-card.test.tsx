import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { CliConnectionsSection } from '../src/app/settings/CliConnectionsSection';
import { api, type CodeEngine } from '../src/lib/crs';

const antigravity = (state: CodeEngine['state']): CodeEngine => ({
  id: 'antigravity', name: 'Antigravity', vendor: 'Google', state, version: '1.6.4', install_command: 'irm x | iex', problem: null,
});
const show = (state: CodeEngine['state']) => {
  vi.spyOn(api, 'subscriptionClis').mockResolvedValue({
    clis: [{
      id: 'codex', name: 'Codex', vendor: 'ChatGPT', state: 'ready', version: '1.0', install_command: 'npm i -g @openai/codex',
      sign_in_command: 'codex login', profile: 'Codex', problem: null,
    }],
  });
  vi.spyOn(api, 'codeEngines').mockResolvedValue({ engines: [antigravity(state)] });
  render(
    <FluentProvider theme={webLightTheme}>
      <CliConnectionsSection refreshKey={0} />
    </FluentProvider>,
  );
};

describe('Settings › Models, the subscriptions', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('offers Codex as a model and Antigravity only for Code sessions, and says why a Claude plan is not there', async () => {
    show('ready');
    expect(await screen.findByText('Signed in.')).toBeTruthy();
    expect(await screen.findByText('Signed in. Choose it when you start a Code session.')).toBeTruthy();
    // One "Use", and it is Codex's: Antigravity is no chat model (backend settings/cli_connections.py).
    expect(screen.getAllByRole('button', { name: 'Use' }).length).toBe(1);
    expect(screen.getByText(/Anthropic doesn't let other apps use a Claude plan/)).toBeTruthy();
  });

  it('says that Claude Code runs on an API key, and where a Claude plan can be used', async () => {
    show('ready');
    vi.spyOn(api, 'codeEngines').mockResolvedValue({ engines: [{ ...antigravity('needs_key'), id: 'claude', name: 'Claude Code', vendor: 'Anthropic' }] });
    cleanup();
    render(<FluentProvider theme={webLightTheme}><CliConnectionsSection refreshKey={1} /></FluentProvider>);
    expect(await screen.findByText(/Add Anthropic with your API key below/)).toBeInTheDocument();
    expect(screen.getByText(/To use a Claude plan, press Open Claude Code/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign in' })).toBeNull();
  });

  it('signs in to Antigravity in the browser, and says what went wrong when it cannot', async () => {
    const act = vi.spyOn(api, 'codeEngineAction').mockRejectedValueOnce(new Error('Run “agy acp --login” in a terminal instead.')).mockResolvedValue({ opened: true });
    show('needs_sign_in');
    fireEvent.click(await screen.findByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText(/in a terminal instead/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));
    await waitFor(() => expect(screen.getByText(/Finish signing in in your browser/)).toBeTruthy());
    expect(act).toHaveBeenCalledWith('antigravity', 'sign-in');
  });
});
