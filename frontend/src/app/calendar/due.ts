/* What is on the to-do list with a time, among the calendar's days: it is where somebody looks for what is on Friday.
 * It is not an event. It takes no time, nobody can open it as one, and it is ticked. */
import type { CalendarEvent, Todo } from '../../lib/crs';
import { dateKey, timeKey } from './dates';

export const isTodo = (e: Pick<CalendarEvent, 'source'>) => e.source === 'todo';
export const todoId = (e: Pick<CalendarEvent, 'id'>) => Number(e.id.slice('todo:'.length));

export const dueAsEvents = (open: readonly Todo[]): CalendarEvent[] =>
  open.flatMap((t) => {
    if (!t.due) return [];
    const on = new Date(t.due);
    const at = t.all_day ? dateKey(on) : `${dateKey(on)}T${timeKey(on)}`;
    return [{ id: `todo:${t.id}`, source: 'todo' as const, calendar: null, title: t.text, start: at, end: at, all_day: !!t.all_day, location: null, notes: null }];
  });
