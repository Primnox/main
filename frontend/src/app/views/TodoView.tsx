/* What you have to do. One list, yours: a chat puts things on it, and one leaves it done or dropped, never forgotten
 * (backend todos/). You tick, add and drop here, and can put back what a chat took off. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, MessageBar, MessageBarBody, Textarea, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxCheckCircleFilled, PnxClock16, PnxDismiss12, SkeletonRows } from '@primnox/ui';
import { ago } from '../../lib/ago';
import { api, errorText, type Todo, type Todos } from '../../lib/crs';
import { isComposing } from '../../lib/keys';
import { parseWhen } from '../calendar/dates';
import { CouldntLoad } from '../CouldntLoad';
import { EmptyState, Page, PageHeader } from '../PageChrome';
import { useDressed } from '../liquid/Painted';
import { ThreadList } from '../todo/ThreadList';
import { dueSaid, isLate, readDue } from '../todo/due';
import { useMinute } from '../../lib/useMinute';

const useStyles = makeStyles({
  add: {
    display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, padding: '8px 8px 8px 12px', marginBottom: tokens.spacingVerticalL, borderRadius: '24px', backgroundColor: 'var(--pnx-desk)',
    ':focus-within': { boxShadow: 'inset 0 0 0 2px var(--pnx-desk-up)' },
  },
  box: { flex: 1, minWidth: 0, '& textarea': { fontSize: '16px', lineHeight: '22px', minHeight: '22px', padding: '9px 8px' } },
  list: { listStyleType: 'none', margin: 0, padding: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  row: { display: 'flex', alignItems: 'center', gap: '6px', padding: '8px 12px 8px 8px', borderRadius: '16px', backgroundColor: 'var(--pnx-desk)', '&:hover .pnx-todo-do, &:focus-within .pnx-todo-do': { opacity: 1 } },
  /* The whole row ticks: a ring 22px wide is a small thing to aim at. */
  tick: {
    flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', gap: '14px', padding: '8px', border: 'none', borderRadius: '12px', background: 'none', color: 'inherit', fontFamily: 'inherit', textAlign: 'left', cursor: 'pointer',
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}` }, '&:hover > i': { backgroundColor: 'color-mix(in srgb, #3FB8AE 30%, transparent)' },
  },
  ring: { flex: 'none', display: 'grid', placeItems: 'center', width: '24px', height: '24px', borderRadius: '50%', boxShadow: `inset 0 0 0 2px ${tokens.colorNeutralForeground3}`, fontStyle: 'normal' },
  ringDone: { boxShadow: 'none', color: '#3FB8AE', fontSize: '26px' },
  ringOff: { boxShadow: `inset 0 0 0 2px ${tokens.colorNeutralStroke1}`, color: tokens.colorNeutralForeground3 },
  words: { minWidth: 0, display: 'flex', flexDirection: 'column' },
  text: { fontSize: '18px', lineHeight: '25px', fontWeight: tokens.fontWeightSemibold, letterSpacing: '-0.01em', overflowWrap: 'anywhere' },
  over: { fontSize: '16px', lineHeight: '22px', fontWeight: tokens.fontWeightRegular, color: tokens.colorNeutralForeground3, textDecorationLine: 'line-through' },
  why: { fontSize: '14px', lineHeight: '19px', color: tokens.colorNeutralForeground3 },
  /* Quiet until the row is pointed at, and always there on a phone. */
  act: { flex: 'none', opacity: 0, transitionProperty: 'opacity', transitionDuration: '150ms', '@media (hover: none)': { opacity: 1 } },
  head: { margin: `${tokens.spacingVerticalXXL} 0 ${tokens.spacingVerticalM}`, fontSize: '15px', lineHeight: '20px', fontWeight: tokens.fontWeightSemibold, color: tokens.colorNeutralForeground3 },
  quiet: { backgroundColor: 'transparent', padding: '0 12px 0 8px' },
  message: { marginBottom: tokens.spacingVerticalM },
  /* What was read out of the words, before they are kept. */
  read: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '6px 12px', margin: '-8px 0 16px 20px', fontSize: '15px', lineHeight: '20px', color: tokens.colorNeutralForeground2 },
  readWhen: { display: 'inline-flex', alignItems: 'center', gap: '6px', fontWeight: tokens.fontWeightSemibold, color: tokens.colorNeutralForeground1 },
  due: { display: 'inline-flex', alignItems: 'center', gap: '6px', fontSize: '15px', lineHeight: '20px', color: tokens.colorNeutralForeground2 },
  late: { color: tokens.colorPaletteRedForeground1, fontWeight: tokens.fontWeightSemibold },
});

export function TodoView({ onOpenChat }: { onOpenChat?: (id: string) => void }) {
  const styles = useStyles();
  const [all, setAll] = useState<Todos | null>(null);
  const [draft, setDraft] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [unread, setUnread] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  /* Poured and Liquid have a layout of their own (todo/ThreadList.tsx), which shows a tick before it is answered. */
  const dressed = useDressed();
  const [left, setLeft] = useState(0);
  const now = useMinute();
  /* "Tomorrow" was part of what it is called, and not a time: the words are kept as they are. */
  const [asIs, setAsIs] = useState(false);
  const lines = draft.split('\n').filter((l) => l.trim());
  const items = lines.map((l) => (asIs ? { text: l.trim() } : readDue(l, new Date(now))));
  const timed = items.filter((i) => i.due);
  const stamp = useRef(0);

  const load = useCallback(async () => {
    const at = stamp.current;
    try {
      const got = await api.todos();
      if (at === stamp.current) setAll(got);
      setUnread(null);
    } catch (e) {
      setUnread(errorText(e));
    }
  }, []);
  useEffect(() => {
    void load();
    // A chat in another window may have changed it.
    const back = () => void load();
    window.addEventListener('focus', back);
    // Ticked where it popped up (EventReminder.tsx).
    window.addEventListener('pnx:todos', back);
    return () => {
      window.removeEventListener('focus', back);
      window.removeEventListener('pnx:todos', back);
    };
  }, [load]);

  const run = async (work: () => Promise<Todos>) => {
    setError(null);
    try {
      setAll(await work());
    } catch (e) {
      setError(errorText(e));
      void load();
    }
  };
  const add = () => {
    const text = draft.trim();
    if (!text) return;
    setDraft('');
    setAsIs(false);
    void run(() => api.addTodos(items).catch((e) => {
      setDraft(text); // what was typed is not lost with the failure
      throw e;
    })).then(() => box.current?.focus());
  };
  const set = (t: Todo, state: Todo['state']) => void run(() => api.changeTodo(t.id, { state }));

  const settledList = (of: Todos, putBack: (t: Todo) => void) =>
    of.settled.length > 0 ? (
      <>
        <h2 className={styles.head}>In the last two weeks</h2>
        <ul className={styles.list} aria-label="Done or dropped">
          {of.settled.map((t) => (
            <li key={t.id} className={mergeClasses(styles.row, styles.quiet)}>
              <button type="button" className={styles.tick} aria-label={`Put back: ${t.text}`} title="Put it back" onClick={() => putBack(t)}>
                <i className={mergeClasses(styles.ring, t.state === 'done' ? styles.ringDone : styles.ringOff)} aria-hidden="true">{t.state === 'done' ? <PnxCheckCircleFilled /> : null}</i>
                <span className={styles.words}>
                  <span className={mergeClasses(styles.text, styles.over)}>{t.text}</span>
                  <span className={styles.why}>{t.state === 'done' ? 'Done' : `Not needed${t.why ? `: ${t.why}` : ''}`}, {ago(t.changed_at)}</span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      </>
    ) : null;
  const count = dressed ? left : all?.open.length;

  return (
    <Page width="narrow">
      <PageHeader title="To do" meta={all && count ? `${count} left` : undefined} description="It stays here until it is done or dropped. Primnox adds to it when you ask, in any chat." />
      <div className={mergeClasses('pnx-remember', styles.add)}>
        <Textarea
          ref={box}
          className={styles.box}
          aria-label="Something to do"
          placeholder="Something to do"
          rows={1}
          resize="none"
          value={draft}
          onChange={(_, d) => { setDraft(d.value); if (!d.value.trim()) setAsIs(false); }}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !isComposing(e) && !e.shiftKey) {
              e.preventDefault();
              add();
            }
          }}
        />
        <Button className="pnx-jelly pnx-drop" appearance="primary" disabled={!draft.trim()} onClick={add}>Add</Button>
      </div>
      {timed.length > 0 && (
        <div className={styles.read} role="status">
          {items.length === 1 ? (
            <span>
              {timed[0].text}: <span className={styles.readWhen}><PnxClock16 aria-hidden="true" />{dueSaid({ due: +parseWhen(timed[0].due!), all_day: !timed[0].due!.includes('T') }, now)}</span>
            </span>
          ) : <span>{`${timed.length} of these ${timed.length === 1 ? 'has' : 'have'} a time. You will be told when it comes.`}</span>}
          <Button size="small" appearance="subtle" onClick={() => setAsIs(true)}>Keep the words as they are</Button>
        </div>
      )}
      {error && <MessageBar intent="error" layout="multiline" className={styles.message}><MessageBarBody>{error}</MessageBarBody></MessageBar>}
      {unread && <CouldntLoad what="your to-do list" error={unread} retry={() => void load()} />}
      {all === null ? (unread ? null : <SkeletonRows rows={3} flat label="Reading your list…" />) : dressed ? (
        <ThreadList all={all} setAll={setAll} stamp={stamp} onOpenChat={onOpenChat} settled={settledList} onLeft={setLeft} />
      ) : (
        <>
          {all.open.length === 0 && (
            <EmptyState scene="notes" title={all.settled.length ? 'All done' : 'Nothing to do'}>
              {all.settled.length ? 'Nothing is left on your list.' : 'Add something above, or say it in a chat: “Put calling the bank on my to-do list.”'}
            </EmptyState>
          )}
          <ul className={styles.list} aria-label="To do">
            {all.open.map((t) => (
              <li key={t.id} className={styles.row}>
                <button type="button" className={styles.tick} aria-label={`Done: ${t.text}`} onClick={() => set(t, 'done')}>
                  <i className={styles.ring} aria-hidden="true" />
                  <span className={styles.words}>
                    <span className={styles.text}>{t.text}</span>
                    {!!t.due && <span className={mergeClasses(styles.due, isLate(t, now) && styles.late)}><PnxClock16 aria-hidden="true" />{dueSaid(t, now)}</span>}
                  </span>
                </button>
                {!!t.due && <Button className={mergeClasses('pnx-todo-do', styles.act)} appearance="subtle" aria-label={`No time: ${t.text}`} title="Take its time away" icon={<PnxDismiss12 />} onClick={() => void run(() => api.changeTodo(t.id, { due: '' }))}>No time</Button>}
                {t.conversation_id && onOpenChat && (
                  <Button className={mergeClasses('pnx-todo-do', styles.act)} appearance="subtle" aria-label={`Open the chat it came from: ${t.text}`} onClick={() => onOpenChat(t.conversation_id!)}>Its chat</Button>
                )}
                <Button className={mergeClasses('pnx-todo-do', styles.act)} aria-label={`Not needed: ${t.text}`} onClick={() => set(t, 'dropped')}>Not needed</Button>
              </li>
            ))}
          </ul>
          {settledList(all, (t) => set(t, 'open'))}
        </>
      )}
    </Page>
  );
}
