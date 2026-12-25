import { expect, it } from 'vitest';
import { byItself } from '../src/lib/byItself';
import { askInWords } from '../src/app/askInWords';

it('reads what the calendar asked as the words and the time', () => {
  expect(byItself('What is in the news?\n\n(Scheduled for Wednesday 23 December, 08:00. Do it now.)')).toEqual({ words: 'What is in the news?', when: 'Wednesday 23 December, 08:00' });
  for (const t of ['What is in the news?', '(Scheduled for Monday. Do it now.)', 'a\n\n(Scheduled for Monday. Do it now.) and more']) expect(byItself(t)).toEqual({ words: t, when: null });
});

it('asks for an approval in words', () => {
  const p = (action: string) => ({ id: 'p', action, detail: '', options: [{ id: 'allow_once', label: 'Allow once' }, { id: 'deny', label: "Don't allow" }] }) as never;
  expect(askInWords(p('schedule_task'))).toMatchObject({ action: 'Do something later', options: [{ label: 'Yes, do it' }, { label: 'No' }] });
  expect(askInWords(p('calendar_delete'))).toMatchObject({ action: 'Delete an event', options: [{ label: 'Allow once' }, { label: "Don't allow" }] });
  expect(askInWords(p('Open Notepad'))).toMatchObject({ action: 'Open Notepad' });
});
