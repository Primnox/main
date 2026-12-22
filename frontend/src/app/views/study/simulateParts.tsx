import { useState } from 'react';
import type { ReactNode } from 'react';
import { makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, STUDY_MONO, studyVar as v } from '@primnox/ui';

/* What the two kinds of simulator share: a lesson's own engine
 * (EngineSimulator) and a science model (ModelSimulator). */

export const useSimulateStyles = makeStyles({
  card: {
    width: '520px', boxSizing: 'border-box', backgroundColor: v('card'), border: `1px solid ${v('focusBorder')}`,
    borderRadius: '16px', boxShadow: v('cardShadow'), fontFamily: STUDY_FONT, color: v('text'), overflow: 'hidden',
  },
  head: { minHeight: '52px', boxSizing: 'border-box', display: 'flex', alignItems: 'center', justifyContent: 'space-between', columnGap: '12px', padding: '8px 16px', borderBottom: `1px solid ${v('rule')}` },
  title: { fontWeight: 600, fontSize: '14px', overflowWrap: 'anywhere' },
  body: { padding: '8px 16px 16px', display: 'flex', flexDirection: 'column', rowGap: '12px' },
  event: { margin: 0, fontSize: '14px', lineHeight: '22px', minHeight: '22px', overflowWrap: 'anywhere' },
  note: { margin: 0, fontSize: '13px', lineHeight: '20px', color: v('text2') },
  small: { margin: 0, fontSize: '12px', lineHeight: '18px', color: v('text3') },
  bad: { margin: 0, fontSize: '13px', lineHeight: '20px', color: v('alert') },
  row: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '8px' },
  label: { fontSize: '13px', color: v('text2') },
  btn: {
    minHeight: '32px', padding: '0 12px', borderRadius: '8px', border: 0, backgroundColor: v('raised'), color: v('text2'),
    fontFamily: STUDY_FONT, fontSize: '13px', cursor: 'pointer', whiteSpace: 'nowrap',
    ':disabled': { opacity: 0.45, cursor: 'default' },
    ':hover': { color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  main: { backgroundColor: v('brand'), color: v('onBrand'), fontWeight: 600, ':hover': { color: v('onBrand') } },
  on: { backgroundColor: v('brandChip'), color: v('brandText'), fontWeight: 600, boxShadow: `inset 0 0 0 1px ${v('brandLine')}`, ':hover': { color: v('brandText') } },
  input: {
    height: '32px', boxSizing: 'border-box', padding: '0 12px', borderRadius: '8px', border: `1px solid ${v('line')}`,
    backgroundColor: v('input'), color: v('text'), fontFamily: STUDY_FONT, fontSize: '14px',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  grow: { flex: 1, minWidth: '120px' },
  params: { '& > [role=radiogroup]': { marginTop: '8px' } },
  short: { width: '84px' },
  slider: { display: 'grid', gridTemplateColumns: '148px 1fr 92px', alignItems: 'center', columnGap: '12px', minHeight: '32px' },
  range: { width: '100%', margin: 0, accentColor: v('brand'), cursor: 'pointer', ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '4px', borderRadius: '4px' } },
  value: { fontFamily: STUDY_MONO, fontSize: '12px', color: v('text2'), textAlign: 'right', whiteSpace: 'nowrap' },
  counts: { margin: 0, display: 'flex', flexWrap: 'wrap', columnGap: '20px', rowGap: '6px' },
  countLabel: { fontSize: '12px', lineHeight: '16px', color: v('text3') },
  countValue: { margin: 0, fontSize: '15px', lineHeight: '22px', fontWeight: 600, overflowWrap: 'anywhere' },
  goals: { margin: 0, padding: '12px 14px', borderRadius: '12px', backgroundColor: v('raised'), listStyleType: 'none', display: 'flex', flexDirection: 'column', rowGap: '8px' },
  goalsHead: { fontSize: '12px', color: v('text3'), display: 'flex', justifyContent: 'space-between' },
  goal: { display: 'flex', columnGap: '10px', fontSize: '13px', lineHeight: '20px', color: v('text') },
  goalDone: { color: v('text2') },
  tick: { flex: 'none', width: '18px', height: '18px', marginTop: '1px', borderRadius: '50%', border: `1.5px solid ${v('nodeLine')}`, boxSizing: 'border-box', display: 'grid', placeItems: 'center' },
  tickDone: { backgroundColor: v('brand'), border: 0, color: v('onBrand') },
});

const KEY = 'primnox.study.goals';
const LESSONS_KEPT = 100;

/* The goals reached in a lesson stay ticked after the settings move on, and
   the next time it is opened. Kept on this PC beside the last lesson opened. */
export function useReached(lessonId: string): [Set<string>, (ids: string[]) => void] {
  const read = (): Record<string, string[]> => {
    try { return JSON.parse(window.localStorage.getItem(KEY) ?? '{}'); } catch { return {}; }
  };
  const [reached, setReached] = useState(() => new Set(read()[lessonId] ?? []));
  const add = (ids: string[]) => {
    const fresh = ids.filter((id) => !reached.has(id));
    if (!fresh.length) return;
    const next = new Set([...reached, ...fresh]);
    setReached(next);
    try {
      const { [lessonId]: _old, ...rest } = read();
      const kept = Object.entries(rest).slice(-(LESSONS_KEPT - 1));
      window.localStorage.setItem(KEY, JSON.stringify(Object.fromEntries([...kept, [lessonId, [...next]]])));
    } catch {
      // Storage blocked: the ticks last as long as the lesson is open.
    }
  };
  return [reached, add];
}

export function Goals({ goals, reached }: { goals: { id: string; text: string }[]; reached: Set<string> }) {
  const s = useSimulateStyles();
  if (!goals.length) return null;
  const done = goals.filter((g) => reached.has(g.id)).length;
  return (
    <ul className={s.goals} aria-label="Can you…">
      <li className={s.goalsHead} aria-hidden="true"><span>Can you…</span><span>{done} of {goals.length}</span></li>
      {goals.map((g) => {
        const ok = reached.has(g.id);
        return (
          <li key={g.id} className={mergeClasses(s.goal, ok && s.goalDone)} data-done={ok ? 'true' : undefined}>
            <span className={mergeClasses(s.tick, ok && s.tickDone)} role="img" aria-label={ok ? 'Done' : 'Not yet'}>
              {ok && <svg width="10" height="10" viewBox="0 0 10 10" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M1.5 5.5L4 8l4.5-6" /></svg>}
            </span>
            <span>{g.text}</span>
          </li>
        );
      })}
    </ul>
  );
}

export function Counts({ counts }: { counts: { label: string; value: string }[] }) {
  const s = useSimulateStyles();
  if (!counts.length) return null;
  return (
    <dl className={s.counts}>
      {counts.map((c) => (
        <div key={c.label}>
          <dt className={s.countLabel}>{c.label}</dt>
          <dd className={s.countValue}>{c.value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Slider({ label, unit, min, max, step, value, shown, onChange }: {
  label: string; unit?: string; min: number; max: number; step: number; value: number; shown?: string; onChange: (n: number) => void;
}) {
  const s = useSimulateStyles();
  const says = `${shown ?? Number(value.toFixed(2)).toLocaleString('en-US')}${unit ? `${/^[%°]/.test(unit) ? '' : ' '}${unit}` : ''}`;
  return (
    <label className={s.slider}>
      <span className={s.label}>{label}</span>
      <input className={s.range} type="range" min={min} max={max} step={step} value={value} aria-label={label} aria-valuetext={says}
        onChange={(e) => onChange(Number(e.target.value))} />
      <span className={s.value}>{says}</span>
    </label>
  );
}

/* One of a few. */
export function Choice<T extends string | number>({ label, options, value, onChange }: {
  label: string; options: { id: T; label: string }[]; value: T; onChange: (id: T) => void;
}) {
  const s = useSimulateStyles();
  return (
    <div className={s.row} role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button key={o.id} type="button" role="radio" aria-checked={o.id === value} className={mergeClasses(s.btn, o.id === value && s.on)} onClick={() => onChange(o.id)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function SimulateCard({ title, label, action, picture, children }: { title: string; label: string; action?: ReactNode; picture: ReactNode; children: ReactNode }) {
  const s = useSimulateStyles();
  return (
    <section className={s.card} aria-label={label} data-canvas-part="lesson">
      <div className={s.head}><span className={s.title}>{title}</span>{action}</div>
      {picture}
      <div className={s.body}>{children}</div>
    </section>
  );
}
