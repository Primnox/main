import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { FluentProvider, webDarkTheme } from '@fluentui/react-components';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { StartScreen, projectName } from '../src/app/code/StartScreen';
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
    fireEvent.click(screen.getByRole('button', { name: 'shop' }));
    const menu = await screen.findByRole('dialog', { name: 'Choose a folder' });
    fireEvent.change(within(menu).getByRole('textbox', { name: 'Search folders' }), { target: { value: 'blo' } });
    expect(within(menu).queryByText('shop')).toBeNull();
    expect(within(menu).getByText('blog')).toBeInTheDocument();
    fireEvent.change(within(menu).getByRole('textbox', { name: 'Search folders' }), { target: { value: '' } });
    fireEvent.click(within(menu).getByRole('button', { name: /Start something new/ }));
    await waitFor(() => expect(made).toHaveBeenCalled());
    expect(await screen.findByRole('button', { name: 'Untitled' })).toBeInTheDocument();
  });

  it('a folder that is not a repository has no branch or worktree to choose', async () => {
    show();
    fireEvent.click(screen.getByRole('button', { name: 'shop' }));
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: /blog/ }));
    await waitFor(() => expect(api.codeFolderBranches).toHaveBeenCalledWith('C:\\work\\blog'));
    fireEvent.click(screen.getByRole('button', { name: 'On this PC' }));
    expect(await screen.findByText('Not a git repository')).toBeInTheDocument();
    expect(screen.getByRole('menuitemcheckbox', { name: /Work in a copy/ })).toHaveAttribute('aria-disabled', 'true');
  });

  it('starts the session with the folder, worktree and effort chosen', async () => {
    const onStart = vi.fn().mockResolvedValue(undefined);
    show(onStart);
    await waitFor(() => expect(api.codeFolderBranches).toHaveBeenCalledWith('C:\\work\\shop'));
    fireEvent.click(screen.getByRole('button', { name: 'On this PC' }));
    fireEvent.click(await screen.findByRole('menuitemcheckbox', { name: /Work in a copy/ }));
    fireEvent.keyDown(document.activeElement ?? document.body, { key: 'Escape' });
    fireEvent.click(screen.getByRole('button', { name: 'Effort: auto' }));
    fireEvent.click(await screen.findByRole('menuitemradio', { name: /High/ }));
    const box = screen.getByRole('textbox', { name: 'Message' });
    fireEvent.change(box, { target: { value: 'add a cart' } });
    await act(async () => {
      fireEvent.keyDown(box, { key: 'Enter' });
    });
    await waitFor(() => expect(onStart).toHaveBeenCalled());
    expect(onStart.mock.calls[0][0]).toMatchObject({ folder: 'C:\\work\\shop', text: 'add a cart', worktree: true, effort: 'high', branch: null });
  });

  it('shows what you were working on as tiles, and a press chooses one', async () => {
    show();
    const shelf = screen.getByRole('list', { name: 'Projects' });
    const tile = (name: RegExp) => within(shelf).getByRole('button', { name });
    expect(tile(/^shop/)).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(tile(/^blog/));
    expect(tile(/^blog/)).toHaveAttribute('aria-pressed', 'true');
    expect(tile(/^shop/)).toHaveAttribute('aria-pressed', 'false');
    await waitFor(() => expect(api.codeFolderBranches).toHaveBeenCalledWith('C:\\work\\blog'));
    expect(screen.getByRole('textbox', { name: 'Message' })).toHaveAttribute('placeholder', 'Say what you want done in blog…');
  });

  it('gives a newcomer things to ask for, and starts nothing until they send it', () => {
    const onStart = vi.fn();
    render(
      <FluentProvider theme={webDarkTheme}>
        <StartScreen projects={[]} narrow={false} onShowSessions={vi.fn()} onStart={onStart} />
      </FluentProvider>,
    );
    const ideas = screen.getByRole('list', { name: 'Ideas to start with' });
    fireEvent.click(within(ideas).getByRole('button', { name: /A little game/ }));
    expect(screen.getByRole('textbox', { name: 'Message' })).toHaveValue('Make a small game I can play in the browser, with a score, and that works on a phone too.');
    expect(onStart).not.toHaveBeenCalled();
  });

  it('takes the project used last, though the list of them comes late', async () => {
    const onStart = vi.fn().mockResolvedValue(undefined);
    const made = vi.spyOn(api, 'newCodeProject');
    const ui = (projects: CodeProject[], loaded: boolean) => (
      <FluentProvider theme={webDarkTheme}>
        <StartScreen projects={projects} loaded={loaded} narrow={false} onShowSessions={vi.fn()} onStart={onStart} />
      </FluentProvider>
    );
    const { rerender } = render(ui([], false));
    expect(screen.queryByText('A little game')).toBeNull();
    rerender(ui([project('C:\\work\\shop')], true));
    const box = screen.getByRole('textbox', { name: 'Message' });
    fireEvent.change(box, { target: { value: 'add a cart' } });
    await act(async () => { fireEvent.keyDown(box, { key: 'Enter' }); });
    await waitFor(() => expect(onStart).toHaveBeenCalled());
    expect(onStart.mock.calls[0][0]).toMatchObject({ folder: 'C:\\work\\shop' });
    expect(made).not.toHaveBeenCalled();
  });

  it('names a project from the first sentence, whole words only', () => {
    expect(projectName('Make a web page for my shop. Ask me its name first.')).toBe('Make a web page for my shop');
    expect(projectName('  ')).toBe('');
    expect(projectName('मेरी दुकान का पेज बनाओ। नाम पूछो')).toBe('मेरी दुकान का पेज बनाओ');
    expect(projectName('An unreasonably comprehensive administration dashboard for warehouses')).toBe('An unreasonably comprehensive');
  });

  it('needs no folder first: what is asked for gets a project of its own', async () => {
    const made = vi.spyOn(api, 'newCodeProject').mockResolvedValue({ folder: 'C:\\Users\\ada\\Primnox projects\\A page for my' });
    const onStart = vi.fn().mockResolvedValue(undefined);
    show(onStart);
    fireEvent.click(within(screen.getByRole('list', { name: 'Projects' })).getByRole('button', { name: /Start something new/ }));
    const box = screen.getByRole('textbox', { name: 'Message' });
    fireEvent.change(box, { target: { value: 'A page for my bakery' } });
    await act(async () => { fireEvent.keyDown(box, { key: 'Enter' }); });
    await waitFor(() => expect(onStart).toHaveBeenCalled());
    expect(made).toHaveBeenCalledWith('A page for my bakery');
    expect(onStart.mock.calls[0][0]).toMatchObject({ folder: 'C:\\Users\\ada\\Primnox projects\\A page for my', text: 'A page for my bakery' });
  });
});
