/* The week as a wave (Poured and Liquid; flat has the month alone). High where a day is full, the drop at rest on today,
 * the events standing in it as pills, and over it what the week is like in a sentence (week.ts). The wave is only the
 * picture behind (wave.ts): the days and the pills are buttons over it, and it is as high as what it has to hold, which
 * is measured here, so a larger text or a longer title makes a higher wave and never a pill sticking out of one.
 *
 * With too little room for seven days of words each day has its number of things, and pressing it shows them below. */
import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react';
import { getPalette, usePalette } from '@primnox/ui';
import type { CalendarEvent } from '../../lib/crs';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { COLOURS, INK } from '../desk/colours';
import { Painted, type Paint } from '../liquid/Painted';
import { TEXT_SCALE, useTextSize } from '../textSize';
import { useElementWidth } from '../useWidth';
import { dateKey, dayFmt, describeWhen, span } from './dates';
import { isTodo } from './due';
import { between, level, paintWave, same, type Water } from './wave';
import { dayOf, pillTime, shown, type Said, type WeekDay } from './week';

/** Seven days of words need this much, at the usual size of text: about 86 pixels for a day. */
const WORDS_MIN = 660;
/** How long the water takes to settle. */
const SETTLE = 900;
const shortDay = new Intl.DateTimeFormat(undefined, { weekday: 'short' });
const other = (words: string) => (/\p{L}/u.test(words) && !/\p{Script=Latin}/u.test(words) ? 'other' : undefined);

type Moving = { to: Water; from: Water | null; began: number };
/** A little past where it is going, and back, as water does. */
const settle = (t: number) => (t >= 1 ? 1 : 1 - Math.exp(-5 * t) * Math.cos(7 * t));
const at_ = (m: Moving): Water => (m.from ? between(m.from, m.to, settle((performance.now() - m.began) / SETTLE)) : m.to);

export function WeekWave({ week, way, known, said, today, selected, now, onDay, onEvent, onNew, onMore }: {
  week: WeekDay[]; way: 'poured' | 'liquid';
  /** Whether these days have been read. Until then nothing is said to be on them, or not to be. */
  known: boolean; said: Said;
  /** As dateKey has them. */ today: string; selected: string; now: number;
  onDay: (day: Date) => void; onEvent: (e: CalendarEvent, day: Date) => void; onNew: (day: Date) => void;
  /** All of a day that has more than fits here. */ onMore: (day: Date) => void;
}) {
  const box = useRef<HTMLElement>(null);
  const [text] = useTextSize();
  const words = useElementWidth(box) >= WORDS_MIN * TEXT_SCALE[text];
  const brand = getPalette(usePalette().palette).main;
  const [water, setWater] = useState<Moving | null>(null);
  /* What was measured last. Asked of the state instead, in an updater that made a new one each time it was run, React ran
     it again with every drawing while an earlier change was still waiting, and each was another change: the window made
     narrow enough for the short week took the page down. */
  const latest = useRef<Moving | null>(null);

  const measure = useCallback(() => {
    const el = box.current;
    if (!el) return;
    const crests = [...el.querySelectorAll<HTMLElement>('.pnx-week-day')].map((day) => {
      const top = day.querySelector<HTMLElement>('.pnx-week-pills, .pnx-week-count') ?? day.querySelector<HTMLElement>('.pnx-week-name b')!;
      return { x: day.offsetLeft + day.offsetWidth / 2, wide: day.offsetWidth, high: el.clientHeight - top.offsetTop + 14 };
    });
    const at = [...el.querySelectorAll('.pnx-week-day')].findIndex((day) => day.hasAttribute('data-today'));
    const to: Water = { crests, drop: at < 0 ? null : crests[at].x, r: words ? 27 : 20 };
    const was = latest.current;
    if (was && same(was.to, to)) return;
    // It moves when what is in it changed, and not when the window did.
    const moves = was && level(was.to, to) && !prefersReducedMotion();
    latest.current = { to, from: moves ? at_(was) : null, began: performance.now() };
    setWater(latest.current);
  }, [words]);
  useLayoutEffect(measure);
  useLayoutEffect(() => {
    if (typeof ResizeObserver === 'undefined' || !box.current) return undefined;
    const sized = new ResizeObserver(measure);
    sized.observe(box.current);
    return () => sized.disconnect();
  }, [measure]);
  const moving = !!water?.from;
  useEffect(() => {
    if (!moving) return undefined;
    const t = window.setTimeout(() => {
      if (latest.current) latest.current = { ...latest.current, from: null };
      setWater(latest.current);
    }, SETTLE - (performance.now() - (water?.began ?? 0)));
    return () => window.clearTimeout(t);
  }, [water, moving]);

  const paint = useCallback<Paint>((pen, w, h) => {
    if (!water) return;
    const lit = way === 'liquid';
    paintWave(pen, w, h, at_(water), { ground: lit ? null : COLOURS[3], water: lit ? COLOURS[1] : INK, lines: lit ? null : COLOURS[3], brand, lit });
  }, [water, way, brand]);

  return (
    <section ref={box} className="pnx-week" data-way={way} data-words={words || undefined} aria-label="The week">
      <Painted paint={paint} live={moving} depth={18} className="pnx-week-wave" />
      <div className="pnx-week-say">
        {said.over && <span className="pnx-week-over">{said.over}</span>}
        <h2 dir="auto" data-script={other(said.head)} title={said.over ? said.head : undefined}>{said.head}</h2>
        {said.rest && <p>{said.rest}</p>}
      </div>
      <ol className="pnx-week-days" key={`${dateKey(week[0].date)}${known}`}>
        {week.map(({ date, events }) => {
          const key = dateKey(date);
          const [some, more] = shown(events);
          return (
            /* Anywhere in a day's own part of the water picks it, for a mouse; the button below is what a keyboard has. */
            <li key={key} className="pnx-week-day" data-today={key === today || undefined} data-selected={key === selected || undefined} onClick={() => onDay(date)} onDoubleClick={(e) => { if (!(e.target as Element).closest('.pnx-week-pill')) onNew(date); }}>
              <button
                type="button"
                className="pnx-week-name"
                aria-pressed={key === selected}
                aria-current={key === today ? 'date' : undefined}
                aria-label={`${dayFmt.format(date)}${key === today ? ', today' : ''}${known ? `, ${events.length} ${events.length === 1 ? 'event' : 'events'}` : ''}`}
              >
                {!words && events.length > 0 && <span className="pnx-week-count" style={{ marginBottom: Math.min(events.length, 7) * 12 - 6 }}>{events.length}</span>}
                <b>{shortDay.format(date)}</b>
                <span className="pnx-week-date">{date.getDate()}</span>
              </button>
              {words && events.length > 0 && (
                <div className="pnx-week-pills">
                  {some.map((e) => {
                    const time = pillTime(e, date) || dayOf(e, date);
                    const todo = isTodo(e);
                    const quiet = (!todo && span(e)[1] <= now) || e.repeat === 'daily' || e.repeat === 'weekdays';
                    return (
                      <button
                        key={e.id}
                        type="button"
                        className="pnx-week-pill"
                        data-kind={todo ? 'todo' : e.ask ? 'ask' : e.source === 'google' || e.source === 'link' ? 'other' : undefined}
                        data-quiet={quiet || undefined}
                        title={todo ? `To do: ${e.title}` : `${e.title} · ${describeWhen(e)}`}
                        aria-label={todo ? `To do: ${e.title}${time ? `, ${time}` : ''}` : `${e.title}, ${describeWhen(e)}`}
                        onClick={(ev) => { ev.stopPropagation(); onEvent(e, date); }}
                      >
                        <span dir="auto" className="pnx-week-title">{e.title}</span>
                        {time && <span className="pnx-week-time">{time}</span>}
                      </button>
                    );
                  })}
                  {more > 0 && (
                    <button type="button" className="pnx-week-pill pnx-week-more" aria-label={`${more} more on ${dayFmt.format(date)}`} onClick={(ev) => { ev.stopPropagation(); onMore(date); }}>
                      +{more} more
                    </button>
                  )}
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
