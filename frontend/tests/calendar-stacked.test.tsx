/* At phone width the selected day goes under the month instead of beside it:
 * side by side the 320px day panel left the month 135px wide. */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { CalendarView } from '../src/app/views/CalendarView';
import { api } from '../src/lib/crs';

const at = (width: number) => {
  vi.spyOn(api, 'calendarEvents').mockResolvedValue({ events: [], google: { connected: false } });
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockReturnValue({ width } as DOMRect);
  render(<PrimnoxFluentProvider><CalendarView /></PrimnoxFluentProvider>);
};
const direction = () => getComputedStyle(screen.getByRole('complementary', { name: 'Selected day' }).parentElement!).flexDirection;

afterEach(() => vi.restoreAllMocks());

describe('Calendar width', () => {
  it('puts the day beside the month when there is room', async () => {
    at(1100);
    await screen.findByText('Nothing scheduled.');
    expect(direction()).not.toBe('column');
  });
  it('puts the day under the month at phone width', async () => {
    at(420);
    await screen.findByText('Nothing scheduled.');
    expect(direction()).toBe('column');
  });
});
