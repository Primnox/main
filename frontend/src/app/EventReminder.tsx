/* "Dentist, in 10 minutes": something in the calendar about to start, said over whatever is open.
 *
 * It stays until it is answered. One that slides away by itself is missed by whoever had gone to make tea, which is
 * who it is for. What to say and when is the backend's (agenda/rules.py): this only asks, shows, and passes on the
 * answer, so two windows, or a browser using this PC, show the same ones and settle them for each other. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { makeStyles, tokens, useAnnounce } from '@fluentui/react-components';
import { api, type EventReminder as Reminder } from '../lib/crs';
import { callOver, chime } from '../lib/callOver';
import { INK } from './desk/colours';

const LOOK_MS = 15_000;
const AGAIN = 10;
const SHOWN = 3;

const clock = new Intl.DateTimeFormat(undefined, { hour: 'numeric', minute: '2-digit' });

/** "In 10 minutes", "Now", "20 minutes ago", "Today": how it stands to now. */
export function standing(r: Pick<Reminder, 'for' | 'all_day'>, now: number): string {
  if (r.all_day) {
    const days = Math.round((new Date(r.for).setHours(0, 0, 0, 0) - new Date(now).setHours(0, 0, 0, 0)) / 86_400_000);
    return days <= -1 ? 'Yesterday' : days === 0 ? 'Today' : days === 1 ? 'Tomorrow' : `In ${days} days`;
  }
  const mins = Math.round((r.for - now) / 60_000);
  const far = Math.abs(mins);
  if (far < 1) return 'Now';
  const said = far < 60 ? `${far} ${far === 1 ? 'minute' : 'minutes'}`
    : far < 1440 ? `${Math.round(far / 60)} ${Math.round(far / 60) === 1 ? 'hour' : 'hours'}`
      : `${Math.round(far / 1440)} ${Math.round(far / 1440) === 1 ? 'day' : 'days'}`;
  return mins > 0 ? `In ${said}` : `${said} ago`;
}

const key = (r: Reminder) => `${r.id} ${r.for}`;

const useStyles = makeStyles({
  /* Under the title bar, out of the way of the box you are typing in. */
  host: { position: 'fixed', top: '52px', right: '16px', zIndex: 1000, display: 'flex', flexDirection: 'column', gap: '10px', width: 'min(372px, calc(100vw - 32px))' },
  card: {
    position: 'relative',
    overflow: 'hidden',
    padding: '18px 20px 16px',
    borderRadius: '24px',
    // The colour events have on Home and in the calendar.
    backgroundColor: '#E0A85C',
    color: INK,
    boxShadow: '0 18px 50px -12px rgba(0, 0, 0, .55)',
    animationName: { from: { opacity: 0, transform: 'translateY(-14px) scale(.97)' }, to: { opacity: 1, transform: 'none' } },
    animationDuration: '320ms',
    animationTimingFunction: 'cubic-bezier(0.23, 1, 0.32, 1)',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
  /* A ring coming off a bell: the family's line, faint, behind the words. */
  art: { position: 'absolute', right: '-26px', top: '-26px', width: '170px', height: '170px', pointerEvents: 'none' },
  when: { fontSize: '15px', lineHeight: '20px', fontWeight: tokens.fontWeightSemibold },
  time: { display: 'block', fontSize: '44px', lineHeight: '46px', fontWeight: tokens.fontWeightBold, letterSpacing: '-0.045em', fontVariantNumeric: 'tabular-nums' },
  open: {
    display: 'block', width: '100%', margin: 0, padding: 0, border: 'none', background: 'none', color: 'inherit', fontFamily: 'inherit', textAlign: 'left', cursor: 'pointer',
    borderRadius: '8px', ':focus-visible': { outline: `2px solid ${INK}`, outlineOffset: '4px' },
  },
  name: { display: 'block', marginTop: '6px', fontSize: '20px', lineHeight: '25px', fontWeight: tokens.fontWeightSemibold, letterSpacing: '-0.015em', overflowWrap: 'anywhere' },
  where: { display: 'block', fontSize: '15px', lineHeight: '20px', overflowWrap: 'anywhere' },
  answers: { display: 'flex', flexWrap: 'wrap', gap: '8px', marginTop: '14px' },
  answer: {
    minHeight: '38px', padding: '0 18px', border: 'none', borderRadius: '999px', fontFamily: 'inherit', fontSize: '15px', fontWeight: tokens.fontWeightSemibold, cursor: 'pointer',
    backgroundColor: 'rgba(12, 12, 20, .13)', color: INK,
    ':hover': { backgroundColor: 'rgba(12, 12, 20, .2)' }, ':focus-visible': { outline: `2px solid ${INK}`, outlineOffset: '2px' },
  },
  ok: { minHeight: '38px', padding: '0 24px', border: 'none', borderRadius: '999px', fontFamily: 'inherit', fontSize: '15px', fontWeight: tokens.fontWeightSemibold, cursor: 'pointer',
    backgroundColor: INK, color: '#ffffff', ':hover': { backgroundColor: '#23232f' }, ':focus-visible': { outline: `2px solid ${INK}`, outlineOffset: '2px' } },
  more: { padding: '0 20px', fontSize: '15px', color: tokens.colorNeutralForeground2 },
});

export function EventReminder({ onOpenCalendar }: { onOpenCalendar?: () => void }) {
  const styles = useStyles();
  const [due, setDue] = useState<Reminder[]>([]);
  const [now, setNow] = useState(() => Date.now());
  const { announce } = useAnnounce();
  const said = useRef(new Set<string>());
  // Answered here and not yet heard back: the next look must not put it up again.
  const answered = useRef(new Set<string>());

  const look = useCallback(async () => {
    try {
      const got = await api.reminders();
      const fresh = got.due.filter((r) => !answered.current.has(key(r)));
      setNow(Date.now());
      setDue(fresh);
      const news = fresh.filter((r) => !said.current.has(key(r)));
      if (news.length) {
        news.forEach((r) => said.current.add(key(r)));
        const [first] = news;
        const line = `${standing(first, Date.now())}${first.all_day ? '' : `, at ${clock.format(first.for)}`}${first.location ? `, ${first.location}` : ''}`;
        chime();
        callOver(news.length === 1 ? first.title : `${first.title} and ${news.length - 1} more`, line, `event-${key(first)}`);
        announce(`Reminder: ${first.title}. ${line}`, { priority: 1 });
      }
      return got.next;
    } catch {
      return null; // the service is starting, or gone: the next look asks again
    }
  }, [announce]);

  useEffect(() => {
    let live = true;
    let timer = 0;
    const round = async () => {
      window.clearTimeout(timer);
      const next = await look();
      if (!live) return;
      // To the second when one is near; else a look now and then, for what a chat has just put in.
      timer = window.setTimeout(round, next === null ? LOOK_MS : Math.min(LOOK_MS, Math.max(500, next - Date.now() + 50)));
    };
    void round();
    // Timers sleep with the PC: what passed meanwhile is said on waking.
    const woke = () => void round();
    window.addEventListener('focus', woke);
    document.addEventListener('visibilitychange', woke);
    return () => {
      live = false;
      window.clearTimeout(timer);
      window.removeEventListener('focus', woke);
      document.removeEventListener('visibilitychange', woke);
    };
  }, [look]);

  const answer = async (r: Reminder, snooze?: number) => {
    const k = key(r);
    answered.current.add(k);
    setDue((was) => was.filter((x) => key(x) !== k));
    try {
      await api.settleReminder(r, snooze);
      // To be said again in ten minutes, it has to count as new then.
      if (snooze) said.current.delete(k);
    } catch {
      // Not heard: it comes back with the next look, rather than being lost.
      answered.current.delete(k);
      return;
    }
    // A look already on its way may still bring it: a moment before it may be shown again.
    window.setTimeout(() => answered.current.delete(k), 3000);
  };

  if (!due.length) return null;
  return (
    <section className={styles.host} aria-label="Reminders">
      {due.slice(0, SHOWN).map((r) => (
        <article key={key(r)} className={styles.card} aria-label={`Reminder: ${r.title}`}>
          <svg className={styles.art} viewBox="0 0 170 170" fill="none" stroke={INK} aria-hidden="true">
            <circle cx="92" cy="78" r="30" strokeWidth="7" /><circle cx="92" cy="78" r="9" fill={INK} stroke="none" />
            <circle cx="92" cy="78" r="50" strokeWidth="2.5" opacity=".28" /><circle cx="92" cy="78" r="71" strokeWidth="2.5" opacity=".18" />
          </svg>
          <button type="button" className={styles.open} onClick={onOpenCalendar} aria-label={`${r.title}: open the calendar`}>
            <span className={styles.when}>{standing(r, now)}</span>
            <span className={styles.time}>{r.all_day ? 'All day' : clock.format(r.for)}</span>
            <span className={styles.name}>{r.title}</span>
            {r.location && <span className={styles.where}>{r.location}</span>}
          </button>
          <div className={styles.answers}>
            <button type="button" className={styles.ok} onClick={() => void answer(r)}>OK</button>
            <button type="button" className={styles.answer} onClick={() => void answer(r, AGAIN)}>Again in {AGAIN} minutes</button>
          </div>
        </article>
      ))}
      {due.length > SHOWN && <span className={styles.more}>and {due.length - SHOWN} more</span>}
    </section>
  );
}
