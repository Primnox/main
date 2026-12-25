/* The screens for setting Code up and looking back on it: /add-dir, /output-style,
 * /fewer-permission-prompts, /doctor, /insights, /import, and the board a /batch works on.
 * Each is one sheet with a head in its own colour, like everything on the desk. */
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { Button, Caption1, Checkbox, DialogActions, DialogBody, DialogContent, DialogSurface, Input, MessageBar, MessageBarBody, Radio, RadioGroup } from '@fluentui/react-components';
import { GooSpinner, PnxDelete16, PnxFolderOpen16 } from '@primnox/ui';
import { api, type CodeBatch, type CodeDoctor, type CodeImport, type CodeInsights, type CodeStyles } from '../../lib/crs';
import { COLOURS, INK } from '../desk/colours';
import { TileSkin } from '../liquid/Skin';
import { DeskTitle } from '../desk/DeskTitle';
import { Dialog } from '../Dialog';
import { codeError } from './errors';

const [TEAL, PERI, BONE, AMBER, CLAY] = COLOURS;
export type SheetName = 'add-dir' | 'output-style' | 'fewer-permission-prompts' | 'doctor' | 'insights' | 'import';
export const SHEETS: ReadonlySet<string> = new Set<SheetName>(['add-dir', 'output-style', 'fewer-permission-prompts', 'doctor', 'insights', 'import']);

function Sheet({ title, about, hue, drawn, error, onClose, actions, children }: { title: string; about: string; hue: string; drawn: number; error?: string | null; onClose: () => void; actions?: ReactNode; children: ReactNode }) {
  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className="pnx-window">
        <DialogBody>
          <DeskTitle hue={(COLOURS as readonly string[]).indexOf(hue)} drawn={drawn}>{title}</DeskTitle>
          <DialogContent className="pnx-window-body">
            <p className="pnx-window-about">{about}</p>
            {error && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{error}</MessageBarBody>
              </MessageBar>
            )}
            {children}
          </DialogContent>
          <DialogActions>{actions ?? <Button appearance="primary" onClick={onClose}>Done</Button>}</DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/** What a sheet shows, asked for when it opens. */
function useAsked<T>(ask: () => Promise<T>, plain?: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const first = useRef({ ask, plain });
  const run = useCallback((p: Promise<T>) => p.then((d) => { setData(d); setError(null); return true; }, (e) => { setError(codeError(e)); return false; }), []);
  useEffect(() => {
    void run(first.current.ask()).then((ok) => {
      // What was typed after the command couldn't be done: say so, over what there is.
      if (!ok) first.current.plain?.().then(setData, () => undefined);
    });
  }, [run]);
  return { data, error, run, setError };
}

const waiting = <GooSpinner size="small" />;

/* ── /add-dir ─────────────────────────────────────────────────────────── */
function DirsSheet({ sessionId, args, onClose }: { sessionId: string; args?: string; onClose: () => void }) {
  const { data, error, run } = useAsked(() => (args ? api.addCodeDir(sessionId, args) : api.codeDirs(sessionId)), () => api.codeDirs(sessionId));
  const [path, setPath] = useState('');
  const [picking, setPicking] = useState(false);
  const add = async (folder: string) => {
    if (folder.trim() && (await run(api.addCodeDir(sessionId, folder.trim())))) setPath('');
  };
  return (
    <Sheet title="Extra folders" hue={TEAL} drawn={2} error={error} onClose={onClose} about="Let this session read and change files in other folders too, like a library the app uses. The same approvals apply there. Their own hooks and servers are not started.">
      {!data && !error ? waiting : (
        <ul className="pnx-lines" aria-label="Extra folders">
          {(data?.folders ?? []).map((f) => (
            <li key={f.folder}>
              <span className="pnx-line-main"><b>{f.folder.split(/[\\/]/).filter(Boolean).pop()}</b><small>{f.exists ? f.folder : `${f.folder} is gone`}</small></span>
              <Button appearance="subtle" icon={<PnxDelete16 />} aria-label={`Take out ${f.folder}`} onClick={() => void run(api.removeCodeDir(sessionId, f.folder))} />
            </li>
          ))}
          {data?.folders.length === 0 && <li className="pnx-line-none">Only the project’s own folder so far.</li>}
        </ul>
      )}
      <form className="pnx-window-add" onSubmit={(e) => { e.preventDefault(); void add(path); }}>
        <Input value={path} onChange={(_, d) => setPath(d.value)} placeholder="../shared-library, or a full path" aria-label="Folder to add" />
        <Button type="submit" disabled={!path.trim()}>Add</Button>
        <Button
          type="button"
          icon={<PnxFolderOpen16 />}
          disabled={picking}
          onClick={() => {
            setPicking(true);
            void api.pickCodeFolder().then((r) => (r.folder ? add(r.folder) : undefined), () => undefined).finally(() => setPicking(false));
          }}
        >
          Choose…
        </Button>
      </form>
    </Sheet>
  );
}

/* ── /output-style ────────────────────────────────────────────────────── */
function StyleSheet({ sessionId, args, onClose }: { sessionId: string; args?: string; onClose: () => void }) {
  const { data, error, run } = useAsked<CodeStyles>(() => (args ? api.setCodeStyle(sessionId, args) : api.codeStyles(sessionId)), () => api.codeStyles(sessionId));
  return (
    <Sheet title="How it answers" hue={PERI} drawn={1} error={error} onClose={onClose} about="A style changes how Primnox talks in this project, from its next reply. What it may do stays the same.">
      {!data ? (error ? null : waiting) : (
        <RadioGroup className="pnx-picks" value={data.current} onChange={(_, d) => void run(api.setCodeStyle(sessionId, d.value))} aria-label="Output style">
          {data.styles.map((s) => (
            <Radio key={s.name} value={s.name} label={{ children: <span className="pnx-line-main"><b>{s.name[0].toUpperCase() + s.name.slice(1)}</b><small>{s.description}{s.source !== 'built in' ? ` (${s.source})` : ''}</small></span> }} />
          ))}
        </RadioGroup>
      )}
      <Caption1 className="pnx-window-note">Your own: a Markdown file in .primnox/output-styles.</Caption1>
    </Sheet>
  );
}

/* ── /fewer-permission-prompts ────────────────────────────────────────── */
const ruleWords = (rule: string) => rule.replace(/^Bash\((.*?)(:\*)?\)$/, '$1');

function AllowSheet({ sessionId, onClose }: { sessionId: string; onClose: () => void }) {
  const { data, error, run } = useAsked(() => api.codeAllow(sessionId));
  const [picked, setPicked] = useState<string[] | null>(null);
  const on = picked ?? (data ? [...data.own, ...data.suggestions.filter((s) => s.safe).map((s) => s.rule)] : []);
  const flip = (rule: string) => setPicked(on.includes(rule) ? on.filter((r) => r !== rule) : [...on, rule]);
  const rows = data ? [...data.own.map((rule) => ({ rule, label: ruleWords(rule), note: 'Always allowed now' })), ...data.suggestions.map((s) => ({ rule: s.rule, label: s.label, note: `You said yes ${s.times} times${s.safe ? '. It only looks' : ''}` }))] : [];
  return (
    <Sheet
      title="Fewer questions"
      hue={AMBER}
      drawn={3}
      error={error}
      onClose={onClose}
      about="Commands you approve again and again in this project. The ones you tick stop asking here. Chained to another command, they still ask."
      actions={
        <>
          <Button appearance="subtle" onClick={onClose}>Cancel</Button>
          <Button appearance="primary" disabled={!rows.length} onClick={() => void run(api.setCodeAllow(sessionId, on)).then((ok) => ok && onClose())}>Save</Button>
        </>
      }
    >
      {!data ? (error ? null : waiting) : rows.length === 0 ? (
        <p className="pnx-line-none">Nothing to save you yet. Once you have approved a command twice, it shows here.</p>
      ) : (
        <ul className="pnx-lines">
          {rows.map((r) => (
            <li key={r.rule}><Checkbox checked={on.includes(r.rule)} onChange={() => flip(r.rule)} label={{ children: <span className="pnx-line-main"><b className="pnx-code-words">{r.label}</b><small>{r.note}</small></span> }} /></li>
          ))}
        </ul>
      )}
    </Sheet>
  );
}

/* ── /doctor ──────────────────────────────────────────────────────────── */
const STATE_WORDS = { bad: 'Not working', warn: 'Could be better', ok: 'Fine' } as const;

function DoctorSheet({ sessionId, onClose, onFix }: { sessionId: string; onClose: () => void; onFix: (command: string) => void }) {
  const { data, error, run } = useAsked<CodeDoctor>(() => api.codeDoctor(sessionId));
  const [looking, setLooking] = useState(false);
  const said = !data ? 'Looking…' : data.bad ? `${data.bad} ${data.bad === 1 ? 'thing is' : 'things are'} broken` : data.warn ? 'It works. A few things could be better' : 'Everything is fine';
  return (
    <Sheet
      title={said}
      hue={data?.bad ? CLAY : data?.warn ? AMBER : TEAL}
      drawn={4}
      error={error}
      onClose={onClose}
      about="What Code needs on this PC and in this project, checked just now."
      actions={
        <>
          <Button appearance="subtle" disabled={looking} onClick={() => { setLooking(true); void run(api.codeDoctor(sessionId)).finally(() => setLooking(false)); }}>{looking ? 'Looking…' : 'Look again'}</Button>
          <Button appearance="primary" onClick={onClose}>Done</Button>
        </>
      }
    >
      {!data ? (error ? null : waiting) : (
        <ul className="pnx-lines pnx-stagger">
          {data.rows.map((r) => (
            <li key={r.title} data-state={r.state}>
              <i className="pnx-state" role="img" aria-label={STATE_WORDS[r.state]} />
              <span className="pnx-line-main"><b>{r.title}</b>{r.detail && <small>{r.detail}</small>}</span>
              {r.command && <Button onClick={() => onFix(r.command!)}>Fix</Button>}
            </li>
          ))}
        </ul>
      )}
    </Sheet>
  );
}

/* ── /insights ────────────────────────────────────────────────────────── */
const DAYS = [7, 30, 90];
const day = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });
const short = new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 });

function InsightsSheet({ onClose, onFix }: { onClose: () => void; onFix: (command: string) => void }) {
  const [days, setDays] = useState(30);
  const { data, error, run } = useAsked<CodeInsights>(() => api.codeInsights(30));
  const most = Math.max(1, ...(data?.by_day.map((d) => d.requests) ?? [1]));
  const stats = data ? ([[data.requests, 'requests'], [data.sessions, 'sessions'], [data.files_changed, 'files changed'], [data.questions, 'questions asked']] as const) : [];
  return (
    <Sheet title="Looking back" hue={PERI} drawn={5} error={error} onClose={onClose} about="How you used Code, counted on this PC. Nothing is sent anywhere.">
      <div className="pnx-days" role="radiogroup" aria-label="How far back">
        {DAYS.map((d) => <button key={d} type="button" role="radio" aria-checked={days === d} onClick={() => { setDays(d); void run(api.codeInsights(d)); }}>{d} days</button>)}
      </div>
      {!data ? (error ? null : waiting) : data.requests === 0 ? <p className="pnx-line-none">Nothing in the last {data.days} days.</p> : (
        <>
          <div className="pnx-stats">
            {stats.map(([n, what], i) => <div key={what} style={{ backgroundColor: [TEAL, AMBER, BONE, CLAY][i], color: INK }}><b>{short.format(n)}</b><span>{what}</span></div>)}
          </div>
          <div className="pnx-bars" role="img" aria-label={`Requests a day, at most ${most}. ${data.by_day.filter((d) => d.requests).length} days with work.`}>
            {data.by_day.map((d) => <i key={d.day} title={`${day.format(new Date(`${d.day}T12:00`))}: ${d.requests}`} style={{ height: `${Math.max(3, (d.requests / most) * 100)}%` }} data-none={!d.requests || undefined} />)}
          </div>
          {data.ideas.length > 0 && (
            <section>
              <h3>What would help</h3>
              <ul className="pnx-lines">
                {data.ideas.map((i) => <li key={i.text}><span className="pnx-line-main">{i.text}</span><Button onClick={() => onFix(i.command)}>/{i.command}</Button></li>)}
              </ul>
            </section>
          )}
          {data.wrong.length > 0 && (
            <section>
              <h3>What went wrong</h3>
              <ul className="pnx-lines">{data.wrong.map((w) => <li key={w.what}><span className="pnx-line-main">{w.what}</span><b>{w.times}×</b></li>)}</ul>
            </section>
          )}
          <section className="pnx-two">
            <div><h3>Projects</h3><ul className="pnx-lines">{data.projects.slice(0, 5).map((p) => <li key={p.folder}><span className="pnx-line-main" title={p.folder}>{p.folder.split(/[\\/]/).filter(Boolean).pop()}</span><b>{p.requests}</b></li>)}</ul></div>
            <div><h3>What it did</h3><ul className="pnx-lines">{data.tools.slice(0, 5).map((t) => <li key={t.name}><span className="pnx-line-main">{t.name}</span><b>{short.format(t.calls)}</b></li>)}</ul></div>
          </section>
        </>
      )}
    </Sheet>
  );
}

/* ── /import ──────────────────────────────────────────────────────────── */
const KIND_WORDS: Record<string, string> = { memory: 'Instructions', command: 'Command', skill: 'Skill', agent: 'Agent', style: 'Output style', rules: 'Rules', hook: 'Hook', server: 'MCP server' };

function ImportSheet({ onClose }: { onClose: () => void }) {
  const { data, error, run, setError } = useAsked<CodeImport>(() => api.codeImportScan());
  // Hooks and servers run programs by themselves, so those wait to be ticked.
  const [picked, setPicked] = useState<Set<string> | null>(null);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const on = picked ?? new Set((data?.items ?? []).filter((i) => !i.here && !i.runs).map((i) => i.id));
  const flip = (id: string) => {
    const next = new Set(on);
    if (!next.delete(id)) next.add(id);
    setPicked(next);
  };
  const bring = async () => {
    setBusy(true);
    try {
      const r = await api.codeImport([...on]);
      setDone(`Brought over ${r.done.length}.${r.skipped.length ? ` Left out ${r.skipped.map((s) => `${s.name} (${s.why})`).join(', ')}` : ''}`);
      setPicked(new Set());
      await run(api.codeImportScan());
    } catch (e) {
      setError(codeError(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Sheet
      title="Bring your setup"
      hue={CLAY}
      drawn={0}
      error={error}
      onClose={onClose}
      about="What you already set up in Claude Code, Codex, Gemini CLI or Cursor on this PC. It is copied; their files stay as they are, and nothing of yours here is replaced."
      actions={
        <>
          <Button appearance="subtle" onClick={onClose}>{done ? 'Done' : 'Cancel'}</Button>
          <Button appearance="primary" disabled={!on.size || busy} onClick={() => void bring()}>{busy ? 'Copying…' : `Bring ${on.size || ''}`.trim()}</Button>
        </>
      }
    >
      {done && <MessageBar intent="success" layout="multiline"><MessageBarBody>{done}</MessageBarBody></MessageBar>}
      {!data ? (error ? null : waiting) : data.items.length === 0 ? (
        <p className="pnx-line-none">Nothing to bring over. Primnox looked in the folders those apps keep in your home folder.</p>
      ) : (
        data.apps.map((app) => (
          <section key={app}>
            <h3>{app}</h3>
            <ul className="pnx-lines">
              {data.items.filter((i) => i.app === app).map((i) => (
                <li key={i.id}>
                  <Checkbox
                    checked={i.here || on.has(i.id)}
                    disabled={i.here || busy}
                    onChange={() => flip(i.id)}
                    label={{ children: <span className="pnx-line-main"><b>{i.name}</b><small>{KIND_WORDS[i.kind] ?? i.kind}{i.here ? ', already here' : i.runs ? ', runs by itself' : ''}{i.about ? `. ${i.about}` : ''}</small></span> }}
                  />
                </li>
              ))}
            </ul>
          </section>
        ))
      )}
    </Sheet>
  );
}

export function CodeSheet({ name, args, sessionId, onClose, onFix }: { name: SheetName; args?: string; sessionId: string; onClose: () => void; onFix: (command: string) => void }) {
  if (name === 'add-dir') return <DirsSheet sessionId={sessionId} args={args} onClose={onClose} />;
  if (name === 'output-style') return <StyleSheet sessionId={sessionId} args={args} onClose={onClose} />;
  if (name === 'fewer-permission-prompts') return <AllowSheet sessionId={sessionId} onClose={onClose} />;
  if (name === 'doctor') return <DoctorSheet sessionId={sessionId} onClose={onClose} onFix={onFix} />;
  if (name === 'insights') return <InsightsSheet onClose={onClose} onFix={onFix} />;
  return <ImportSheet onClose={onClose} />;
}

/* ── A batch at work ──────────────────────────────────────────────────── */
const FINAL = new Set(['completed', 'cancelled', 'failed', 'merged', 'removed']);
const PART_WORDS: Record<string, string> = { completed: 'Ready', merged: 'Merged', removed: 'Thrown away', failed: 'Failed', cancelled: 'Stopped', queued: 'Waiting its turn' };
const POLL_MS = 3000;

/** This session's batches: a tile for each part, filled in when it is merged. `tick` changes when a reply ends. */
export function BatchBoard({ sessionId, tick, onOpenSession, onGrow }: { sessionId: string; tick: number; onOpenSession: (id: string) => void; onGrow?: () => void }) {
  const [batches, setBatches] = useState<CodeBatch[]>([]);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [sure, setSure] = useState<string | null>(null);
  const load = useCallback(() => api.codeBatches(sessionId).then((r) => setBatches(r.batches ?? []), () => undefined), [sessionId]);
  const working = batches.some((b) => b.units.some((u) => !FINAL.has(u.status)));
  useEffect(() => {
    void load();
  }, [load, tick]);
  useEffect(() => onGrow?.(), [batches.length, problem, onGrow]);
  useEffect(() => {
    if (!working) return;
    const t = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(t);
  }, [working, load]);
  const act = async (p: Promise<{ problems?: { title: string; why: string }[] } | unknown>) => {
    setBusy(true);
    setProblem(null);
    setSure(null);
    try {
      const r = (await p) as { problems?: { title: string; why: string }[] } | undefined;
      // One reason that holds for several parts is said once.
      const why = new Map<string, string[]>();
      for (const x of r?.problems ?? []) why.set(x.why, [...(why.get(x.why) ?? []), x.title]);
      if (why.size) setProblem([...why].map(([w, titles]) => `${titles.join(', ')}: ${w}`).join(' '));
    } catch (e) {
      setProblem(codeError(e));
    } finally {
      await load();
      setBusy(false);
    }
  };
  return (
    <>
      {batches.map((b) => {
        const open = b.units.filter((u) => u.state === 'open');
        const ready = open.filter((u) => u.status === 'completed');
        const merged = b.units.filter((u) => u.state === 'merged').length;
        return (
          <section key={b.id} className="pnx-batch" aria-label={`Batch: ${b.goal}`}>
            <header><b>{b.goal}</b><span role="status">{merged} of {b.units.length} merged{ready.length ? `, ${ready.length} ready` : ''}</span></header>
            {problem && <MessageBar intent="warning" layout="multiline"><MessageBarBody>{problem}</MessageBarBody></MessageBar>}
            <ul className="pnx-batch-parts">
              {b.units.map((u, i) => {
                const final = FINAL.has(u.status);
                const hue = u.status === 'failed' ? CLAY : COLOURS[i % COLOURS.length];
                const lit = u.status === 'completed' || u.status === 'merged';
                return (
                  <li key={u.conversation_id} data-state={u.status} style={lit ? { backgroundColor: hue, color: INK } : undefined}>
                    {lit && <TileSkin colour={hue} seed={2 + i} />}
                    <button type="button" className="pnx-batch-open" disabled={u.state !== 'open'} onClick={() => onOpenSession(u.conversation_id)} aria-label={`Open ${u.title}`}>
                      <b>{u.title}</b>
                      <span>{!final && <i className="pnx-tile-live" />}{PART_WORDS[u.status] ?? 'Working'}{u.files ? `, ${u.files} ${u.files === 1 ? 'file' : 'files'} (+${u.insertions} −${u.deletions})` : ''}</span>
                    </button>
                    {u.state === 'open' && final && (
                      <div className="pnx-batch-do">
                        {u.status === 'completed' && u.files > 0 && <Button size="small" disabled={busy} onClick={() => void act(api.mergeCodeBatch(b.id, u.conversation_id))}>Merge</Button>}
                        <Button size="small" appearance="subtle" disabled={busy} onClick={() => void act(api.discardCodeBatch(b.id, u.conversation_id))}>Throw away</Button>
                      </div>
                    )}
                  </li>
                );
              })}
            </ul>
            {(open.length > 0 || merged < b.units.length) && (
              <footer>
                {ready.length > 1 && <Button appearance="primary" disabled={busy} onClick={() => void act(api.mergeCodeBatch(b.id))}>{busy ? 'Merging…' : `Merge all ${ready.length}`}</Button>}
                <Button appearance="subtle" disabled={busy} onClick={() => (sure === b.id || !open.length ? void act(api.discardCodeBatch(b.id)) : setSure(b.id))}>{sure === b.id ? 'Throw away what isn’t merged?' : open.length ? 'Stop the batch' : 'Clear'}</Button>
              </footer>
            )}
          </section>
        );
      })}
    </>
  );
}
