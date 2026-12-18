/* A Code session's goal, a question on the side, and what fills the model's window
 * (coding/goals.py, coding/aside.py). */
import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, Caption1, DialogActions, DialogBody, DialogContent, DialogSurface, Textarea, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { GooSpinner, PnxCheckCircleFilled, PnxDismiss, PnxPlay, PnxSend, PnxTaskList } from '@primnox/ui';
import { api, type CodeContext, type CodeGoal } from '../../lib/crs';
import { DeskTitle } from '../desk/DeskTitle';
import { Dialog } from '../Dialog';
import { MarkdownMessage } from '../MarkdownMessage';
import { codeError } from './errors';

const useStyles = makeStyles({
  goal: {
    display: 'flex', alignItems: 'center', gap: '8px', boxSizing: 'border-box', width: '100%', maxWidth: '840px', margin: '0 auto 8px', minHeight: '36px', padding: '4px 4px 4px 12px', borderRadius: '12px',
    border: `1px solid ${tokens.colorNeutralStroke2}`, backgroundColor: tokens.colorNeutralBackground1,
  },
  met: { border: `1px solid color-mix(in srgb, ${tokens.colorPaletteGreenForeground1} 45%, transparent)` },
  words: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  line: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  muted: { color: tokens.colorNeutralForeground3 },
  green: { color: tokens.colorPaletteGreenForeground1 },
  answer: { maxHeight: '50vh', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '12px', marginTop: '12px' },
  asked: { alignSelf: 'flex-end', maxWidth: '85%', padding: '8px 12px', borderRadius: '12px', backgroundColor: tokens.colorNeutralBackground3, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' },
  write: { display: 'flex', alignItems: 'flex-end', gap: '8px', marginTop: '12px' },
  box: { flex: 1, minWidth: 0 },
  meter: { display: 'flex', height: '10px', borderRadius: '4px', overflow: 'hidden', gap: '2px', backgroundColor: tokens.colorNeutralBackground4, margin: '12px 0' },
  rows: { display: 'grid', gridTemplateColumns: '10px minmax(0, 1fr) auto auto', columnGap: '10px', rowGap: '8px', alignItems: 'center', fontVariantNumeric: 'tabular-nums' },
  dot: { width: '10px', height: '10px', borderRadius: '4px' },
  end: { textAlign: 'end' },
});

/** The session's goal, kept up with while it is being worked on. */
export function useGoal(id: string, running: boolean) {
  const [goal, setGoal] = useState<CodeGoal | null>(null);
  const look = useCallback(() => api.codeGoal(id).then((r) => setGoal(r.goal), () => undefined), [id]);
  useEffect(() => void look(), [look, running]);
  const checking = goal?.state === 'working' && !running;
  useEffect(() => {
    if (!checking) return;
    const t = window.setInterval(look, 2500);
    return () => window.clearInterval(t);
  }, [checking, look]);
  return { goal, setGoal, checking };
}

export function GoalBar({ goal, checking, onGo, onClear }: { goal: CodeGoal; checking: boolean; onGo: () => void; onClear: () => void }) {
  const s = useStyles();
  const met = goal.state === 'met';
  const under = met ? 'Met' : goal.state === 'paused' ? goal.missing || 'Paused' : checking ? 'Checking whether it’s met…' : goal.rounds ? `Round ${goal.rounds + 1}. ${goal.missing}` : 'Working until this is true';
  return (
    <div className={mergeClasses(s.goal, met && s.met, 'pnx-reply-in')} role="status" aria-label="Goal">
      {met ? <PnxCheckCircleFilled className={s.green} /> : checking ? <GooSpinner size="extra-tiny" /> : <PnxTaskList />}
      <span className={s.words}>
        <span className={s.line} title={goal.condition}>{goal.condition}</span>
        <Caption1 className={mergeClasses(s.line, s.muted)} title={under}>{under}</Caption1>
      </span>
      {goal.state === 'paused' && <Button size="small" icon={<PnxPlay />} onClick={onGo}>Go on</Button>}
      <Tooltip content={met ? 'Put away' : 'Clear the goal'} relationship="label"><Button size="small" appearance="subtle" icon={<PnxDismiss />} onClick={onClear} /></Tooltip>
    </div>
  );
}

/** /btw and /recap. Nothing here is written to the session, and closing it is the end of it. */
export function AsideDialog({ sessionId, first, onClose }: { sessionId: string; first: { question?: string; recap?: boolean }; onClose: () => void }) {
  const s = useStyles();
  const [talk, setTalk] = useState<{ q: string; a: string }[]>([]);
  const [text, setText] = useState('');
  const [asking, setAsking] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  const ask = async (q: string, recap = false) => {
    setAsking(q);
    setError(null);
    try {
      const { answer } = await api.codeAside(sessionId, recap ? { recap: true } : { question: q });
      if (live.current) setTalk((t) => [...t, { q, a: answer }]);
    } catch (e) {
      if (!live.current) return;
      setError(codeError(e));
      if (!recap) setText(q);
    } finally {
      if (live.current) setAsking(null);
    }
  };
  const begun = useRef(false);
  useEffect(() => {
    if (begun.current) return;
    begun.current = true;
    if (first.recap) void ask('', true);
    else if (first.question) void ask(first.question);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, with what it was opened with
  }, []);
  const send = () => {
    const q = text.trim();
    if (!q || asking !== null) return;
    setText('');
    void ask(q);
  };
  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className="pnx-window" style={{ maxWidth: 600 }}>
        <DialogBody>
          <DeskTitle small hue={0} drawn={0}>{first.recap ? 'Where this session is' : 'On the side'}</DeskTitle>
          <DialogContent>
            {!first.recap && <Caption1 className={s.muted}>Primnox reads the session to answer. Nothing here is added to it.</Caption1>}
            <div className={s.answer} aria-live="polite">
              {talk.map((t, i) => <div key={i} style={{ display: 'contents' }}>{t.q && <div className={s.asked}>{t.q}</div>}<MarkdownMessage text={t.a} /></div>)}
              {asking !== null && <>{asking && <div className={s.asked}>{asking}</div>}<GooSpinner size="tiny" label="Reading the session…" /></>}
            </div>
            {error && <Caption1 role="alert" style={{ color: tokens.colorPaletteRedForeground1 }}>{error}</Caption1>}
            {/* A recap that failed left only the error: there is no box to ask in again. */}
            {error && first.recap && asking === null && (
              <Button size="small" style={{ alignSelf: 'flex-start' }} onClick={() => void ask('', true)}>
                Try again
              </Button>
            )}
            {!first.recap && (
              <form className={s.write} onSubmit={(e) => { e.preventDefault(); send(); }}>
                <Textarea
                  className={s.box} autoFocus resize="none" rows={2} aria-label="Question on the side" placeholder="Ask about this session" value={text} onChange={(_, d) => setText(d.value)}
                  onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
                />
                <Button type="submit" appearance="primary" icon={<PnxSend />} aria-label="Ask" disabled={!text.trim() || asking !== null} />
              </form>
            )}
          </DialogContent>
          <DialogActions><Button onClick={onClose}>Close</Button></DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

const SHADES = ['#8e95e1', '#5b9bf0', '#3fa9a5', '#d6a92f', '#e5646a'];
const count = (n: number) => (n >= 10_000 ? `${Math.round(n / 1000)}k` : n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n));

/** /context: what the next request spends the model's window on. */
export function ContextDialog({ sessionId, onClose, onCompact }: { sessionId: string; onClose: () => void; onCompact: () => void }) {
  const s = useStyles();
  const [data, setData] = useState<CodeContext | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.codeContext(sessionId).then(setData, (e) => setError(codeError(e)));
  }, [sessionId]);
  const whole = data ? Math.max(data.budget, data.used) : 1;
  const pct = (n: number) => `${Math.round((100 * n) / whole)}%`;
  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className="pnx-window" style={{ maxWidth: 520 }}>
        <DialogBody>
          <DeskTitle small hue={3} drawn={5}>What fills the context</DeskTitle>
          <DialogContent>
            {error && <Caption1 role="alert" style={{ color: tokens.colorPaletteRedForeground1 }}>{error}</Caption1>}
            {!data ? !error && <GooSpinner size="small" /> : (
              <>
                {/* A model that reports no window size made this "NaN%". */}
                <div>{count(data.used)} of {count(data.budget)} tokens{data.budget > 0 ? `, ${Math.round((100 * data.used) / data.budget)}%` : ''}</div>
                <div className={s.meter} aria-hidden="true">{data.parts.map((p, i) => p.tokens > 0 && <span key={p.name} style={{ width: `${(100 * p.tokens) / whole}%`, backgroundColor: SHADES[i % SHADES.length] }} />)}</div>
                <div className={s.rows}>
                  {data.parts.map((p, i) => (
                    <div key={p.name} style={{ display: 'contents' }}>
                      <span className={s.dot} style={{ backgroundColor: SHADES[i % SHADES.length] }} /><span>{p.name}</span><span className={s.end}>{count(p.tokens)}</span><Caption1 className={mergeClasses(s.muted, s.end)}>{pct(p.tokens)}</Caption1>
                    </div>
                  ))}
                  <span className={s.dot} style={{ backgroundColor: tokens.colorNeutralBackground4 }} /><span>Free</span><span className={s.end}>{count(data.free)}</span><Caption1 className={mergeClasses(s.muted, s.end)}>{pct(data.free)}</Caption1>
                </div>
                <Caption1 className={s.muted} style={{ display: 'block', marginTop: 12 }}>
                  Counted from the length of the text, so a little off from the provider’s own count.
                  {data.used > data.budget ? ' This is more than the model can read at once: choose one with a larger window, or start a fresh session.' : ''}
                  {data.summarized_turns ? ` ${data.summarized_turns} older ${data.summarized_turns === 1 ? 'request is' : 'requests are'} sent as a summary.` : ''}
                  {data.dropped_turns ? ` ${data.dropped_turns} older ${data.dropped_turns === 1 ? 'request is' : 'requests are'} left out.` : ''}
                </Caption1>
              </>
            )}
          </DialogContent>
          <DialogActions>
            {data && data.used > data.budget * 0.5 && <Button style={{ whiteSpace: 'nowrap' }} onClick={() => { onClose(); onCompact(); }}>Summarise into a fresh session</Button>}
            <Button appearance="primary" onClick={onClose}>Close</Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
