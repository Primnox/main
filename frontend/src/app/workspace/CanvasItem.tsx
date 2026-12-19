/* One thing on a canvas, drawn. What it looks like is decided in lib/canvas.ts, so the page and
 * the picture saved from it agree. */
import { memo, useLayoutEffect, useRef } from 'react';
import { LEAD, head, linePath, lookOf, padOf, penPath, shapePath, sizeOf, type Item, type Theme } from '../../lib/canvas';
import { isComposing } from '../../lib/keys';

const SIDE = { l: 'left', c: 'center', r: 'right' } as const;
const STAND = { t: 'flex-start', m: 'center', b: 'flex-end' } as const;

/** The words, and the box they are typed in. The browser holds them while they are typed:
 *  putting them back on every letter would move the caret. */
function Words({ it, writing, onText, onDone, className }: { it: Item; writing: boolean; onText?: (t: string) => void; onDone?: () => void; className?: string }) {
  const el = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const e = el.current;
    if (!e) return;
    if (!writing) {
      if (e.textContent !== (it.t ?? '')) e.textContent = it.t ?? '';
      return;
    }
    e.textContent = it.t ?? '';
    e.focus({ preventScroll: true });
    const r = document.createRange();
    r.selectNodeContents(e);
    const s = window.getSelection();
    s?.removeAllRanges();
    s?.addRange(r);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only as typing starts and ends
  }, [writing, writing ? '' : it.t]);
  return (
    <div
      ref={el} className={className} contentEditable={writing ? ('plaintext-only' as unknown as true) : undefined} suppressContentEditableWarning role={writing ? 'textbox' : undefined} aria-multiline={writing || undefined}
      aria-label={writing ? 'Words' : undefined} spellCheck={writing}
      onInput={(e) => onText?.((e.currentTarget.innerText ?? e.currentTarget.textContent ?? '').replace(/\r/g, '').replace(/\n$/, ''))}
      onBlur={() => writing && onDone?.()}
      onKeyDown={(e) => {
        if (!writing) return;
        e.stopPropagation();
        if (e.key === 'Escape' || (e.key === 'Enter' && !isComposing(e) && (e.ctrlKey || e.metaKey || className === 'label writing'))) {
          e.preventDefault();
          e.currentTarget.blur();
        } else if (e.key === 'Enter' && !isComposing(e) && !e.shiftKey) {
          // A bulleted line goes on to another; Enter on an empty one ends the list.
          const s = window.getSelection();
          const r = s?.rangeCount ? s.getRangeAt(0).cloneRange() : null;
          if (!r) return;
          r.setStart(e.currentTarget, 0);
          const line = r.toString().split('\n').pop()!;
          if (!line.startsWith('• ')) return;
          e.preventDefault();
          if (line.length > 2) document.execCommand('insertText', false, '\n• ');
          else { document.execCommand('delete'); document.execCommand('delete'); }
        }
      }}
      onPointerDown={(e) => writing && e.stopPropagation()}
    />
  );
}

export const CanvasItem = memo(function CanvasItem({ it, theme, writing = false, onText, onDone }: { it: Item; theme: Theme | null; writing?: boolean; onText?: (id: string, t: string) => void; onDone?: () => void }) {
  if (it.hide) return null;
  const { fill, line, sw, ink, font } = lookOf(it, theme);
  const fs = sizeOf(it);
  const css = it.k === 'rect' || it.k === 'note' || it.k === 'frame' || it.k === 'ellipse';
  const rd = it.k === 'ellipse' ? '50%' : it.rd ?? (it.k === 'frame' ? (theme ? 0 : 12) : it.k === 'rect' ? 8 : it.k === 'note' ? 3 : 0);
  const style: React.CSSProperties = {
    width: it.auto && writing ? 'max-content' : it.w, minWidth: it.auto && writing ? 20 : undefined, height: it.h, opacity: it.o, transform: `translate(${it.x}px, ${it.y}px)${it.r ? ` rotate(${it.r}deg)` : ''}`,
    ...(css ? { background: fill, borderRadius: rd, border: line === 'none' ? undefined : `${sw}px ${it.dash ? 'dashed' : 'solid'} ${line}` } : {}),
  };
  const say = (t: string) => onText?.(it.id, t);
  const type: React.CSSProperties = { fontSize: fs, color: it.k === 'frame' ? 'currentColor' : ink, fontFamily: font, fontWeight: it.b ? 600 : undefined, fontStyle: it.i ? 'italic' : undefined, textDecoration: it.u ? 'underline' : undefined };
  return (
    <div data-id={it.id} className={`ci ${it.k}`} style={style}>
      {it.k === 'pen' && (
        <svg className="shape" aria-hidden="true">
          <path d={penPath(it.pts ?? [], it.w, it.h)} fill="none" stroke="transparent" strokeWidth={Math.max(14, sw)} strokeLinecap="round" />
          <path d={penPath(it.pts ?? [], it.w, it.h)} fill="none" stroke={line} strokeWidth={sw} strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )}
      {(it.k === 'diamond' || it.k === 'tri') && (
        <svg className="shape" aria-hidden="true"><path d={shapePath(it.k, it.w, it.h)} fill={fill} stroke={line} strokeWidth={line === 'none' ? 0 : sw} strokeDasharray={it.dash ? `${sw * 3} ${sw * 2.5}` : undefined} strokeLinejoin="round" /></svg>
      )}
      {it.k === 'image' && (it.src ? <img src={it.src} alt={it.name ?? ''} draggable={false} style={{ objectFit: it.fit ?? 'cover', borderRadius: it.rd }} /> : <div style={{ position: 'absolute', inset: 0, borderRadius: it.rd ?? 8, background: 'rgba(128,132,148,.2)' }} />)}
      {it.k === 'stamp' && <div className="stamp" style={{ fontSize: it.h * 0.82 }}>{it.t}</div>}
      {it.k === 'frame' && <div style={{ ...type, fontSize: `max(${fs}px, calc(12px / var(--z, 1)))` }}><Words it={it} writing={writing} onText={say} onDone={onDone} className={writing ? 'label writing' : 'label'} /></div>}
      {(it.k === 'text' || it.k === 'note' || it.k === 'rect' || it.k === 'ellipse' || it.k === 'diamond' || it.k === 'tri') && (it.t || writing) && (
        <div className={writing ? 'words writing' : 'words'} style={{ padding: padOf(it.k), alignItems: STAND[it.v ?? (it.k === 'text' || it.k === 'note' ? 't' : 'm')] }}>
          <div style={{ ...type, lineHeight: LEAD, textAlign: SIDE[it.a ?? (it.k === 'text' || it.k === 'note' ? 'l' : 'c')], ...(it.auto ? { whiteSpace: 'pre' } : {}) }}>
            <Words it={it} writing={writing} onText={say} onDone={onDone} />
          </div>
        </div>
      )}
    </div>
  );
});

export const CanvasLine = memo(function CanvasLine({ it, theme, x1, y1, x2, y2 }: { it: Item; theme: Theme | null; x1: number; y1: number; x2: number; y2: number }) {
  if (it.hide) return null;
  const { line, sw, ink, font } = lookOf(it, theme);
  const ends: [[number, number], [number, number]] = [[x1, y1], [x2, y2]];
  const d = linePath(ends, !!it.bend);
  const ar = it.ar ?? 1;
  const st = { fill: 'none', stroke: line, strokeWidth: sw, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  return (
    <svg className="cl" data-id={it.id} style={{ opacity: it.o }}>
      <path className="hit" d={d} strokeWidth={18} />
      <path d={d} {...st} strokeDasharray={it.dash ? `${sw * 3} ${sw * 2.5}` : undefined} />
      {ar > 0 && <path d={head(ends, !!it.bend, sw)} {...st} />}
      {ar === 2 && <path d={head([ends[1], ends[0]], !!it.bend, sw)} {...st} />}
      {it.t && <text x={(x1 + x2) / 2} y={(y1 + y2) / 2 - 6} textAnchor="middle" fontFamily={font} fontSize={it.fs ?? 14} fill={ink} stroke="none">{it.t}</text>}
    </svg>
  );
});
