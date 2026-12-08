import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { likelyBase, reviewPrompt } from '../src/app/code/reviewPrompt';
import { ReviewDialog } from '../src/app/code/SessionExtras';
import { CodeComposer } from '../src/app/code/CodeComposer';
import { api } from '../src/lib/crs';

describe('reviewPrompt', () => {
  it('is read-only and ranks findings for every target', () => {
    for (const p of [
      reviewPrompt({ kind: 'uncommitted' }),
      reviewPrompt({ kind: 'base', branch: 'main' }),
      reviewPrompt({ kind: 'commit', sha: 'abc1234def', subject: 'Fix it' }),
      reviewPrompt({ kind: 'custom', instructions: 'check auth' }),
    ]) {
      expect(p).toMatch(/Do not change any files\./);
      expect(p).toMatch(/P0/);
    }
  });

  it('names the target the way git takes it, and keeps odd refs harmless', () => {
    expect(reviewPrompt({ kind: 'base', branch: 'main' })).toMatch(/git merge-base HEAD main/);
    expect(reviewPrompt({ kind: 'commit', sha: 'abc1234def', subject: 'Fix "x"' })).toMatch(/git show abc1234def/);
    expect(reviewPrompt({ kind: 'base', branch: '--exec=rm; x' })).toMatch(/merge-base HEAD execrmx\)/);
  });

  it('picks main, then master, as the base', () => {
    expect(likelyBase(['feature', 'master', 'main'], 'feature')).toBe('main');
    expect(likelyBase(['feature', 'master'], 'feature')).toBe('master');
    expect(likelyBase(['main'], 'main')).toBeNull();
  });
});

describe('ReviewDialog', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('reviews against the likely base branch', async () => {
    vi.spyOn(api, 'codeBranches').mockResolvedValue({ branches: ['feature', 'main'], current: 'feature', gh: false, git: true });
    vi.spyOn(api, 'codeCommits').mockResolvedValue({ commits: [{ sha: 'a'.repeat(40), short: 'aaaaaaa', subject: 'First', author: 'T', when: 'now' }] });
    const onReview = vi.fn();
    render(
      <FluentProvider theme={webLightTheme}>
        <ReviewDialog sessionId="s1" open onClose={() => {}} onReview={onReview} />
      </FluentProvider>,
    );
    fireEvent.click(await screen.findByRole('radio', { name: /Against a base branch/ }));
    await screen.findByRole('combobox', { name: 'Base branch' });
    fireEvent.click(screen.getByRole('button', { name: 'Start review' }));
    expect(onReview).toHaveBeenCalledWith(expect.stringMatching(/against main/));
  });

  it('needs instructions before a custom review starts', async () => {
    vi.spyOn(api, 'codeBranches').mockResolvedValue({ branches: [], current: null, gh: false, git: true });
    vi.spyOn(api, 'codeCommits').mockResolvedValue({ commits: [] });
    const onReview = vi.fn();
    render(
      <FluentProvider theme={webLightTheme}>
        <ReviewDialog sessionId="s1" open onClose={() => {}} onReview={onReview} />
      </FluentProvider>,
    );
    fireEvent.click(screen.getByRole('radio', { name: 'Custom instructions' }));
    expect(screen.getByRole('button', { name: 'Start review' })).toBeDisabled();
    fireEvent.change(screen.getByRole('textbox', { name: 'Review instructions' }), { target: { value: 'look at auth' } });
    fireEvent.click(screen.getByRole('button', { name: 'Start review' }));
    expect(onReview).toHaveBeenCalledWith(expect.stringMatching(/instructions: look at auth/));
  });
});

describe('/review in the box', () => {
  afterEach(cleanup);

  it('typed alone and sent, opens the picker; with words, reviews with them', async () => {
    vi.spyOn(api, 'codeCommands').mockResolvedValue({ commands: [] });
    const onCommand = vi.fn();
    const onSend = vi.fn(() => true);
    const box = (value: string) => {
      cleanup();
      render(
        <FluentProvider theme={webLightTheme}>
          <CodeComposer sessionId="s1" value={value} onChange={() => {}} onSend={onSend} onCommand={onCommand} mode={'ask' as never} onMode={() => {}} placeholder="Ask" />
        </FluentProvider>,
      );
      return screen.getByRole('textbox', { name: 'Message' });
    };
    fireEvent.keyDown(box('/review'), { key: 'Enter' });
    await vi.waitFor(() => expect(onCommand).toHaveBeenCalledWith('review'));
    expect(onSend).not.toHaveBeenCalled();
    fireEvent.keyDown(box('/review focus on the parser'), { key: 'Enter' });
    await vi.waitFor(() => expect(onSend).toHaveBeenCalledWith(expect.stringMatching(/uncommitted[\s\S]*focus on the parser$/), []));
  });
});
