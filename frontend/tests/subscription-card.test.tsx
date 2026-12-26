import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { CliConnectionsSection } from '../src/app/settings/CliConnectionsSection';
import { api } from '../src/lib/crs';

describe('Settings › Models, the subscription card', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('offers Codex, and says why a Claude plan and Antigravity are not there', async () => {
    vi.spyOn(api, 'subscriptionClis').mockResolvedValue({
      clis: [{
        id: 'codex', name: 'Codex', vendor: 'ChatGPT', state: 'ready', version: '1.0', install_command: 'npm i -g @openai/codex',
        sign_in_command: 'codex login', profile: 'Codex', problem: null,
      }],
    });
    render(
      <FluentProvider theme={webLightTheme}>
        <CliConnectionsSection refreshKey={0} />
      </FluentProvider>,
    );
    expect(await screen.findByText('Signed in.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Use' })).toBeTruthy();
    expect(screen.getByText(/Anthropic and Google don't let other apps use a Claude plan or Antigravity/)).toBeTruthy();
  });
});
