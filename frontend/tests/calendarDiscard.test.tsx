/* Closing the event form with edits asks first; an untouched form just closes. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { CalendarView } from '../src/app/views/CalendarView';
import { api } from '../src/lib/crs';

afterEach(() => vi.restoreAllMocks());

const openForm = async () => {
  vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: [], google: { connected: false } });
  render(<PrimnoxFluentProvider><CalendarView /></PrimnoxFluentProvider>);
  await screen.findByText('Nothing scheduled.');
  await userEvent.click(screen.getByRole('button', { name: /new event|add event|^new$/i }));
  await screen.findByRole('dialog');
};

describe('event form discard guard', () => {
  it('closes at once when nothing was typed', async () => {
    await openForm();
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });

  it('asks before discarding typed changes, and Keep editing returns to the form', async () => {
    await openForm();
    await userEvent.click(screen.getByRole('button', { name: 'Change the details' }));
    await userEvent.type(screen.getByRole('textbox', { name: /title/i }), 'Dentist');
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(await screen.findByText('Discard your changes to this event?')).toBeTruthy();
    expect(screen.getByRole('dialog')).toBeTruthy();
    await userEvent.click(screen.getByRole('button', { name: 'Keep editing' }));
    await waitFor(() => expect(screen.queryByText('Discard your changes to this event?')).toBeNull());
    expect((screen.getByRole('textbox', { name: /title/i }) as HTMLInputElement).value).toBe('Dentist');
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Discard' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  });
});
