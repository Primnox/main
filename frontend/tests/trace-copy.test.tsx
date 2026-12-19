import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { FluentProvider, webLightTheme } from '@fluentui/react-components';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { TraceDialog } from '../src/app/TraceDialog';
import { NoticeHost } from '../src/app/NoticeHost';
import { api } from '../src/lib/crs';

const show = () =>
  render(
    <FluentProvider theme={webLightTheme}>
      <NoticeHost />
      <TraceDialog turnId="t1" onClose={vi.fn()} />
    </FluentProvider>,
  );

describe('copying a trace', () => {
  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('says it copied, or says it could not', async () => {
    vi.spyOn(api, 'trace').mockResolvedValue({ timeline: ['step one'], entries: [] } as never);
    const write = vi.fn().mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error('denied'));
    Object.assign(navigator, { clipboard: { writeText: write } });
    show();
    fireEvent.click(await screen.findByRole('button', { name: 'Copy' }));
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeInTheDocument();
    expect(write).toHaveBeenCalledWith('step one');
    fireEvent.click(screen.getByRole('button', { name: 'Copied' }));
    expect((await screen.findByRole('alert')).textContent).toContain('Could not copy the trace.');
  });
});
