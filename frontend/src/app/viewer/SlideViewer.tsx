import { memo, useContext, useEffect, useId, useImperativeHandle, useRef, useState, type CSSProperties, type Ref } from 'react';
import { createPortal } from 'react-dom';
import { Button, Caption1, ToggleButton, Tooltip, makeStyles, mergeClasses, tokens, useFluent } from '@fluentui/react-components';
import { PnxArrowLeft, PnxArrowRight, PnxChevronLeft, PnxChevronRight, PnxDelete, PnxDismiss, PnxSlides, PnxTextLines } from '@primnox/ui';
import { InnerPicture, useInnerPicture } from '../../lib/assetUrl';
import { useElementWidth } from '../useWidth';
import { ChartView, type ChartData } from './ChartView';
import { EditText, Editing } from './EditText';
import { CutShape, cut, roomIn } from './shapes';

export type Run = { t: string; size?: number; b?: boolean; i?: boolean; u?: boolean; color?: string; font?: string };
export type Para = { runs: Run[]; align?: string; bullet?: string; level?: number; left?: number; indent?: number; before?: number; after?: number; lh?: number; /** Open for editing: its name (web/office/edit.ts), and its size while empty. */ at?: string; size?: number };
type Box = { x: number; y: number; w: number; h: number };
export type SlideShape = {
  type: 'text' | 'box' | 'image' | 'chart' | 'table';
  box: Box | null;
  behind?: boolean;
  rot?: number;
  fill?: string;
  /** `ends`: an arrowhead at its start (s), its end (e), or both. */
  line?: { color: string; w: number; dash?: boolean; ends?: string };
  geom?: 'ellipse' | 'line';
  /** A shape PowerPoint names (shapes.tsx), with its handles; or one drawn point by point. */
  cut?: string;
  adj?: number[];
  path?: { w: number; h: number; d: string };
  fh?: boolean;
  fv?: boolean;
  /** A picture it is filled with. */
  pic?: number;
  size?: number;
  bold?: boolean;
  align?: string;
  vert?: 'up' | 'down';
  flip?: boolean;
  radius?: number;
  text?: string;
  title?: boolean;
  paras?: Para[];
  anchor?: string;
  inset?: number[];
  nowrap?: boolean;
  scale?: number;
  ref?: number;
  crop?: number[];
  alt?: string;
  chart?: ChartData;
  rows?: { h: number; cells: { text: string; paras: Para[]; fill?: string; across?: number; down?: number; /** Covered by a merged neighbour. */ under?: boolean }[] }[];
  cols?: number[];
};
export type Slide = { index: number; at?: string; title: string; shapes: SlideShape[]; notes: string; bg?: string; bgPic?: number; ink?: string };
export type DeckPreview = { slides: Slide[]; aspect?: number; width_pt?: number };

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0, gap: tokens.spacingVerticalS, outlineStyle: 'none' },
  main: { flex: 1, minHeight: 0, display: 'flex', gap: tokens.spacingHorizontalM },
  mainNarrow: { flexDirection: 'column' },
  strip: { flex: 'none', width: '132px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '10px', padding: '3px', scrollbarWidth: 'thin' },
  stripNarrow: { width: 'auto', flexDirection: 'row', overflowX: 'auto', overflowY: 'hidden', order: 2 },
  thumb: {
    flex: 'none', display: 'flex', gap: '6px', alignItems: 'flex-start', padding: 0, border: 'none', background: 'none', cursor: 'pointer', textAlign: 'left', color: tokens.colorNeutralForeground3, outlineStyle: 'none',
    '& > span:last-child': { flex: 1, borderRadius: '4px', overflow: 'hidden', boxShadow: `0 0 0 1px ${tokens.colorNeutralStroke1}`, transition: 'box-shadow 160ms' },
    ':hover > span:last-child': { boxShadow: `0 0 0 2px ${tokens.colorNeutralStroke1Hover}` },
  },
  thumbNarrow: { width: '112px' },
  on: { '& > span:last-child, &:hover > span:last-child': { boxShadow: '0 0 0 2px var(--pnx-main, #8e95e1)' } },
  num: { width: '16px', textAlign: 'right', fontSize: tokens.fontSizeBase100, fontVariantNumeric: 'tabular-nums' },
  stage: { flex: 1, minWidth: 0, minHeight: 0, display: 'grid', placeItems: 'center', containerType: 'size' },
  paper: { borderRadius: '6px', overflow: 'hidden', boxShadow: '0 10px 34px -16px rgba(0,0,0,.55)' },
  bar: { flex: 'none', display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS },
  count: { minWidth: '56px', textAlign: 'center', color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums' },
  grow: { flex: 1 },
  notes: { flex: 'none', maxHeight: '24%', overflow: 'auto', padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`, borderRadius: '12px', backgroundColor: tokens.colorNeutralBackground3, whiteSpace: 'pre-wrap', lineHeight: 1.5, color: tokens.colorNeutralForeground2 },
  slide: { position: 'relative', width: '100%', overflow: 'hidden', containerType: 'inline-size', userSelect: 'text' },
  shape: { position: 'absolute', display: 'flex', flexDirection: 'column', boxSizing: 'border-box' },
  words: { margin: 0, overflowWrap: 'break-word', position: 'relative' },
  picture: { width: '100%', height: '100%', overflow: 'hidden', position: 'relative' },
  table: { width: '100%', height: '100%', borderCollapse: 'collapse', tableLayout: 'fixed' },
  show: { position: 'fixed', top: 0, right: 0, bottom: 0, left: 0, zIndex: 1000001, display: 'grid', placeItems: 'center', backgroundColor: '#000', outlineStyle: 'none', cursor: 'default' },
  showBar: {
    position: 'absolute', right: '16px', bottom: '16px', display: 'flex', alignItems: 'center', gap: '2px', padding: '4px 6px', borderRadius: '12px', backgroundColor: 'rgba(20,20,24,.82)', color: '#fff', opacity: 0, transition: 'opacity .25s',
    '& .fui-Button': { color: '#fff' },
  },
  showBarOn: { opacity: 1 },
});

/** Type is set in points on a slide so many points wide; here both follow the width it is drawn at. */
const Words = memo(function Words({ paras, wide, ink, scale = 1, edit = false }: { paras: Para[]; wide: number; ink: string; scale?: number; edit?: boolean }) {
  const s = useStyles();
  const pt = (v: number) => `${((v * scale) / wide) * 100}cqw`;
  const lookOf = (r: Run): CSSProperties => ({
    fontSize: r.size ? pt(r.size) : undefined, fontWeight: r.b ? 700 : /semibold/i.test(r.font ?? '') ? 600 : 400, fontStyle: r.i ? 'italic' : undefined,
    textDecoration: r.u ? 'underline' : undefined, color: r.color ?? ink, whiteSpace: 'pre-wrap',
    fontFamily: r.font ? `"${r.font.replace(/ (?:semibold|light)$/i, '')}", "Segoe UI", system-ui, sans-serif` : '"Segoe UI", system-ui, sans-serif',
  });
  return (
    <>
      {paras.map((p, i) => {
        const size = p.runs.find((r) => r.size)?.size ?? p.size ?? 18;
        // The file's own indents; a bullet with none still needs room beside its words.
        const hang = p.bullet ? Math.max(size * 0.9, -(p.indent ?? 0)) : 0;
        const left = Math.max(p.left ?? (p.level ?? 0) * 24, hang);
        const look: CSSProperties = {
          textAlign: (p.align as CSSProperties['textAlign']) ?? 'left',
          lineHeight: (p.lh ?? 1) * 1.2,
          fontSize: pt(size),
          minHeight: p.runs.length ? undefined : '1em',
          marginTop: i && p.before ? pt(p.before) : undefined,
          marginBottom: p.after && i < paras.length - 1 ? pt(p.after) : undefined,
          paddingLeft: left ? pt(left) : undefined,
          textIndent: hang ? pt(-hang) : p.indent ? pt(p.indent) : undefined,
        };
        return (
          <p key={p.at ?? i} className={s.words} style={look} onMouseDown={edit ? (e) => { if (e.target === e.currentTarget) { e.preventDefault(); e.currentTarget.querySelector<HTMLElement>('[data-edit]')?.focus(); } } : undefined}>
            {p.bullet && <span aria-hidden="true" style={{ display: 'inline-block', width: pt(hang), textIndent: 0, color: p.runs[0]?.color ?? ink }}>{p.bullet}</span>}
            {edit && p.at ? <EditText at={p.at} runs={p.runs} look={lookOf} inline label="Slide text" /> : p.runs.map((r, k) =>
              r.t === '\n' ? (
                <br key={k} />
              ) : (
                <span
                  key={k}
                  style={lookOf(r)}
                >
                  {r.t}
                </span>
              ),
            )}
          </p>
        );
      })}
    </>
  );
});

/** A picture behind something: it covers, as PowerPoint's stretched fills nearly always do. */
function Behind({ assetId, pic, round }: { assetId: string; pic: number; round?: string }) {
  const src = useInnerPicture(assetId, pic);
  return src ? <div aria-hidden="true" style={{ position: 'absolute', inset: 0, backgroundImage: `url("${src}")`, backgroundSize: '100% 100%', borderRadius: round }} /> : null;
}

/** One slide as it looks, at whatever width it is given. */
export const SlidePicture = memo(function SlidePicture({ slide, aspect, wide, assetId, quiet = false }: { slide: Slide; aspect: number; wide: number; assetId: string; quiet?: boolean }) {
  const s = useStyles();
  const ink = slide.ink ?? '#000';
  const edit = !!useContext(Editing) && !quiet;
  const headId = useId();
  return (
    <div className={s.slide} style={{ aspectRatio: String(aspect), background: slide.bg ?? '#fff' }} aria-hidden={quiet || undefined}>
      {slide.bgPic !== undefined && <Behind assetId={assetId} pic={slide.bgPic} />}
      {slide.shapes.map((given, i) => {
        // Words with no place of their own are still shown: losing them is worse than guessing.
        const sh: SlideShape = given.box ? given : { ...given, box: { x: 0.07, y: given.title ? 0.08 : 0.3, w: 0.86, h: given.title ? 0.16 : 0.6 } };
        if (!sh.box || (!given.box && sh.type !== 'text')) return null;
        const pt = (v: number) => `${(v / wide) * 100}cqw`;
        const at: CSSProperties = {
          left: `${sh.box.x * 100}%`, top: `${sh.box.y * 100}%`, width: `${sh.box.w * 100}%`, height: `${sh.box.h * 100}%`,
          transform: sh.rot ? `rotate(${sh.rot}deg)` : undefined,
        };
        if (sh.geom === 'line' && sh.line)
          return (
            <svg key={i} className={s.shape} style={{ ...at, overflow: 'visible', minWidth: '1px', minHeight: '1px' }} aria-hidden="true">
              {sh.line.ends && (
                <marker id={`${headId}-${i}`} viewBox="0 0 8 8" refX="6" refY="4" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0L8 4L0 8Z" fill={sh.line.color} /></marker>
              )}
              <line
                x1="0" x2="100%" y1={sh.flip ? '100%' : '0'} y2={sh.flip ? '0' : '100%'} stroke={sh.line.color} strokeWidth={Math.max(1, sh.line.w)} strokeDasharray={sh.line.dash ? '6 5' : undefined}
                markerStart={sh.line.ends?.includes('s') ? `url(#${headId}-${i})` : undefined} markerEnd={sh.line.ends?.includes('e') ? `url(#${headId}-${i})` : undefined}
              />
            </svg>
          );
        // A named or drawn outline is cut out; everything else is a box, rounded or not.
        const [bw, bh] = [Math.max(1, sh.box.w * wide), Math.max(1, (sh.box.h * wide) / aspect)];
        const form = sh.path ?? (sh.cut ? { w: bw, h: bh, d: cut(sh.cut, bw, bh, sh.adj) } : null);
        const round = sh.geom === 'ellipse' ? '50%' : sh.radius ? pt(sh.radius) : undefined;
        const skin: CSSProperties = form?.d
          ? at
          : { ...at, background: sh.fill, border: sh.line ? `max(1px, ${pt(sh.line.w)}) ${sh.line.dash ? 'dashed' : 'solid'} ${sh.line.color}` : undefined, borderRadius: round };
        const under = (
          <>
            {form?.d && <CutShape {...form} d={form.d} fill={sh.fill} line={sh.line} fh={sh.fh} fv={sh.fv} />}
            {sh.pic !== undefined && <Behind assetId={assetId} pic={sh.pic} round={round} />}
          </>
        );
        if (sh.type === 'image') {
          const [l = 0, t = 0, r = 0, b = 0] = sh.crop ?? [];
          const kw = 1 / Math.max(0.01, 1 - l - r);
          const kh = 1 / Math.max(0.01, 1 - t - b);
          return (
            <div key={i} className={s.shape} style={skin}>
              <div className={s.picture} style={{ borderRadius: round }}>
                <InnerPicture
                  assetId={assetId}
                  pic={sh.ref!}
                  alt={quiet ? '' : sh.alt ?? ''}
                  loading="lazy"
                  draggable={false}
                  style={{ position: 'absolute', width: `${kw * 100}%`, height: `${kh * 100}%`, left: `${-l * kw * 100}%`, top: `${-t * kh * 100}%` }}
                />
              </div>
            </div>
          );
        }
        if (sh.type === 'chart' && sh.chart) {
          const w = sh.box.w * wide;
          return (
            <div key={i} className={s.shape} style={skin}>
              <ChartView chart={sh.chart} ink={ink} w={w} h={(sh.box.h * wide) / aspect} font={Math.max(12, Math.min(18, w / 46))} />
            </div>
          );
        }
        if (sh.type === 'table' && sh.rows)
          return (
            <div key={i} className={s.shape} style={{ ...at, height: 'auto' }}>
              <table className={s.table}>
                <colgroup>{sh.cols?.map((c, k) => <col key={k} style={{ width: `${c * 100}%` }} />)}</colgroup>
                <tbody>
                  {sh.rows.map((r, k) => (
                    <tr key={k} style={{ height: `${((r.h * wide) / aspect / wide) * 100}cqw` }}>
                      {r.cells.map((c, n) => c.under ? null : (
                        <td key={n} colSpan={c.across} rowSpan={c.down} style={{ background: c.fill, padding: `${pt(4)} ${pt(8)}`, verticalAlign: 'middle' }}>
                          <Words paras={c.paras} wide={wide} ink={ink} edit={edit} />
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          );
        if (sh.type === 'text' && (sh.paras || sh.text)) {
          // An empty box shows where it is only where it can be typed in.
          const empty = edit && !sh.text;
          const room = roomIn(sh.cut, bw, bh, sh.adj);
          const [l, t, r, b] = (sh.inset ?? [7.2, 3.6, 7.2, 3.6]).map((v, k) => v + room[k]! * (k % 2 ? bh : bw));
          return (
            <div
              key={i}
              className={s.shape}
              role={sh.title && !quiet ? 'heading' : undefined}
              aria-level={sh.title && !quiet ? 2 : undefined}
              style={{
                ...skin, outline: empty ? '1px dashed rgba(128,128,128,.6)' : undefined, padding: `${pt(t!)} ${pt(r!)} ${pt(b!)} ${pt(l!)}`, justifyContent: sh.anchor === 'ctr' ? 'center' : sh.anchor === 'b' ? 'flex-end' : 'flex-start',
                whiteSpace: sh.nowrap ? 'nowrap' : undefined,
                // Words on their side: read down the page, or up it.
                ...(sh.vert ? { writingMode: 'vertical-rl' as const, transform: `${sh.vert === 'up' ? 'rotate(180deg)' : ''} ${at.transform ?? ''}`.trim() || undefined } : {}),
              }}
            >
              {under}
              <Words paras={sh.paras ?? sh.text!.split('\n').map((t) => ({ runs: [{ t }] }))} wide={wide} ink={ink} scale={sh.scale} edit={edit} />
            </div>
          );
        }
        return <div key={i} className={s.shape} style={skin} aria-hidden="true">{under}</div>;
      })}
    </div>
  );
});

/* A thumbnail is a whole slide. Two hundred at once is thousands of boxes: each is drawn as it comes near. */
function Thumb({ slide, on, narrow, onPick, ...rest }: { slide: Slide; on: boolean; narrow: boolean; onPick: () => void; aspect: number; wide: number; assetId: string }) {
  const s = useStyles();
  const ref = useRef<HTMLButtonElement>(null);
  const [near, setNear] = useState(typeof IntersectionObserver === 'undefined' || slide.index < 8);
  useEffect(() => {
    if (near || !ref.current) return undefined;
    const o = new IntersectionObserver((all) => all.some((e) => e.isIntersecting) && setNear(true), { rootMargin: '300px' });
    o.observe(ref.current);
    return () => o.disconnect();
  }, [near]);
  useEffect(() => {
    if (on) ref.current?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
  }, [on]);
  return (
    <button ref={ref} type="button" tabIndex={on ? 0 : -1} className={mergeClasses(s.thumb, narrow && s.thumbNarrow, on && s.on)} aria-current={on ? 'true' : undefined} aria-label={`Slide ${slide.index}: ${slide.title || 'no title'}`} onClick={onPick}>
      {!narrow && <span className={s.num} aria-hidden="true">{slide.index}</span>}
      <span>{near ? <SlidePicture slide={slide} quiet {...rest} /> : <span style={{ display: 'block', aspectRatio: String(rest.aspect) }} />}</span>
    </button>
  );
}

export type ViewerKeys = { key: (key: string) => boolean };

/** A deck as it looks: the slide, the others beside it, its notes, and the whole screen to present it. */
export function SlideViewer({ deck, assetId, name, keys, onRefused }: { deck: DeckPreview; assetId: string; name: string; keys?: Ref<ViewerKeys>; /** Runs a change and says why when it can't be made. */ onRefused?: (go: () => Promise<unknown>) => void }) {
  const s = useStyles();
  const edit = useContext(Editing);
  const { targetDocument } = useFluent();
  const root = useRef<HTMLDivElement>(null);
  const show = useRef<HTMLDivElement>(null);
  const width = useElementWidth(root);
  const narrow = Number.isFinite(width) && width < 620;
  const { slides } = deck;
  const aspect = deck.aspect || 16 / 9;
  const wide = deck.width_pt || 960;
  const [at, setAt] = useState(0);
  const [notes, setNotes] = useState(false);
  const [presenting, setPresenting] = useState(false);
  const [moved, setMoved] = useState(true);
  const last = slides.length - 1;
  const slide = slides[Math.min(at, last)]!;
  const go = (n: number) => setAt(Math.max(0, Math.min(last, n)));
  // A finger across the slide turns it, as in every other slide app.
  const swipe = useRef<[number, number] | null>(null);
  const turned = (e: React.TouchEvent): boolean => {
    const from = swipe.current;
    swipe.current = null;
    const to = e.changedTouches[0];
    if (!from || !to || e.touches.length || (e.target as HTMLElement).closest('[data-edit]')) return false;
    const [dx, dy] = [to.clientX - from[0], to.clientY - from[1]];
    if (Math.abs(dx) < 45 || Math.abs(dx) < Math.abs(dy) * 1.5) return false;
    go(at + (dx < 0 ? 1 : -1));
    return true;
  };
  const press = (key: string): boolean => {
    if (['ArrowRight', 'ArrowDown', 'PageDown'].includes(key)) go(at + 1);
    else if (['ArrowLeft', 'ArrowUp', 'PageUp'].includes(key)) go(at - 1);
    else if (key === 'Home') go(0);
    else if (key === 'End') go(last);
    else return false;
    return true;
  };
  useImperativeHandle(keys, () => ({ key: press }));

  const stop = () => {
    setPresenting(false);
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined);
  };
  // Once the big one has gone, or the dialog behind never hears another key.
  const presented = useRef(false);
  useEffect(() => {
    if (presented.current && !presenting) root.current?.focus();
    presented.current = presenting;
  }, [presenting]);
  useEffect(() => {
    if (!presenting) return undefined;
    show.current?.focus();
    void show.current?.requestFullscreen?.().catch(() => undefined);
    // Esc in full screen is the browser's: it leaves full screen, and presenting ends with it.
    const left = () => !document.fullscreenElement && setPresenting(false);
    document.addEventListener('fullscreenchange', left);
    return () => document.removeEventListener('fullscreenchange', left);
  }, [presenting]);
  // The buttons leave once the pointer rests.
  useEffect(() => {
    if (!presenting || !moved) return undefined;
    const t = setTimeout(() => setMoved(false), 2200);
    return () => clearTimeout(t);
  }, [presenting, moved, at]);

  const picture = { aspect, wide, assetId };
  const steps = (
    <>
      <Tooltip content="Previous slide" relationship="label">
        <Button appearance="subtle" size="small" icon={<PnxChevronLeft />} disabledFocusable={at === 0} onClick={() => go(at - 1)} />
      </Tooltip>
      <Caption1 className={s.count} style={presenting ? { color: 'inherit' } : undefined} aria-live="polite">{at + 1} of {slides.length}</Caption1>
      <Tooltip content="Next slide" relationship="label">
        <Button appearance="subtle" size="small" icon={<PnxChevronRight />} disabledFocusable={at === last} onClick={() => go(at + 1)} />
      </Tooltip>
    </>
  );
  return (
    <div ref={root} className={s.root} tabIndex={-1} role="group" aria-label={`Slides in ${name}`}>
      <div className={mergeClasses(s.main, narrow && s.mainNarrow)}>
        {slides.length > 1 && (
          <div className={mergeClasses(s.strip, narrow && s.stripNarrow)} role="group" aria-label="All slides">
            {slides.map((one, i) => <Thumb key={one.at ?? one.index} slide={one} on={i === at} narrow={narrow} onPick={() => go(i)} {...picture} />)}
          </div>
        )}
        <div
          className={s.stage}
          onTouchStart={(e) => { swipe.current = e.touches.length === 1 ? [e.touches[0]!.clientX, e.touches[0]!.clientY] : null; }}
          onTouchEnd={turned}
        >
          <div key={slide.at ?? at} className={mergeClasses('pnx-reply-in', s.paper)} style={{ width: `min(100cqw, ${(aspect * 100).toFixed(2)}cqh)` }}>
            <SlidePicture slide={slide} {...picture} />
          </div>
        </div>
      </div>
      {notes && <div className={s.notes} role="note" aria-label="Speaker notes">{slide.notes || 'No notes on this slide.'}</div>}
      <div className={s.bar}>
        {steps}
        <span className={s.grow} />
        {edit && slide.at && onRefused && (
          <>
            <Tooltip content="Move this slide earlier" relationship="label"><Button appearance="subtle" size="small" icon={<PnxArrowLeft />} disabledFocusable={at === 0} onClick={() => onRefused(async () => { await edit.slide(slide.at!, -1); go(at - 1); })} /></Tooltip>
            <Tooltip content="Move this slide later" relationship="label"><Button appearance="subtle" size="small" icon={<PnxArrowRight />} disabledFocusable={at >= last} onClick={() => onRefused(async () => { await edit.slide(slide.at!, 1); go(at + 1); })} /></Tooltip>
            <Tooltip content="Delete this slide" relationship="label"><Button appearance="subtle" size="small" icon={<PnxDelete />} disabledFocusable={!last} onClick={() => onRefused(async () => { await edit.slide(slide.at!, 0); setAt((n) => Math.max(0, Math.min(last - 1, n))); })} /></Tooltip>
          </>
        )}
        {slides.some((x) => x.notes) && (
          <ToggleButton appearance="subtle" size="small" icon={<PnxTextLines />} checked={notes} onClick={() => setNotes((n) => !n)}>Notes</ToggleButton>
        )}
        {!edit && <Button appearance="subtle" size="small" icon={<PnxSlides />} onClick={() => { setMoved(true); setPresenting(true); }}>Present</Button>}
      </div>
      {presenting && createPortal(
        <div
          ref={show}
          className={s.show}
          role="dialog"
          aria-modal="true"
          aria-label={`Presenting ${name}`}
          tabIndex={-1}
          style={{ cursor: moved ? 'default' : 'none' }}
          onPointerMove={() => setMoved(true)}
          onTouchStart={(e) => { swipe.current = e.touches.length === 1 ? [e.touches[0]!.clientX, e.touches[0]!.clientY] : null; }}
          onTouchEnd={(e) => { if (turned(e)) e.preventDefault(); }}
          onClick={(e) => !(e.target as HTMLElement).closest('button') && go(at + (e.clientX < window.innerWidth / 3 ? -1 : 1))}
          onKeyDown={(e) => {
            if (e.key === 'Escape') stop();
            else if (e.key === ' ' && !(e.target as HTMLElement).closest('button')) go(at + 1);
            else if (!press(e.key)) return;
            e.preventDefault();
            e.stopPropagation();
          }}
        >
          <div key={at} className="pnx-reply-in" style={{ width: `min(100vw, ${(aspect * 100).toFixed(2)}vh)` }}>
            <SlidePicture slide={slide} {...picture} />
          </div>
          <div className={mergeClasses(s.showBar, moved && s.showBarOn)}>
            {steps}
            <Tooltip content="Stop presenting (Esc)" relationship="label">
              <Button appearance="subtle" size="small" icon={<PnxDismiss />} onClick={stop} />
            </Tooltip>
          </div>
        </div>,
        (targetDocument ?? document).querySelector('.fui-FluentProvider') ?? document.body,
      )}
    </div>
  );
}
