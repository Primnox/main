import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { StartScreen } from '../src/app/code/StartScreen';
import { api, type CodeProject } from '../src/lib/crs';

const project = (folder: string): CodeProject => ({ folder, sessions: 1, updated_at: Date.now() }) as CodeProject;

const show = (onStart = vi.fn().mockResolvedValue(undefined), accountName = 'Ada Lovelace') =>
  render(
    <FluentProvider theme={webDarkTheme}>
      <StartScreen
        projects={[project('C:\\work\\shop'), project('C:\\work\\blog')]}
        narrow={false}
        onShowSessions={vi.fn()}
        onStart={onStart}
        accountName={accountName}
      />
    </FluentProvider>,
  );

describe('the Code start screen', () => {
  beforeEach(() => {
    vi.spyOn(api, 'codeFolderBranches').mockImplementation(async (folder: string) =>
      folder.endsWith('shop') ? { branches: ['main', 'feature'], current: 'main', repo: true } : { branches: [], current: null, repo: false },
    );
  });
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('greets by first name, and asks one question', () => {
    show();
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('What’s next, Ada?');
    cleanup();
    show(undefined, '');
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('What’s next?');
  });

  it('finds a recent folder by search, and starts from scratch in a new one', async () => {
    const made = vi.spyOn(api, 'newCodeProject').mockResolvedValue({ folder: 'C:\\Users\\ada\\Primnox projects\\Untitled' });
    show();
    fireEvent.click(screen.getByRole('button', { name: /shop/ }));
    const menu = await screen.findByRole('dialog', { name: 'Choose a folder' });
    fireEvent.change(within(menu).getByRole('textbox', { name: 'Search folders' }), { target: { value: 'blo' } });
    expect(within(menu).queryByText('shop')).toBeNull();
    expect(within(menu).getByText('blog')).toBeInTheDocument();
    fireEvent.change(within(menu).getByRole('textbox', { name: 'Search folders' }), { target: { value: '' } });
    fireEvent.click(within(menu).getByRole('button', { name: /Start from scratch/ }));
    await waitFor(() => expect(made).toHaveBeenCalled());
    expect(await screen.findByRole('button', { name: /Untitled/ })).toBeInTheDocument();
  });

  it('a folder that is not a repository has no branch or worktree to choose', async () => {
    show();
    fireEvent.click(screen.getByRole('button', { name: /shop/ }));
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: /blog/ }));
    await waitFor(() => expect(api.codeFolderBranches).toHaveBeenCalledWith('C:\\work\\blog'));
    fireEvent.click(screen.getByRole('button', { name: /Local/ }));
    expect(await screen.findByText('Not a git repository')).toBeInTheDocument();
    expect(screen.getByRole('menuitemcheckbox', { name: /Worktree/ })).toHaveAttribute('aria-disabled', 'true');
  });

  it('starts the session with the folder, worktree and effort chosen', async () => {
    const onStart = vi.fn().mockResolvedValue(undefined);
    show(onStart);
    await waitFor(() => expect(api.codeFolderBranches).toHaveBeenCalledWith('C:\\work\\shop'));
    fireEvent.click(screen.getByRole('button', { name: /Local/ }));
    fireEvent.click(await screen.findByRole('menuitemcheckbox', { name: /Worktree/ }));
    fireEvent.keyDown(document.activeElement ?? document.body, { key: 'Escape' });
    fireEvent.click(screen.getByRole('button', { name: 'Effort: auto' }));
    fireEvent.click(await screen.findByRole('menuitemradio', { name: /High/ }));
    const box = screen.getByPlaceholderText(/Describe a task/);
    fireEvent.change(box, { target: { value: 'add a cart' } });
    await act(async () => {
      fireEvent.keyDown(box, { key: 'Enter' });
    });
    await waitFor(() => expect(onStart).toHaveBeenCalled());
    expect(onStart.mock.calls[0][0]).toMatchObject({ folder: 'C:\\work\\shop', text: 'add a cart', worktree: true, effort: 'high', branch: null });
  });
});
