/* The answers to a question: numbered buttons, one tap or one key each. Shared
 * by a lesson's predictions and Review, so a question looks and works the same
 * in both. It shows what was picked and what was right; the parent decides. */
import { useEffect, useRef } from 'react';
import { Button, makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, STUDY_MONO, v } from './palette';

const useStyles = makeStyles({
  options: { marginTop: '12px', display: 'flex', flexDirection: 'column', rowGap: '8px' },
  opt: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'flex-start',
    columnGap: '12px',
    width: '100%',
    minHeight: '46px',
    padding: '12px 14px',
    borderRadius: '12px',
    border: `1px solid ${v('line')}`,
    backgroundColor: v('opt'),
    color: v('text'),
    fontFamily: STUDY_FONT,
    fontSize: '14px',
    fontWeight: 500,
    textAlign: 'left',
    ':hover': { backgroundColor: v('optOn'), color: v('text'), border: `1px solid ${v('brandLine')}` },
    ':hover:active': { backgroundColor: v('optOn'), color: v('text') },
    ':disabled': { backgroundColor: v('opt'), color: v('text'), cursor: 'default' },
    ':disabled:hover': { backgroundColor: v('opt'), color: v('text'), border: `1px solid ${v('line')}` },
  },
  optOn: {
    border: `1px solid ${v('brand')}`,
    backgroundColor: v('optOn'),
    ':disabled': { backgroundColor: v('optOn'), border: `1px solid ${v('brand')}` },
    ':disabled:hover': { backgroundColor: v('optOn'), border: `1px solid ${v('brand')}` },
  },
  optWrong: {
    border: `1px solid ${v('alert')}`,
    backgroundColor: v('alertSoft'),
    ':disabled': { backgroundColor: v('alertSoft'), border: `1px solid ${v('alert')}` },
    ':disabled:hover': { backgroundColor: v('alertSoft'), border: `1px solid ${v('alert')}` },
  },
  key: {
    width: '24px',
    height: '24px',
    flex: 'none',
    borderRadius: '8px',
    display: 'grid',
    placeItems: 'center',
    backgroundColor: v('chip'),
    color: v('text2'),
    fontFamily: STUDY_MONO,
    fontWeight: 600,
    fontSize: '12px',
  },
  keyOn: { backgroundColor: v('brand'), color: v('onBrand') },
  keyWrong: { backgroundColor: v('alert'), color: v('onBrand') },
});

export interface StudyChoicesProps {
  choices: string[];
  /* What was picked, when one was. */
  picked?: number;
  /* The right one, once it may be shown. */
  answer?: number;
  /* Answered, skipped, or being checked: nothing can be picked. */
  locked?: boolean;
  onPick: (index: number) => void;
}

export function StudyChoices({ choices, picked, answer, locked = false, onPick }: StudyChoicesProps) {
  const s = useStyles();
  /* The number badges are real shortcuts while a question waits, unless the
     learner is typing somewhere. */
  const pick = useRef(onPick);
  pick.current = onPick;
  useEffect(() => {
    if (locked) return;
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      if (target && (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable)) return;
      // A held key repeats: it answered this question and then the next one.
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return;
      const n = Number(e.key);
      if (Number.isInteger(n) && n >= 1 && n <= choices.length) {
        e.preventDefault();
        pick.current(n - 1);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [locked, choices.length]);

  return (
    <div className={s.options}>
      {choices.map((text, i) => {
        const chosen = picked === i;
        const wrong = chosen && answer !== undefined && i !== answer;
        const on = (chosen && !wrong) || (answer !== undefined && i === answer);
        return (
          <Button
            key={text}
            className={mergeClasses(s.opt, on && s.optOn, wrong && s.optWrong)}
            aria-pressed={chosen}
            aria-keyshortcuts={String(i + 1)}
            disabled={locked}
            onClick={() => onPick(i)}
          >
            <span aria-hidden="true" className={mergeClasses(s.key, on && s.keyOn, wrong && s.keyWrong)}>{i + 1}</span>
            {text}
          </Button>
        );
      })}
    </div>
  );
}
