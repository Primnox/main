/* An event cannot be made to end before it starts: the form says so and Save is
 * off, instead of failing after the person presses it. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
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

describe('event form', () => {
  it('refuses an end before the start and turns Save off', async () => {
    await openForm();
    await userEvent.click(screen.getByRole('button', { name: 'Change the details' }));
    await userEvent.type(screen.getByRole('textbox', { name: /title/i }), 'Dentist');
    const dates = document.querySelectorAll<HTMLInputElement>('input[type="date"]');
    const [start, end] = [dates[0], dates[1]];
    expect(end.min).toBe(start.value);
    fireEvent.change(end, { target: { value: '2000-01-01' } });
    expect(screen.getByText('This is before the start.')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Save' }) as HTMLButtonElement).disabled).toBe(true);
  });
});
