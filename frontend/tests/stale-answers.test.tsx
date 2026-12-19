import { act, cleanup, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ProjectSetupDialog } from '../src/app/code/ProjectSetup';
import { api, type CodeAgent } from '../src/lib/crs';

const agent = (name: string): CodeAgent => ({ name, description: '', tools: [], acts: false, source: '.primnox/agents', unknown_tools: [] });

describe('an answer for the session you left', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('is dropped, even when it lands after the new session’s', async () => {
    let answerOld: (v: { agents: CodeAgent[] }) => void = () => undefined;
    vi.spyOn(api, 'codeAgents').mockImplementation((id: string) =>
      id === 'old'
        ? new Promise((res) => (answerOld = res))
        : Promise.resolve({ agents: [agent('reviewer-of-new')] }),
    );
    const view = (id: string) => (
      <FluentProvider theme={webLightTheme}>
        <ProjectSetupDialog sessionId={id} open tab="agents" onTab={vi.fn()} onClose={vi.fn()} />
      </FluentProvider>
    );
    const { rerender } = render(view('old'));
    rerender(view('new'));
    expect(await screen.findByText('reviewer-of-new')).toBeInTheDocument();
    await act(async () => answerOld({ agents: [agent('reviewer-of-old')] }));
    expect(screen.queryByText('reviewer-of-old')).toBeNull();
    expect(screen.getByText('reviewer-of-new')).toBeInTheDocument();
  });
});
