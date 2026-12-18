import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { BackgroundBar } from '../src/app/code/BackgroundBar';
import { api, type BackgroundJob } from '../src/lib/crs';

const job = (over: Partial<BackgroundJob> = {}): BackgroundJob => ({
  id: 'bg1',
  command: 'npm run dev',
  description: 'Start the dev server',
  url: 'http://localhost:5173/',
  started: Date.now() / 1000 - 75,
  running: true,
  exit_code: null,
  stopped: false,
  ended: null,
  last: ['  Local:   http://localhost:5173/'],
  ...over,
});

describe('commands left running in Code', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('shows nothing when nothing runs', async () => {
    vi.spyOn(api, 'codeBackground').mockResolvedValue({ jobs: [] });
    const { container } = render(<BackgroundBar sessionId="s" poke="0" onOpen={() => undefined} />);
    await Promise.resolve();
    expect(container.textContent).toBe('');
  });

  it('names it, opens its address, stops it, then lets it be removed', async () => {
    vi.spyOn(api, 'codeBackground').mockResolvedValue({ jobs: [job()] });
    const stop = vi
      .spyOn(api, 'codeStopBackground')
      .mockResolvedValueOnce({ jobs: [job({ running: false, stopped: true, ended: Date.now() / 1000 })] })
      .mockResolvedValueOnce({ jobs: [] });
    const onOpen = vi.fn();
    render(
      <FluentProvider theme={webLightTheme}>
        <BackgroundBar sessionId="s" poke="0" onOpen={onOpen} />
      </FluentProvider>,
    );
    expect(await screen.findByText('Start the dev server')).toBeTruthy();
    expect(screen.getByText('1m 15s')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: /localhost:5173/ }));
    expect(onOpen).toHaveBeenCalledWith('http://localhost:5173/');

    const row = screen.getByRole('button', { expanded: false });
    fireEvent.click(row);
    expect(screen.getByRole('button', { expanded: true })).toBeTruthy();
    expect(screen.getByText(/\$ npm run dev/)).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Stop Start the dev server' }));
    expect(await screen.findByText('stopped')).toBeTruthy();
    expect(stop).toHaveBeenCalledWith('s', 'bg1', false);
    fireEvent.click(screen.getByRole('button', { name: 'Remove Start the dev server from the list' }));
    await vi.waitFor(() => expect(stop).toHaveBeenLastCalledWith('s', 'bg1', true));
    await vi.waitFor(() => expect(screen.queryByText('Start the dev server')).toBeNull());
  });
});

describe('a background command that ended', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('says it failed rather than giving the exit code alone, and says when a stop fails', async () => {
    const ended = { running: false, stopped: false, ended: Date.now() / 1000 };
    vi.spyOn(api, 'codeBackground').mockResolvedValue({ jobs: [job({ ...ended, exit_code: 1 }), job({ ...ended, id: 'bg2', description: 'Build', exit_code: 0 })] });
    vi.spyOn(api, 'codeStopBackground').mockRejectedValue(new Error('offline'));
    render(
      <FluentProvider theme={webLightTheme}>
        <BackgroundBar sessionId="s" poke="0" onOpen={() => undefined} />
      </FluentProvider>,
    );
    expect(await screen.findByText('failed · exit 1')).toBeTruthy();
    expect(screen.getByText('finished')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Remove Build from the list' }));
    expect(await screen.findByRole('alert')).toBeTruthy();
  });
});
