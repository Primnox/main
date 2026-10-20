import { useEffect, useRef, useState } from 'react';
import type { CSSProperties, PointerEvent as ReactPointerEvent } from 'react';
import { Spinner, makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, STUDY_MONO, studyVar as v } from '@primnox/ui';
import type { LessonBranch, LessonCanvasObject, LessonDepth, LessonSummary } from '../../../lib/crs';

/* The cards on the lesson canvas, drawn as the design board draws them:
 * lesson path, source excerpt, branch, related concepts, sticky note, and the
 * start-a-lesson card the board's Home screen would otherwise hold. */

const useStyles = makeStyles({
  card: {
    backgroundColor: v('card'),
    border: `1px solid ${v('cardBorder')}`,
    borderRadius: '14px',
    boxShadow: v('cardShadow'),
    padding: '16px',
    boxSizing: 'border-box',
    fontFamily: STUDY_FONT,
    color: v('text'),
  },
  lbl: { fontSize: '11px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('text3'), fontWeight: 600 },
  headRow: { display: 'flex', alignItems: 'center', justifyContent: 'space-between' },
  pathTitle: { marginTop: '4px', fontSize: '15px', fontWeight: 600 },
  pathList: {
    marginTop: '14px',
    display: 'flex',
    flexDirection: 'column',
    rowGap: '2px',
    fontSize: '13px',
    maxHeight: '360px',
    overflowY: 'auto',
    marginRight: '-8px',
    paddingRight: '8px',
  },
  pathRow: {
    display: 'flex',
    columnGap: '10px',
    alignItems: 'center',
    padding: '7px 8px',
    borderRadius: '8px',
    border: 0,
    width: '100%',
    textAlign: 'left',
    backgroundColor: 'transparent',
    color: v('text2'),
    fontFamily: STUDY_FONT,
    fontSize: '13px',
    cursor: 'pointer',
    ':hover': { backgroundColor: v('raised') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '-2px' },
  },
  pathDone: { color: v('text3') },
  pathNow: { backgroundColor: v('brandSoft'), color: v('text'), fontWeight: 600, ':hover': { backgroundColor: v('brandSoft') } },
  pathText: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  dotDone: {
    width: '18px', height: '18px', flex: 'none', borderRadius: '50%', display: 'grid', placeItems: 'center',
    fontSize: '11px', backgroundColor: v('checkBg'), color: v('checkInk'),
  },
  dotNow: { width: '18px', height: '18px', flex: 'none', borderRadius: '50%', border: `2px solid ${v('brand')}`, boxSizing: 'border-box' },
  dotTodo: { width: '18px', height: '18px', flex: 'none', borderRadius: '50%', border: `1.5px solid ${v('nodeLine')}`, boxSizing: 'border-box' },
  dotFailed: { width: '18px', height: '18px', flex: 'none', borderRadius: '50%', border: `1.5px solid ${v('alert')}`, boxSizing: 'border-box' },
  dotCheck: { width: '18px', height: '18px', flex: 'none', borderRadius: '5px', border: `1.5px solid ${v('amber')}`, boxSizing: 'border-box' },
  count: { marginLeft: 'auto', fontFamily: STUDY_MONO, fontWeight: 500, fontSize: '11px', color: v('brandText'), flex: 'none' },
  iconbtn: {
    width: '28px', height: '28px', borderRadius: '8px', border: 0, backgroundColor: 'transparent', color: v('text3'),
    display: 'grid', placeItems: 'center', cursor: 'pointer', flex: 'none',
    ':hover': { backgroundColor: v('raised'), color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  textBtn: {
    border: 0, backgroundColor: 'transparent', color: v('text3'), fontFamily: STUDY_FONT, fontSize: '12px', cursor: 'pointer',
    padding: '4px 6px', borderRadius: '6px',
    ':hover': { color: v('text'), backgroundColor: v('raised') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  danger: { color: v('alert'), ':hover': { color: v('alert') } },
  pathFoot: { marginTop: '10px', paddingTop: '8px', borderTop: `1px solid ${v('rule')}`, display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: '12px', color: v('text3') },
  // ── source excerpt (paper) ──
  paper: {
    padding: '18px',
    borderRadius: '6px',
    backgroundColor: v('paper'),
    color: v('paperInk'),
    boxShadow: '0 18px 40px rgba(0,0,0,.5)',
    transform: 'rotate(-1deg)',
  },
  paperMeta: { display: 'flex', justifyContent: 'space-between', fontFamily: 'Geist, sans-serif', fontWeight: 600, fontSize: '10px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('paperMeta') },
  paperTitle: { marginTop: '8px', font: "600 15px/20px Charter, 'Iowan Old Style', Georgia, serif" },
  paperText: { margin: '8px 0 0', font: "13px/20px Charter, 'Iowan Old Style', Georgia, serif" },
  paperMark: { backgroundColor: v('paperMark'), boxShadow: `inset 0 -2px ${v('paperMarkLine')}` },
  // ── branch ──
  branchHead: { display: 'flex', alignItems: 'center', columnGap: '8px' },
  branchLbl: { color: v('brandText') },
  from: { fontSize: '12px', color: v('text3') },
  bubble: { marginTop: '10px', padding: '10px 12px', borderRadius: '12px 12px 4px 12px', backgroundColor: v('brandSoft'), fontSize: '13px', lineHeight: '19px' },
  answer: { margin: '12px 0 0', fontSize: '13px', lineHeight: '20px', color: v('text2'), whiteSpace: 'pre-wrap' },
  chips: { marginTop: '12px', display: 'flex', gap: '6px', flexWrap: 'wrap' },
  chip: {
    display: 'inline-flex', alignItems: 'center', columnGap: '6px', height: '24px', padding: '0 10px', borderRadius: '12px',
    fontSize: '12px', backgroundColor: v('chip'), color: v('text2'), whiteSpace: 'nowrap', border: 0, fontFamily: STUDY_FONT,
  },
  chipBtn: { cursor: 'pointer', ':hover': { color: v('text') }, ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' } },
  chipBrand: { backgroundColor: v('brandChip'), color: v('brandText') },
  chipAmber: { color: v('amber') },
  num: {
    width: '18px', height: '18px', borderRadius: '50%', display: 'grid', placeItems: 'center', fontSize: '11px', fontWeight: 600,
    backgroundColor: v('brand'), color: v('onBrand'), flex: 'none',
  },
  removeBtn: { marginLeft: 'auto' },
  // ── concepts ──
  conceptList: { marginTop: '10px', display: 'flex', flexDirection: 'column', rowGap: '8px', fontSize: '13px' },
  conceptRow: { display: 'flex', alignItems: 'center', columnGap: '10px' },
  conceptState: { marginLeft: 'auto', color: v('text3'), fontSize: '12px' },
  cDone: { width: '10px', height: '10px', borderRadius: '50%', backgroundColor: v('brand'), flex: 'none' },
  cNow: { width: '10px', height: '10px', borderRadius: '50%', border: `2px solid ${v('brand')}`, boxSizing: 'border-box', flex: 'none' },
  cNext: { width: '10px', height: '10px', borderRadius: '50%', backgroundColor: v('nodeLine'), flex: 'none' },
  // ── sticky note ──
  sticky: {
    position: 'absolute',
    width: '150px',
    minHeight: '72px',
    padding: '14px',
    boxSizing: 'border-box',
    backgroundColor: v('sticky'),
    color: v('stickyInk'),
    borderRadius: '4px',
    boxShadow: '0 14px 30px rgba(0,0,0,.45)',
    cursor: 'grab',
    touchAction: 'none',
  },
  stickyConnect: { outline: `2px dashed ${v('brand')}`, outlineOffset: '3px', cursor: 'crosshair' },
  stickyText: {
    display: 'block',
    width: '100%',
    border: 0,
    resize: 'none',
    backgroundColor: 'transparent',
    color: 'inherit',
    font: "500 14px/20px 'Segoe Print', 'Bradley Hand', 'Comic Neue', cursive",
    padding: 0,
    overflow: 'hidden',
    outlineStyle: 'none',
    cursor: 'text',
    '::placeholder': { color: 'rgba(42,36,16,.55)' },
  },
  stickyDelete: {
    position: 'absolute', top: '2px', right: '2px', width: '22px', height: '22px', borderRadius: '6px', border: 0,
    backgroundColor: 'transparent', color: 'rgba(42,36,16,.6)', cursor: 'pointer', display: 'grid', placeItems: 'center',
    ':hover': { backgroundColor: 'rgba(42,36,16,.08)', color: v('stickyInk') },
    ':focus-visible': { outline: `2px solid ${v('stickyInk')}` },
  },
  // ── start a lesson ──
  startTitle: { fontWeight: 600, fontSize: '14px' },
  startNote: { marginTop: '4px', fontSize: '13px', color: v('text2') },
  startForm: { marginTop: '12px', display: 'flex', alignItems: 'center', columnGap: '8px' },
  input: {
    flex: 1, minWidth: 0, height: '40px', borderRadius: '10px', border: `1px solid ${v('line')}`, backgroundColor: v('input'),
    color: v('text'), fontFamily: STUDY_FONT, fontSize: '14px', padding: '0 12px', boxSizing: 'border-box',
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
    '::placeholder': { color: v('text3') },
  },
  primary: {
    height: '40px', padding: '0 16px', borderRadius: '10px', border: 0, backgroundColor: v('brand'), color: v('onBrand'),
    fontFamily: STUDY_FONT, fontSize: '14px', fontWeight: 600, cursor: 'pointer', flex: 'none',
    ':disabled': { opacity: 0.5, cursor: 'default' },
    ':focus-visible': { outline: `2px solid ${v('text')}`, outlineOffset: '2px' },
  },
  segs: { marginTop: '12px', display: 'flex', alignItems: 'center', columnGap: '4px' },
  seg: {
    height: '32px', padding: '0 12px', border: 0, borderRadius: '8px', backgroundColor: 'transparent', color: v('text2'),
    fontSize: '13px', fontWeight: 500, fontFamily: STUDY_FONT, cursor: 'pointer',
    ':hover': { backgroundColor: v('raised') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  segOn: { backgroundColor: v('brand'), color: v('onBrand'), fontWeight: 600, ':hover': { backgroundColor: v('brand') } },
  quickLbl: { marginTop: '16px' },
  quick: { marginTop: '8px', display: 'flex', flexWrap: 'wrap', gap: '6px' },
  status: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', rowGap: '10px', fontSize: '13px', color: v('text2') },
  statusTitle: { fontWeight: 600, fontSize: '14px', color: v('text') },
  error: { marginTop: '8px', fontSize: '12px', color: v('alert') },
});

/* ── lesson path ─────────────────────────────────────────────────────────── */
export function LessonPathCard({
  lessons, currentId, step, beats, predictions, onOpen, onNew, onDelete, onCheckpoint,
}: {
  lessons: LessonSummary[];
  currentId: string | null;
  step: number;
  beats: number;
  predictions: { total: number; answered: number };
  onOpen: (id: string) => void;
  onNew: () => void;
  onDelete: () => void;
  onCheckpoint: () => void;
}) {
  const s = useStyles();
  const [confirm, setConfirm] = useState(false);
  useEffect(() => setConfirm(false), [currentId]);
  const done = (l: LessonSummary) => l.beats > 0 && l.current_step >= l.beats - 1 && l.status !== 'generating';
  return (
    <section className={s.card} aria-label="Lesson path">
      <div className={s.headRow}>
        <div className={s.lbl}>Lesson path</div>
        <button type="button" className={s.iconbtn} aria-label="New lesson" onClick={onNew}>
          <svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true"><path d="M8 3v10M3 8h10" /></svg>
        </button>
      </div>
      <div className={s.pathTitle}>Your lessons</div>
      <div className={s.pathList} data-canvas-scroll="">
        {lessons.map((l) => {
          const now = l.id === currentId;
          return (
            <button
              key={l.id}
              type="button"
              className={mergeClasses(s.pathRow, now ? s.pathNow : done(l) && s.pathDone)}
              aria-current={now ? 'page' : undefined}
              onClick={() => onOpen(l.id)}
            >
              {l.status === 'generating' ? <Spinner size="extra-tiny" aria-label="Being written" />
                : l.status === 'failed' ? <span className={s.dotFailed} aria-hidden="true" />
                  : now ? <span className={s.dotNow} aria-hidden="true" />
                    : done(l) ? <span className={s.dotDone} aria-hidden="true">✓</span>
                      : <span className={s.dotTodo} aria-hidden="true" />}
              <span className={s.pathText}>{l.title}</span>
              {now && beats > 0 && <span className={s.count}>{Math.min(step + 1, beats)}/{beats}</span>}
            </button>
          );
        })}
        {currentId && predictions.total > 0 && (
          <button type="button" className={s.pathRow} onClick={onCheckpoint}>
            <span className={s.dotCheck} aria-hidden="true" />
            <span className={s.pathText}>Checkpoint · {predictions.total} question{predictions.total === 1 ? '' : 's'}</span>
            <span className={s.count}>{predictions.answered}/{predictions.total}</span>
          </button>
        )}
      </div>
      {currentId && (
        <div className={s.pathFoot}>
          {confirm ? (
            <>
              <span>Delete this lesson?</span>
              <span>
                <button type="button" className={mergeClasses(s.textBtn, s.danger)} onClick={onDelete}>Delete</button>
                <button type="button" className={s.textBtn} onClick={() => setConfirm(false)}>Cancel</button>
              </span>
            </>
          ) : (
            <button type="button" className={s.textBtn} onClick={() => setConfirm(true)}>Delete lesson</button>
          )}
        </div>
      )}
    </section>
  );
}

/* ── source excerpt ──────────────────────────────────────────────────────── */
export function SourceExcerpt({ quote, page, label }: { quote: string; page: number; label: string }) {
  const s = useStyles();
  return (
    <article className={s.paper} aria-label="Source excerpt">
      <div className={s.paperMeta}><span>{label}</span><span>p.{page}</span></div>
      <p className={s.paperText}><span className={s.paperMark}>{quote}</span></p>
    </article>
  );
}

/* ── branch ──────────────────────────────────────────────────────────────── */
export function BranchCard({
  branch, number, fromLabel, refLabels, onRemove, onSelectRef,
}: {
  branch: LessonBranch;
  /* Shown only when a step has several answers, to match their pins. */
  number: number | null;
  fromLabel: string | null;
  refLabels: { id: string; label: string }[];
  onRemove: () => void;
  onSelectRef: (id: string) => void;
}) {
  const s = useStyles();
  return (
    <section className={s.card} aria-label={number ? `Branch ${number}` : 'Branch'} data-branch={branch.id}>
      <div className={s.branchHead}>
        {number && <span className={s.num} aria-hidden="true">{number}</span>}
        <span className={mergeClasses(s.lbl, s.branchLbl)}>Branch</span>
        {fromLabel && <span className={s.from}>from {fromLabel.toLowerCase()}</span>}
        <button type="button" className={mergeClasses(s.iconbtn, s.removeBtn)} aria-label={`Remove the answer to “${branch.question}”`} onClick={onRemove}>
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M2.5 2.5l7 7M9.5 2.5l-7 7" /></svg>
        </button>
      </div>
      <div className={s.bubble}>{branch.question}</div>
      <p className={s.answer} aria-live="polite">{branch.answer}</p>
      {(refLabels.length > 0 || !branch.checked) && (
        <div className={s.chips}>
          {refLabels.map((r) => (
            <button key={r.id} type="button" className={mergeClasses(s.chip, s.chipBrand, s.chipBtn)} onClick={() => onSelectRef(r.id)}>
              {r.label}
            </button>
          ))}
          {!branch.checked && <span className={mergeClasses(s.chip, s.chipAmber)}>Facts only: the model’s answer didn’t pass the checks</span>}
        </div>
      )}
    </section>
  );
}

export function OutsideCard({ branches, onRemove }: { branches: LessonBranch[]; onRemove: (id: string) => void }) {
  const s = useStyles();
  const [open, setOpen] = useState(false);
  return (
    <section className={s.card} aria-label="Outside this lesson">
      <div className={s.headRow}>
        <span className={s.lbl}>Outside this lesson</span>
        <button type="button" className={s.textBtn} aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? 'Hide' : `Show ${branches.length}`}
        </button>
      </div>
      {open && branches.map((b) => (
        <div key={b.id}>
          <div className={s.bubble}>{b.question}</div>
          <p className={s.answer}>{b.answer}</p>
          <button type="button" className={s.textBtn} onClick={() => onRemove(b.id)}>Remove</button>
        </div>
      ))}
    </section>
  );
}

/* ── related concepts ────────────────────────────────────────────────────── */
export interface ConceptLine { name: string; state: 'done' | 'now' | 'next'; note: string }

export function ConceptsCard({ buildsOn, leadsTo }: { buildsOn: ConceptLine[]; leadsTo: ConceptLine[] }) {
  const s = useStyles();
  const dot = (c: ConceptLine) => <span className={c.state === 'done' ? s.cDone : c.state === 'now' ? s.cNow : s.cNext} aria-hidden="true" />;
  return (
    <section className={s.card} aria-label="Related concepts">
      <div className={s.lbl}>Builds on</div>
      <div className={s.conceptList}>
        {buildsOn.map((c) => (
          <div key={c.name} className={s.conceptRow}>{dot(c)}{c.name}<span className={s.conceptState}>{c.note}</span></div>
        ))}
      </div>
      {leadsTo.length > 0 && (
        <>
          <div className={s.lbl} style={{ marginTop: 16 }}>Leads to</div>
          <div className={s.conceptList}>
            {leadsTo.map((c) => (
              <div key={c.name} className={s.conceptRow}>{dot(c)}{c.name}<span className={s.conceptState}>{c.note}</span></div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

/* ── sticky note ─────────────────────────────────────────────────────────── */
const NOTE_SAVE_MS = 600;
const NOTE_DRAG_SLOP = 4;

export function StickyNote({
  note, getZoom, connectMode, onSave, onDelete, onPick,
}: {
  note: LessonCanvasObject;
  /* The canvas zoom at the moment of a drag, to turn screen pixels into canvas units. */
  getZoom: () => number;
  connectMode: boolean;
  onSave: (next: LessonCanvasObject) => void;
  onDelete: () => void;
  /* In connect mode, a click picks the note as a connector's start. */
  onPick: () => void;
}) {
  const s = useStyles();
  const [text, setText] = useState(note.data.text ?? '');
  const [pos, setPos] = useState({ x: note.x, y: note.y });
  const area = useRef<HTMLTextAreaElement>(null);
  const timer = useRef<number | null>(null);
  const drag = useRef<{ x: number; y: number; ox: number; oy: number; moved: boolean; id: number } | null>(null);

  useEffect(() => { setPos({ x: note.x, y: note.y }); }, [note.x, note.y]);
  // Grow with the text, as paper would.
  useEffect(() => {
    const el = area.current;
    if (el) { el.style.height = 'auto'; el.style.height = `${el.scrollHeight}px`; }
  }, [text]);

  const changeText = (value: string) => {
    setText(value);
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => onSave({ ...note, x: pos.x, y: pos.y, data: { ...note.data, text: value } }), NOTE_SAVE_MS);
  };

  const down = (e: ReactPointerEvent) => {
    if ((e.target as HTMLElement).closest('button')) return;
    if (connectMode) { e.preventDefault(); onPick(); return; }
    drag.current = { x: e.clientX, y: e.clientY, ox: pos.x, oy: pos.y, moved: false, id: e.pointerId };
  };
  const move = (e: ReactPointerEvent) => {
    const d = drag.current;
    if (!d || d.id !== e.pointerId) return;
    const zoom = getZoom();
    const dx = (e.clientX - d.x) / zoom;
    const dy = (e.clientY - d.y) / zoom;
    if (!d.moved && Math.hypot(dx, dy) * zoom < NOTE_DRAG_SLOP) return;
    if (!d.moved) { d.moved = true; (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId); area.current?.blur(); }
    setPos({ x: d.ox + dx, y: d.oy + dy });
  };
  const up = (e: ReactPointerEvent) => {
    const d = drag.current;
    drag.current = null;
    if (d?.moved) {
      e.preventDefault();
      onSave({ ...note, x: pos.x, y: pos.y, data: { ...note.data, text } });
    }
  };

  const style: CSSProperties = { left: pos.x, top: pos.y, transform: 'rotate(2.5deg)' };
  return (
    <aside
      className={mergeClasses(s.sticky, connectMode && s.stickyConnect)}
      style={style}
      aria-label="Your note"
      data-canvas-item="note"
      data-note={note.id}
      onPointerDown={down}
      onPointerMove={move}
      onPointerUp={up}
      onPointerCancel={up}
    >
      <textarea
        ref={area}
        className={s.stickyText}
        value={text}
        rows={2}
        maxLength={500}
        placeholder="Write a note…"
        aria-label="Note text"
        onChange={(e) => changeText(e.target.value)}
      />
      <button type="button" className={s.stickyDelete} aria-label="Delete note" onClick={onDelete}>
        <svg width="10" height="10" viewBox="0 0 12 12" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true"><path d="M2.5 2.5l7 7M9.5 2.5l-7 7" /></svg>
      </button>
    </aside>
  );
}

/* ── starting a lesson ───────────────────────────────────────────────────── */
export function StartLessonCard({
  builtIn, busy, error, onStart, onCancel,
}: {
  builtIn: { key: string; title: string }[];
  busy: boolean;
  error: string | null;
  onStart: (body: { topic: string; quick?: boolean; depth: LessonDepth }) => void;
  onCancel?: () => void;
}) {
  const s = useStyles();
  const [topic, setTopic] = useState('');
  const [depth, setDepth] = useState<LessonDepth>('beginner');
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => { input.current?.focus(); }, []);
  return (
    <section className={s.card} aria-label="Start a lesson">
      <div className={s.headRow}>
        <div className={s.startTitle}>Start a lesson</div>
        {onCancel && <button type="button" className={s.textBtn} onClick={onCancel}>Cancel</button>}
      </div>
      <div className={s.startNote}>Your local model plans it; Primnox computes every step of the drawing, so each one is right.</div>
      <form className={s.startForm} onSubmit={(e) => { e.preventDefault(); if (topic.trim()) onStart({ topic, depth }); }}>
        <input
          ref={input}
          className={s.input}
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="What do you want to learn? AVL rotations, binary search…"
          aria-label="What do you want to learn?"
          maxLength={300}
          disabled={busy}
        />
        <button type="submit" className={s.primary} disabled={busy || !topic.trim()}>{busy ? 'Starting…' : 'Start'}</button>
      </form>
      <div className={s.segs} role="radiogroup" aria-label="Depth">
        {(['beginner', 'detailed'] as const).map((d) => (
          <button key={d} type="button" role="radio" aria-checked={depth === d} className={mergeClasses(s.seg, depth === d && s.segOn)} onClick={() => setDepth(d)}>
            {d === 'beginner' ? 'Beginner' : 'Detailed'}
          </button>
        ))}
      </div>
      {error && <div className={s.error} role="alert">{error}</div>}
      {builtIn.length > 0 && (
        <>
          <div className={mergeClasses(s.lbl, s.quickLbl)}>Or open a built-in lesson now</div>
          <div className={s.quick}>
            {builtIn.map((b) => (
              <button key={b.key} type="button" className={mergeClasses(s.chip, s.chipBtn)} disabled={busy} onClick={() => onStart({ topic: b.title, quick: true, depth })}>
                {b.title}
              </button>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

export function StatusCard({ title, body, busy, action }: { title: string; body: string; busy?: boolean; action?: { label: string; run: () => void } }) {
  const s = useStyles();
  return (
    <section className={s.card} aria-label={title} role={busy ? 'status' : undefined}>
      <div className={s.status}>
        {busy && <Spinner size="small" />}
        <span className={s.statusTitle}>{title}</span>
        <span>{body}</span>
        {action && <button type="button" className={s.primary} onClick={action.run}>{action.label}</button>}
      </div>
    </section>
  );
}
