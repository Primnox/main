/* An event from one line of words (app/calendar/said.ts). */
import { describe, expect, it } from 'vitest';
import { readSaid } from '../src/app/calendar/said';

const NOW = new Date(2026, 11, 24, 10, 30); // a Thursday
const pad = (n: number) => String(n).padStart(2, '0');
const day = (d: Date | null) => (d ? `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}` : '');
const time = (m: number | null) => (m === null ? '' : `${pad(Math.floor(m / 60))}:${pad(m % 60)}`);
/** "title | day[..last] | from[-to] | the rest" */
const said = (text: string, now = NOW, locale = 'en-GB') => {
  const e = readSaid(text, now, locale);
  return [e.title, day(e.day) + (e.lastDay ? `..${day(e.lastDay)}` : ''), e.allDay ? 'all day' : time(e.from) + (e.to !== null ? `-${time(e.to)}` : ''),
    [e.repeat, e.until && `until ${day(e.until)}`, e.location && `@${e.location}`, e.remind !== null && `remind ${e.remind}`, e.ask && `ask: ${e.ask}`].filter(Boolean).join(', ')].join(' | ').replace(/( \| )+$/, '');
};

describe('one line', () => {
  it.each([
    ['Dinner with Meera Friday 8pm', 'Dinner with Meera | 2026-12-25 | 20:00'],
    ['Dentist tomorrow at 4 for 30 minutes', 'Dentist | 2026-12-25 | 16:00-16:30'],
    ['Team call Monday 10-11am', 'Team call | 2026-12-28 | 10:00-11:00'],
    ['call Ravi at 5', 'Call Ravi | 2026-12-24 | 17:00'],
    ['Lunch 1pm-2:30', 'Lunch | 2026-12-24 | 13:00-14:30'],
    ['Work 9 to 5pm tomorrow', 'Work | 2026-12-25 | 09:00-17:00'],
    ['Class from 6 to 7 on Tuesday', 'Class | 2026-12-29 | 18:00-19:00'],
    ['Between 3 and 4pm plumber', 'Plumber | 2026-12-24 | 15:00-16:00'],
    ['Flight 27 Dec 06:40', 'Flight | 2026-12-27 | 06:40'],
    ['New year party 31 december 9pm to 1am', 'New year party | 2026-12-31 | 21:00-01:00'],
    ['Lunch at noon tomorrow', 'Lunch | 2026-12-25 | 12:00'],
    ['Pick up the cake in 45 minutes', 'Pick up the cake | 2026-12-24 | 11:15'],
    ['Movie tonight', 'Movie | 2026-12-24 | 20:00'],
    ['dinner at 8 tomorrow', 'Dinner | 2026-12-25 | 20:00'],
    ['breakfast at 8 tomorrow', 'Breakfast | 2026-12-25 | 08:00'],
    ['Yoga tomorrow morning', 'Yoga | 2026-12-25 | 09:00'],
    ['Exam 2027-03-05 14:00 for 3 hours', 'Exam | 2027-03-05 | 14:00-17:00'],
    ['Standup for an hour and a half tomorrow 9.30 am', 'Standup | 2026-12-25 | 09:30-11:00'],
  ])('%s', (text, reads) => expect(said(text)).toBe(reads));
});

describe('days', () => {
  it.each([
    ['Goa trip 3-6 January', 'Goa trip | 2027-01-03..2027-01-06 | all day'],
    ['Goa trip January 3 to 6', 'Goa trip | 2027-01-03..2027-01-06 | all day'],
    ['Away from Monday to Wednesday', 'Away | 2026-12-28..2026-12-30 | all day'],
    ['Conference next Friday for 2 days', 'Conference | 2027-01-01..2027-01-02 | all day'],
    ['Market a week on Saturday', 'Market | 2027-01-02 | all day'],
    ['Drinks Friday week', 'Drinks | 2027-01-01 | all day'],
    ['Rent due 1 January', 'Rent due | 2027-01-01 | all day'],
    ['Holiday 28 Dec until 2 Jan', 'Holiday | 2026-12-28..2027-01-02 | all day'],
    ['Pay tax in 2 weeks', 'Pay tax | 2027-01-07 | all day'],
    ['Market this weekend', 'Market | 2026-12-26..2026-12-27 | all day'],
    ['Stock take all day Saturday', 'Stock take | 2026-12-26 | all day'],
    ['Next Monday dentist', 'Dentist | 2026-12-28 | all day'],
    ['The 3rd of March, bank', 'Bank | 2027-03-03 | all day'],
  ])('%s', (text, reads) => expect(said(text)).toBe(reads));
  it('reads 3/4 the way this computer writes it, and 25/12 either way', () => {
    expect(said('Bank 3/4', NOW, 'en-GB')).toBe('Bank | 2027-04-03 | all day');
    expect(said('Bank 3/4', NOW, 'en-US')).toBe('Bank | 2027-03-04 | all day');
    expect([said('Bank 25/12', NOW, 'en-US'), said('Bank 12/25', NOW, 'en-GB')]).toEqual(['Bank | 2026-12-25 | all day', 'Bank | 2026-12-25 | all day']);
  });
});

describe('again and again, where, and what for', () => {
  it.each([
    ['Yoga every Tuesday at 7am', 'Yoga | 2026-12-29 | 07:00 | weekly'],
    ['Payroll every other Friday at 10am', 'Payroll | 2026-12-25 | 10:00 | fortnightly'],
    ['Clean the oven every two weeks', 'Clean the oven |  |  | fortnightly'],
    ['Standup every weekday 9:30am', 'Standup | 2026-12-25 | 09:30 | weekdays'],
    ['Water the plants every day at 6pm until 10 January', 'Water the plants | 2026-12-24 | 18:00 | daily, until 2027-01-10'],
    ['Rent monthly on 1 January', 'Rent | 2027-01-01 | all day | monthly'],
    ['Meera’s birthday 3 March', 'Meera’s birthday | 2027-03-03 | all day | yearly'],
    ['Dinner at Ritz Friday 8pm', 'Dinner | 2026-12-25 | 20:00 | @Ritz'],
    ['Coffee with Dad @ Cafe Bodega tomorrow 11am', 'Coffee with Dad | 2026-12-25 | 11:00 | @Cafe Bodega'],
    ['remind me to call mum at 5', 'Call mum | 2026-12-24 | 17:00'],
    ['Flight tomorrow 6am, remind me 2 hours before', 'Flight | 2026-12-25 | 06:00 | remind 120'],
    ['tell me the news every morning at 8', 'The news | 2026-12-25 | 08:00 | daily, ask: Tell me the news'],
    ['Class every Thursday 9am', 'Class | 2026-12-31 | 09:00 | weekly'],
    ['Class every Thursday 6pm', 'Class | 2026-12-24 | 18:00 | weekly'],
  ])('%s', (text, reads) => expect(said(text)).toBe(reads));
});

it('begins a thing for weekdays on one', () => {
  expect(said('Standup every weekday 9:30am', new Date(2026, 11, 25, 12))).toBe('Standup | 2026-12-28 | 09:30 | weekdays');
});

describe('leaves alone what isn’t about when', () => {
  it.each([
    ['Dentist', 'Dentist'],
    ['Dinner for 5 to 6 people', 'Dinner for 5 to 6 people'],
    ['Look at Ravi’s plan', 'Look at Ravi’s plan'],
    ['Buy sun cream', 'Buy sun cream'],
    ['May comes over', 'May comes over'],
    ['Watch 2001', 'Watch 2001'],
    ['The cat sat on the mat', 'The cat sat on the mat'],
    ['Room 12 review', 'Room 12 review'],
    ['मीरा से मिलना', 'मीरा से मिलना'],
    ['', ''],
    ['31 April party', '31 April party'],
  ])('%s', (text, reads) => expect(said(text)).toBe(reads));
  it('is what was said, even when only a time was', () => {
    expect(said('Friday 8pm')).toBe(' | 2026-12-25 | 20:00');
  });
  it('never takes long over anything', () => {
    const began = performance.now();
    for (const t of ['at '.repeat(400), 'every '.repeat(300) + 'day', '1 to '.repeat(400), 'x'.repeat(3000), 'half an '.repeat(300)]) readSaid(t, NOW);
    expect(performance.now() - began).toBeLessThan(400);
  });
});
