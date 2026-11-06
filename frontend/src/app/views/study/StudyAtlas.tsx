import { useCallback, useEffect, useMemo, useState } from 'react';
import type { CSSProperties } from 'react';
import { Spinner, makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, studyVar as v } from '@primnox/ui';
import type { AtlasConcept, AtlasDocument, ConceptState, CourseAtlas, StudyCourse } from '../../../lib/crs';

/* The Atlas: a course's concepts as the design board's "Course atlas" draws
 * them, coloured by how well the learner has shown they know each one.
 *
 * Everything on it is computed by the backend (study/concepts.py): which
 * concepts the course has, which needs which, where each sits on the map, and
 * its state. This screen draws it and lets you pick a concept to see what it
 * is, the answers behind its state, and where your lessons and material
 * cover it. */

const DISPLAY = "'Segoe UI Variable Display', 'Segoe UI', Geist, sans-serif";
const POLL_MS = 2500;
const NODE_MIN = 24;
const NODE_MAX = 34;
const NODE_PICKED = 44;

export const STATE_LABEL: Record<ConceptState, string> = {
  mastered: 'Mastered', learning: 'Learning', shaky: 'Shaky', gap: 'Gap found', not_started: 'Not started',
};

/* A concept's look per state, from the board: filled when mastered, a ring
   of the state's colour otherwise, grey when not started. */
export function stateLook(state: ConceptState): { fill: string; ring: string; ringW: number } {
  switch (state) {
    case 'mastered': return { fill: v('brand'), ring: 'transparent', ringW: 0 };
    case 'learning': return { fill: v('learnFill'), ring: v('brand'), ringW: 3 };
    case 'shaky': return { fill: v('amberSoft'), ring: v('amber'), ringW: 3 };
    case 'gap': return { fill: v('alertSoft'), ring: v('alert'), ringW: 3 };
    default: return { fill: v('track'), ring: v('nodeLine'), ringW: 2 };
  }
}

export const stateDot = (state: ConceptState) =>
  state === 'mastered' || state === 'learning' ? v('brand') : state === 'shaky' ? v('amber') : state === 'gap' ? v('alert') : v('nodeLine');

type Mode = 'mastery' | 'path' | 'sources';

const useStyles = makeStyles({
  root: {
    flex: 1, minWidth: 0, minHeight: 0, height: '100%', display: 'flex', flexDirection: 'column',
    backgroundColor: v('page'), color: v('text'), fontFamily: STUDY_FONT, lineHeight: 'normal',
    borderTopLeftRadius: '16px', overflow: 'hidden',
  },
  header: {
    height: '64px', flex: 'none', display: 'flex', alignItems: 'center', columnGap: '12px', padding: '0 28px',
    borderBottom: `1px solid ${v('headRule')}`, flexWrap: 'wrap', boxSizing: 'border-box',
  },
  kicker: { fontSize: '12px', color: v('text3') },
  title: { fontSize: '16px', fontWeight: 600 },
  tabs: { display: 'flex', columnGap: '2px' },
  tab: {
    height: '34px', padding: '0 14px', border: 0, borderRadius: '8px', backgroundColor: 'transparent', color: v('text2'),
    fontSize: '13px', fontWeight: 500, fontFamily: STUDY_FONT, cursor: 'pointer',
    ':hover': { color: v('text') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '1px' },
  },
  tabOn: { backgroundColor: v('brandSoft'), color: v('text'), fontWeight: 600, cursor: 'default' },
  seg: { display: 'flex', columnGap: '2px', padding: '3px', borderRadius: '10px', backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}` },
  segBtn: { height: '28px' },
  segOn: { backgroundColor: v('toolOn'), color: v('text') },
  main: { flex: 1, minHeight: 0, display: 'flex', flexWrap: 'wrap', backgroundColor: v('canvas'), overflowY: 'auto' },
  mapArea: {
    flex: '999 1 720px', minWidth: 0, minHeight: '560px', position: 'relative', overflow: 'hidden',
    backgroundImage: `radial-gradient(circle at 30% 40%, ${v('mapGlow')}, transparent 40%), radial-gradient(${v('mapDot')} 1px, transparent 1px)`,
    backgroundSize: 'auto, 24px 24px',
  },
  scroller: { position: 'absolute', inset: 0, overflow: 'auto', display: 'flex' },
  map: { position: 'relative', flex: 'none', margin: 'auto' },
  svg: { position: 'absolute', left: 0, top: 0, pointerEvents: 'none', overflow: 'visible' },
  zoneLabel: { position: 'absolute', fontSize: '11px', letterSpacing: '.1em', color: v('zoneText'), textTransform: 'uppercase', whiteSpace: 'nowrap' },
  node: {
    position: 'absolute', transform: 'translate(-50%, -50%)', display: 'flex', flexDirection: 'column', alignItems: 'center', rowGap: '6px',
    backgroundColor: 'transparent', border: 0, color: v('text'), fontFamily: STUDY_FONT, cursor: 'pointer', padding: 0,
    ':focus-visible': { outline: 'none' },
    ':focus-visible > span': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
  },
  dot: { display: 'block', borderRadius: '50%', boxSizing: 'border-box', transitionProperty: 'width, height, box-shadow', transitionDuration: '160ms' },
  nodeLabel: { fontSize: '12px', fontWeight: 500, whiteSpace: 'nowrap', padding: '2px 6px', borderRadius: '6px', backgroundColor: v('labelBg') },
  badge: {
    position: 'absolute', top: '-8px', right: '-10px', minWidth: '18px', height: '18px', borderRadius: '9px', padding: '0 4px',
    boxSizing: 'border-box', backgroundColor: v('brand'), color: v('onBrand'), fontSize: '11px', fontWeight: 700,
    display: 'grid', placeItems: 'center',
  },
  legend: {
    position: 'absolute', left: '24px', bottom: '24px', padding: '14px 16px', display: 'flex', columnGap: '16px', rowGap: '8px',
    flexWrap: 'wrap', fontSize: '12px', color: v('text2'), backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}`,
    borderRadius: '16px', maxWidth: 'calc(100% - 48px)', boxSizing: 'border-box',
  },
  key: { display: 'flex', alignItems: 'center', columnGap: '6px' },
  keyDot: { width: '10px', height: '10px', borderRadius: '50%', boxSizing: 'border-box', flex: 'none' },
  status: {
    position: 'absolute', left: '24px', top: '20px', right: '24px', display: 'flex', alignItems: 'center', columnGap: '12px', rowGap: '8px',
    flexWrap: 'wrap', width: 'fit-content', maxWidth: 'calc(100% - 48px)', padding: '10px 14px', borderRadius: '12px', fontSize: '13px',
    color: v('text2'), backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}`, boxSizing: 'border-box', zIndex: 1,
  },
  statusWarn: { color: v('alertText'), backgroundColor: v('alertSoft'), border: `1px solid ${v('alertSoft')}` },
  empty: {
    position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', padding: '24px',
  },
  emptyCard: {
    maxWidth: '440px', padding: '24px', borderRadius: '16px', backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}`,
    fontSize: '14px', lineHeight: '21px', color: v('text2'), display: 'flex', flexDirection: 'column', rowGap: '14px',
  },
  emptyTitle: { font: `600 18px/24px ${DISPLAY}`, color: v('text') },
  // ── the panel ──
  aside: {
    flex: '1 1 360px', maxWidth: '400px', minWidth: 0, backgroundColor: v('panel'), padding: '28px', boxSizing: 'border-box',
    display: 'flex', flexDirection: 'column', rowGap: '20px',
  },
  chipRow: { display: 'flex', columnGap: '8px', alignItems: 'center', flexWrap: 'wrap', rowGap: '6px' },
  chip: {
    display: 'inline-flex', alignItems: 'center', columnGap: '6px', height: '24px', padding: '0 10px', borderRadius: '12px',
    fontSize: '12px', whiteSpace: 'nowrap', backgroundColor: v('chip'), color: v('text2'),
  },
  chipMeta: { fontSize: '12px', color: v('text3') },
  h2: { margin: '12px 0 0', font: `600 28px/34px ${DISPLAY}`, overflowWrap: 'anywhere' },
  about: { margin: '8px 0 0', fontSize: '14px', lineHeight: '22px', color: v('text2') },
  aboutFrom: { marginTop: '6px', fontSize: '12px', color: v('text3') },
  card: { padding: '16px', borderRadius: '16px', backgroundColor: v('homeCard'), border: `1px solid ${v('homeBorder')}` },
  lbl: { fontSize: '11px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('text3'), fontWeight: 600 },
  cells: { marginTop: '12px', display: 'flex', columnGap: '6px' },
  cell: { flex: 1, height: '32px', borderRadius: '6px', boxSizing: 'border-box', maxWidth: '64px' },
  cellRight: { backgroundColor: v('brand') },
  cellWrong: { backgroundColor: v('missCell'), border: `1.5px solid ${v('alert')}` },
  evidenceText: { marginTop: '10px', fontSize: '13px', lineHeight: '19px', color: v('text2') },
  list: { marginTop: '10px', display: 'flex', flexDirection: 'column', rowGap: '8px', fontSize: '14px' },
  listRow: { display: 'flex', alignItems: 'center', columnGap: '10px', minWidth: 0 },
  listBtn: {
    display: 'flex', alignItems: 'center', columnGap: '10px', minWidth: 0, width: '100%', padding: '2px 0', border: 0,
    backgroundColor: 'transparent', color: v('text'), fontFamily: STUDY_FONT, fontSize: '14px', textAlign: 'left', cursor: 'pointer',
    ':hover': { color: v('brandText2') },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px', borderRadius: '4px' },
  },
  listDot: { width: '10px', height: '10px', borderRadius: '50%', flex: 'none' },
  listName: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  listMeta: { marginLeft: 'auto', fontSize: '12px', color: v('text3'), flex: 'none' },
  chips: { marginTop: '10px', display: 'flex', columnGap: '6px', rowGap: '6px', flexWrap: 'wrap' },
  sourceChip: { backgroundColor: v('brandChip'), color: v('brandText'), maxWidth: '100%', overflow: 'hidden', textOverflow: 'ellipsis' },
  actions: { marginTop: 'auto', display: 'flex', columnGap: '10px', rowGap: '10px', flexWrap: 'wrap' },
  btn: {
    display: 'inline-flex', alignItems: 'center', columnGap: '8px', height: '40px', padding: '0 16px', borderRadius: '10px',
    border: `1px solid ${v('line')}`, backgroundColor: v('raised'), color: v('text'), fontSize: '14px', fontWeight: 600,
    fontFamily: STUDY_FONT, cursor: 'pointer', boxSizing: 'border-box',
    ':hover': { border: `1px solid ${v('nodeLine')}` },
    ':focus-visible': { outline: `2px solid ${v('brand')}`, outlineOffset: '2px' },
    ':disabled': { opacity: 0.6, cursor: 'default' },
  },
  primary: { backgroundColor: v('brand'), border: `1px solid ${v('brand')}`, color: v('onBrand'), ':hover': { border: `1px solid ${v('brand')}`, opacity: 0.92 } },
  small: { height: '32px', padding: '0 12px', fontSize: '13px' },
  hint: { fontSize: '14px', lineHeight: '21px', color: v('text3') },
});

/* "Chapter 6" or "CH 4 · Trees", as the map's zones and the panel name it. */
export function groupLabel(g: { number: number | null; label: string } | undefined, short = false): string {
  if (!g) return '';
  if (g.number === null || g.label.includes(String(g.number))) return g.label;
  return short ? `Ch ${g.number} · ${g.label}` : `${g.number} · ${g.label}`;
}

const pageRuns = (unit: string, ranges: [number, number][]) => {
  const short = unit === 'slide' ? 'slide' : unit === 'part' ? 'part' : 'p.';
  const runs = ranges.slice(0, 3).map(([a, b]) => (a === b ? `${a}` : `${a}–${b}`)).join(', ');
  const more = ranges.length > 3 ? ` +${ranges.length - 3}` : '';
  return short === 'p.' ? `p.${runs}${more}` : `${short}s ${runs}${more}`;
};

const stem = (name: string) => (name.includes('.') ? name.slice(0, name.lastIndexOf('.')) : name);

/* The prerequisites back from a concept, one per step: each time the one
   nearest it on the map (the highest rank), so the line reads as a path. */
export function pathTo(key: string, byKey: Map<string, AtlasConcept>): string[] {
  const path = [key];
  const seen = new Set(path);
  let at = byKey.get(key);
  while (at) {
    const prev = at.needs
      .map((k) => byKey.get(k))
      .filter((c): c is AtlasConcept => !!c && !!c.pos && !seen.has(c.key))
      .sort((a, b) => (b.pos?.rank ?? 0) - (a.pos?.rank ?? 0) || a.key.localeCompare(b.key))[0];
    if (!prev) break;
    path.unshift(prev.key);
    seen.add(prev.key);
    at = prev;
  }
  return path;
}

/* What to learn next, in order: every concept not yet mastered, after the
   ones it needs. Within that, gaps and shaky ones first. */
export function studyOrder(concepts: AtlasConcept[]): string[] {
  const left = concepts.filter((c) => c.state !== 'mastered' && c.pos);
  const urgency: Record<ConceptState, number> = { gap: 0, shaky: 1, learning: 2, not_started: 3, mastered: 4 };
  const keys = new Set(left.map((c) => c.key));
  const out: string[] = [];
  const done = new Set<string>();
  while (out.length < left.length) {
    const ready = left
      .filter((c) => !done.has(c.key) && c.needs.every((k) => !keys.has(k) || done.has(k)))
      .sort((a, b) => urgency[a.state] - urgency[b.state] || (a.pos?.rank ?? 0) - (b.pos?.rank ?? 0) || a.key.localeCompare(b.key));
    const next = ready[0] ?? left.find((c) => !done.has(c.key));
    if (!next) break;
    out.push(next.key);
    done.add(next.key);
  }
  return out;
}

function firstPick(concepts: AtlasConcept[]): string | null {
  const placed = concepts.filter((c) => c.pos);
  for (const s of ['gap', 'shaky', 'learning'] as ConceptState[]) {
    const c = placed.find((x) => x.state === s);
    if (c) return c.key;
  }
  return placed[0]?.key ?? null;
}

function nodeSize(c: AtlasConcept): number {
  const taught = c.lessons.some((l) => l.teaches) ? 4 : 0;
  const pages = c.sources.reduce((n, s) => n + s.ranges.reduce((m, [a, b]) => m + b - a + 1, 0), 0);
  return Math.min(NODE_MAX, NODE_MIN + taught + (pages >= 3 ? 2 : 0) + (c.answered >= 3 ? 4 : c.answered ? 2 : 0));
}

/* Where the material's read for concepts stands, in a line. */
function readingLine(docs: AtlasDocument[]): { text: string; busy: boolean; more: boolean; failed: string | null } | null {
  const busy = docs.filter((d) => d.state === 'running' || d.state === 'reading' || d.state === 'waiting');
  const failed = docs.find((d) => d.state === 'failed' && d.pages_read < d.pages);
  const paused = docs.filter((d) => d.state === 'paused' || (d.state === 'failed' && d.pages_read < d.pages));
  if (busy.length) {
    const d = busy[0];
    const unit = `${d.unit}s`;
    if (d.state !== 'running') return { text: `Reading ${d.name}…`, busy: true, more: false, failed: null };
    return {
      text: `Finding concepts in ${d.name}${d.pages_read ? `: ${unit} 1–${d.pages_read} of ${d.pages} read` : '…'}`,
      busy: true, more: false, failed: null,
    };
  }
  if (failed?.error) {
    return { text: `${failed.name}: ${failed.error}`, busy: false, more: true, failed: failed.error };
  }
  if (paused.length) {
    const d = paused[0];
    return { text: `Concepts found in ${d.unit}s 1–${d.pages_read} of ${d.pages} of ${d.name}.`, busy: false, more: true, failed: null };
  }
  return null;
}

export function StudyAtlas({ course, load, findMore, onToday, onLearn, onOpenLesson, onStartLesson }: {
  course: StudyCourse;
  load: () => Promise<CourseAtlas>;
  findMore: () => Promise<CourseAtlas>;
  onToday: () => void;
  onLearn: () => void;
  onOpenLesson: (id: string, step?: number) => void;
  onStartLesson: (topic: string) => void;
}) {
  const s = useStyles();
  const [atlas, setAtlas] = useState<CourseAtlas | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [picked, setPicked] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>('mastery');
  const [asking, setAsking] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const next = await load();
      setAtlas(next);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Couldn’t load the atlas.');
    }
  }, [load]);

  useEffect(() => { void refresh(); }, [refresh]);

  const reading = atlas ? readingLine(atlas.documents) : null;
  useEffect(() => {
    if (!reading?.busy) return;
    const timer = window.setInterval(() => { void refresh(); }, POLL_MS);
    return () => window.clearInterval(timer);
  }, [reading?.busy, refresh]);

  const byKey = useMemo(() => new Map((atlas?.concepts ?? []).map((c) => [c.key, c])), [atlas]);
  useEffect(() => {
    if (!atlas) return;
    if (!picked || !byKey.has(picked)) setPicked(firstPick(atlas.concepts));
  }, [atlas, byKey, picked]);

  const placed = useMemo(
    () => (atlas?.concepts ?? []).filter((c) => c.pos).sort((a, b) => (a.pos!.x - b.pos!.x) || (a.pos!.y - b.pos!.y)),
    [atlas],
  );
  const current = picked ? byKey.get(picked) ?? null : null;
  const path = useMemo(() => (current && mode !== 'path' ? pathTo(current.key, byKey) : []), [current, byKey, mode]);
  const order = useMemo(() => (mode === 'path' ? studyOrder(atlas?.concepts ?? []) : []), [mode, atlas]);
  const pathEdges = new Set(path.slice(1).map((k, i) => `${path[i]}>${k}`));

  const more = async () => {
    setAsking(true);
    try { setAtlas(await findMore()); } catch (e) { setError(e instanceof Error ? e.message : 'Couldn’t start reading.'); }
    finally { setAsking(false); }
  };

  const header = (
    <header className={s.header}>
      <div style={{ marginRight: 12 }}>
        <div className={s.kicker}>{course.code || course.name}</div>
        <div className={s.title}>Course atlas</div>
      </div>
      <nav aria-label="Course" className={s.tabs}>
        <button type="button" className={s.tab} onClick={onToday}>Today</button>
        <button type="button" className={mergeClasses(s.tab, s.tabOn)} aria-current="page">Atlas</button>
        <button type="button" className={s.tab} onClick={onLearn}>Learn</button>
      </nav>
      <div style={{ flex: 1 }} />
      <div className={s.seg} role="radiogroup" aria-label="Colour the map by">
        {([['mastery', 'Mastery'], ['path', course.exam_at ? 'Path to exam' : 'Study order'], ['sources', 'Sources']] as [Mode, string][]).map(([m, label]) => (
          <button key={m} type="button" role="radio" aria-checked={mode === m} className={mergeClasses(s.tab, s.segBtn, mode === m && s.segOn)}
            onClick={() => setMode(m)}>{label}</button>
        ))}
      </div>
    </header>
  );

  let mapBody;
  if (!atlas) {
    mapBody = (
      <div className={s.empty}>
        {error ? <div className={s.emptyCard} role="alert">{error}</div> : <Spinner size="small" label="Loading the atlas…" />}
      </div>
    );
  } else if (!placed.length) {
    const docsReading = atlas.documents.some((d) => ['running', 'reading', 'waiting', 'not_started'].includes(d.state));
    mapBody = (
      <div className={s.empty}>
        <div className={s.emptyCard}>
          <div className={s.emptyTitle}>{docsReading ? 'Mapping this course' : 'Nothing to map yet'}</div>
          <div>
            {docsReading
              ? 'Your local model is reading this course’s material for the concepts it teaches. They appear here as they’re found.'
              : atlas.lessons
                ? 'This course’s lessons don’t name any concepts yet. Add your textbook or slides and the concepts they teach appear here.'
                : 'Start a lesson in this course, or add your textbook or slides, and the concepts they teach appear here.'}
          </div>
          {!docsReading && (
            <div className={s.actions} style={{ marginTop: 0 }}>
              <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={onLearn}>Go to the course</button>
            </div>
          )}
        </div>
      </div>
    );
  } else {
    const zones = atlas.groups.filter((g) => g.zone);
    mapBody = (
      <div className={s.scroller}>
        <div className={s.map} style={{ width: atlas.size.w, height: atlas.size.h }}>
          <svg className={s.svg} width={atlas.size.w} height={atlas.size.h} aria-hidden="true">
            <g fill="none" stroke={v('zone')} strokeWidth="1.5" strokeDasharray="3 6">
              {zones.map((g) => <ellipse key={g.id} cx={g.zone!.cx} cy={g.zone!.cy} rx={g.zone!.rx} ry={g.zone!.ry} />)}
            </g>
            <g fill="none" strokeWidth="1.5">
              {atlas.edges.map((e) => {
                const a = byKey.get(e.from)?.pos;
                const b = byKey.get(e.to)?.pos;
                if (!a || !b) return null;
                const onPath = pathEdges.has(`${e.from}>${e.to}`);
                const lead = mode !== 'path' && current?.key === e.from;
                return (
                  <path key={`${e.from}>${e.to}`} d={`M${a.x} ${a.y} L${b.x} ${b.y}`} data-edge={`${e.from}>${e.to}`}
                    stroke={onPath ? v('brand') : lead ? v('brandLine') : v('edge')}
                    strokeWidth={onPath ? 2.5 : lead ? 2 : 1.5} strokeDasharray={lead && !onPath ? '6 6' : undefined} />
                );
              })}
            </g>
          </svg>
          {zones.map((g) => (
            <span key={g.id} aria-hidden="true" className={s.zoneLabel} style={{ left: g.zone!.label_x, top: g.zone!.label_y }}>
              {groupLabel(g, true)}
            </span>
          ))}
          {placed.map((c) => {
            const on = c.key === picked;
            const size = on ? NODE_PICKED : nodeSize(c);
            const inMaterial = c.sources.length > 0;
            const taught = c.lessons.some((l) => l.teaches);
            let look = stateLook(c.state);
            let dashed = c.state === 'not_started' && !inMaterial && !taught;
            if (mode === 'sources') {
              look = inMaterial ? stateLook('mastered') : taught ? stateLook('learning') : stateLook('not_started');
              dashed = !inMaterial && !taught;
            }
            const step = order.indexOf(c.key);
            const dim = mode === 'path' && step < 0;
            const halo = on ? `0 0 0 8px color-mix(in srgb, ${look.ring === 'transparent' ? look.fill : look.ring} 14%, transparent), 0 0 0 16px color-mix(in srgb, ${look.ring === 'transparent' ? look.fill : look.ring} 6%, transparent)` : undefined;
            const dotStyle: CSSProperties = {
              width: size, height: size, backgroundColor: dashed ? 'transparent' : look.fill,
              border: dashed ? `2px dashed ${v('brandLine')}` : look.ringW ? `${look.ringW}px solid ${look.ring}` : 0,
              boxShadow: halo,
            };
            const labelStyle: CSSProperties = on && c.state === 'gap' && mode === 'mastery'
              ? { backgroundColor: v('alert'), color: v('onAlert'), fontWeight: 700 }
              : on ? { backgroundColor: v('brandSoft'), color: v('text'), fontWeight: 700 }
                : c.state === 'not_started' ? { color: v('text2') } : {};
            return (
              <button key={c.key} type="button" className={s.node} data-concept={c.key}
                style={{ left: c.pos!.x, top: c.pos!.y, opacity: dim ? 0.45 : 1 }}
                aria-label={`${c.name}, ${STATE_LABEL[c.state].toLowerCase()}${on ? ', selected' : ''}`}
                aria-pressed={on} onClick={() => setPicked(c.key)}>
                <b className={s.dot} style={dotStyle} />
                {step >= 0 && <i className={s.badge} aria-hidden="true">{step + 1}</i>}
                <span className={s.nodeLabel} style={labelStyle}>{c.name}</span>
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  const legend = atlas && placed.length > 0 && (
    <div className={s.legend}>
      {mode === 'sources' ? (
        <>
          <span className={s.key}><i className={s.keyDot} style={{ backgroundColor: v('brand') }} />In your material</span>
          <span className={s.key}><i className={s.keyDot} style={{ border: `2px solid ${v('brand')}` }} />Only in lessons</span>
          <span className={s.key}><i className={s.keyDot} style={{ border: `2px dashed ${v('brandLine')}` }} />Neither yet</span>
        </>
      ) : (
        <>
          <span className={s.key}><i className={s.keyDot} style={{ backgroundColor: v('brand') }} />Mastered</span>
          <span className={s.key}><i className={s.keyDot} style={{ border: `2px solid ${v('brand')}` }} />Learning</span>
          <span className={s.key}><i className={s.keyDot} style={{ border: `2px solid ${v('amber')}` }} />Shaky</span>
          <span className={s.key}><i className={s.keyDot} style={{ border: `2px solid ${v('alert')}` }} />Gap found</span>
          <span className={s.key}><i className={s.keyDot} style={{ backgroundColor: v('nodeLine') }} />Not started</span>
          {mode === 'mastery'
            ? <span className={s.key}><i style={{ width: 18, height: 3, borderRadius: 2, backgroundColor: v('brand') }} />Your path</span>
            : <span className={s.key}><i className={s.badge} style={{ position: 'static' }}>1</i>Order to learn in</span>}
        </>
      )}
      {atlas.hidden > 0 && <span className={s.key} style={{ color: v('text3') }}>{atlas.hidden} more not drawn</span>}
    </div>
  );

  return (
    <div className={s.root} data-study-atlas={course.id}>
      {header}
      <div className={s.main}>
        <section aria-label="Concept map" className={s.mapArea}>
          {mapBody}
          {reading && (
            <div className={mergeClasses(s.status, reading.failed !== null && s.statusWarn)} role="status">
              {reading.busy && <Spinner size="extra-tiny" aria-hidden="true" />}
              <span>{reading.text}</span>
              {reading.more && (
                <button type="button" className={mergeClasses(s.btn, s.small)} disabled={asking} onClick={() => void more()}>
                  {reading.failed !== null ? 'Try again' : 'Read more'}
                </button>
              )}
            </div>
          )}
          {legend}
        </section>
        <ConceptPanel concept={current} atlas={atlas} onPick={setPicked} onOpenLesson={onOpenLesson} onStartLesson={onStartLesson} />
      </div>
    </div>
  );
}

function ConceptPanel({ concept: c, atlas, onPick, onOpenLesson, onStartLesson }: {
  concept: AtlasConcept | null;
  atlas: CourseAtlas | null;
  onPick: (key: string) => void;
  onOpenLesson: (id: string, step?: number) => void;
  onStartLesson: (topic: string) => void;
}) {
  const s = useStyles();
  if (!c || !atlas) {
    return (
      <aside className={s.aside} aria-label="Concept">
        <div className={s.hint}>{atlas ? 'Pick a concept on the map to see what it is and how you’re doing with it.' : ''}</div>
      </aside>
    );
  }
  const byKey = new Map(atlas.concepts.map((x) => [x.key, x]));
  const group = c.group !== null ? atlas.groups[c.group] : undefined;
  const look = stateLook(c.state);
  const chipStyle: CSSProperties = c.state === 'gap' ? { backgroundColor: v('alertSoft'), color: v('alertText') }
    : c.state === 'shaky' ? { backgroundColor: v('amberSoft'), color: v('amber') }
      : c.state === 'mastered' || c.state === 'learning' ? { backgroundColor: v('brandChip'), color: v('brandText') } : {};
  const teaching = c.lessons.filter((l) => l.teaches);
  const lastMiss = [...c.evidence].reverse().find((e) => !e.correct && e.question);
  const quoteFrom = c.quote
    ? c.quote.lesson_id
      ? `From your lesson ${c.quote.name}, step ${(c.quote.step ?? 0) + 1}`
      : `${stem(c.quote.name)}, ${c.quote.unit === 'page' ? 'p.' : `${c.quote.unit} `}${c.quote.page}`
    : null;
  return (
    <aside className={s.aside} aria-label={c.name} data-concept-panel={c.key}>
      <div>
        <div className={s.chipRow}>
          <span className={s.chip} style={chipStyle}>
            <i className={s.keyDot} style={{ width: 8, height: 8, backgroundColor: look.ring === 'transparent' || c.state === 'not_started' ? look.fill : look.ring }} aria-hidden="true" />
            {STATE_LABEL[c.state]}
          </span>
          {group && <span className={s.chipMeta}>{group.number !== null ? `Chapter ${group.number}` : group.label}</span>}
        </div>
        <h2 className={s.h2}>{c.name}</h2>
        {c.quote ? (
          <>
            <p className={s.about}>“{c.quote.text}”</p>
            <div className={s.aboutFrom}>{quoteFrom}</div>
          </>
        ) : (
          <p className={s.about} style={{ color: v('text3') }}>Nothing in your lessons or material says what this is in a sentence yet.</p>
        )}
      </div>

      <div className={s.card}>
        <div className={s.lbl}>Evidence</div>
        {c.evidence.length > 0 && (
          <div className={s.cells} role="img"
            aria-label={`Last ${c.evidence.length} answers: ${c.evidence.map((e) => (e.correct ? 'right' : 'wrong')).join(', ')}`}>
            {c.evidence.map((e, i) => <span key={i} className={mergeClasses(s.cell, e.correct ? s.cellRight : s.cellWrong)} />)}
          </div>
        )}
        <div className={s.evidenceText}>
          {c.why}
          {lastMiss && <> Last miss: “{lastMiss.question}”{lastMiss.fixed ? ', since put right.' : ''}</>}
        </div>
      </div>

      {c.needs.length > 0 && (
        <div>
          <div className={s.lbl}>Needs first</div>
          <div className={s.list}>
            {c.needs.map((k) => byKey.get(k)).filter((x): x is AtlasConcept => !!x).map((n) => (
              <button key={n.key} type="button" className={s.listBtn} onClick={() => onPick(n.key)}>
                <i className={s.listDot} style={{ backgroundColor: stateDot(n.state) }} aria-hidden="true" />
                <span className={s.listName}>{n.name}</span>
                <span className={s.listMeta}>{STATE_LABEL[n.state]}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      <div>
        <div className={s.lbl}>In your lessons</div>
        {c.lessons.length ? (
          <div className={s.list}>
            {c.lessons.map((l) => (
              <button key={l.id} type="button" className={s.listBtn} onClick={() => onOpenLesson(l.id, l.step)}>
                <i className={s.listDot} style={{ backgroundColor: l.teaches ? v('brand') : v('nodeLine') }} aria-hidden="true" />
                <span className={s.listName}>{l.title}</span>
                <span className={s.listMeta}>{l.teaches ? `Step ${l.step + 1}` : 'Mentions it'}</span>
              </button>
            ))}
          </div>
        ) : (
          <div className={s.evidenceText} style={{ color: v('text3') }}>No lesson in this course covers it yet.</div>
        )}
      </div>

      <div>
        <div className={s.lbl}>In your sources</div>
        {c.sources.length ? (
          <div className={s.chips}>
            {c.sources.map((src) => (
              <span key={src.asset_id} className={mergeClasses(s.chip, s.sourceChip)} title={src.name}>
                {stem(src.name)} · {pageRuns(src.unit, src.ranges)}
              </span>
            ))}
          </div>
        ) : (
          <div className={s.evidenceText} style={{ color: v('text3') }}>
            {atlas.documents.length ? 'Not in the pages read so far.' : 'This course has no material yet.'}
          </div>
        )}
      </div>

      <div className={s.actions}>
        {teaching.length > 0 && (
          <button type="button" className={mergeClasses(s.btn, s.primary)} onClick={() => onOpenLesson(teaching[0].id, teaching[0].step)}>Open lesson</button>
        )}
        <button type="button" className={mergeClasses(s.btn, teaching.length === 0 && s.primary)} onClick={() => onStartLesson(c.name)}>
          Start a lesson on this
        </button>
      </div>
    </aside>
  );
}
