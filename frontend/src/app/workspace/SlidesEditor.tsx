/* A deck of slides, and a design: the canvas with what each of them needs around it. */
import { memo, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Button, Caption1, Menu, MenuDivider, MenuItem, MenuItemRadio, MenuList, MenuPopover, MenuTrigger, Textarea, ToggleButton, Tooltip, useFluent } from '@fluentui/react-components';
import { PnxAdd, PnxBoard, PnxChevronLeft, PnxChevronRight, PnxCopy, PnxDelete, PnxDismiss, PnxEye, PnxEyeOff, PnxFrame, PnxLock, PnxLockOpen, PnxNote, PnxPaintbrush, PnxPlay, svgDataUrl } from '@primnox/ui';
import { THEMES, around, boxOf, copies, newId, svgOf, themeOf, type CanvasFile, type Item } from '../../lib/canvas';
import { ARTBOARDS, LAYOUTS, SLIDE, artboardItems, showing } from '../../lib/slideLayouts';
import { CanvasEditor, type CanvasKit } from './CanvasEditor';
import type { WorkProps } from './useWorkFile';
import './slides.css';

type Props = WorkProps & { onPage?: (i: number) => void; onAsk?: (what: string) => void };

/** A slide as it looks, small. Drawn again only when that slide or the theme changes. */
const Thumb = memo(function Thumb({ file, at }: { file: CanvasFile; at: number }) {
  return <img alt="" draggable={false} src={svgDataUrl(svgOf(file, at))} />;
}, (a, b) => a.file.pages[a.at] === b.file.pages[b.at] && a.file.theme === b.file.theme);

const layoutPicture = (n: number, theme: string | undefined) => svgDataUrl(svgOf({ v: 1, size: SLIDE, theme, pages: [{ id: '1', name: '', items: LAYOUTS[n]!.make() }] }, 0));

function addSlide(k: CanvasKit, n: number) {
  const id = newId();
  k.set((f) => ({ ...f, pages: [...f.pages.slice(0, k.at + 1), { id, name: LAYOUTS[n]!.name, items: LAYOUTS[n]!.make() }, ...f.pages.slice(k.at + 1)] }));
  // After the new slide is there to go to.
  requestAnimationFrame(() => later.current?.(k.at + 1));
}
/** The newest `go`, which knows about the slide just added. */
const later: { current: ((i: number) => void) | null } = { current: null };

function Strip({ k }: { k: CanvasKit }) {
  const [from, setFrom] = useState<number | null>(null);
  const [to, setTo] = useState<number | null>(null);
  const list = useRef<HTMLDivElement>(null);
  later.current = k.go;
  useEffect(() => {
    const row = list.current;
    const on = row?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (!row || !on) return;
    const [r, t] = [row.getBoundingClientRect(), on.getBoundingClientRect()];
    if (t.top < r.top) row.scrollTop -= r.top - t.top + 8;
    else if (t.bottom > r.bottom) row.scrollTop += t.bottom - r.bottom + 8;
    if (t.left < r.left) row.scrollLeft -= r.left - t.left + 8;
    else if (t.right > r.right) row.scrollLeft += t.right - r.right + 8;
  }, [k.at]);
  const move = (a: number, b: number) => {
    if (a === b) return;
    k.set((f) => { const p = [...f.pages]; p.splice(b, 0, ...p.splice(a, 1)); return { ...f, pages: p }; });
    k.go(b);
  };
  const remove = (i: number) => {
    if (k.file.pages.length < 2) { k.set((f) => ({ ...f, pages: [{ ...f.pages[0]!, items: [] }] })); return; }
    k.set((f) => ({ ...f, pages: f.pages.filter((_, n) => n !== i) }));
    k.go(Math.min(k.file.pages.length - 2, Math.max(0, i <= k.at ? k.at - (i < k.at || i === k.file.pages.length - 1 ? 1 : 0) : k.at)));
  };
  return (
    <div className="pnx-strip" ref={list}>
      <div role="tablist" aria-label="Slides" style={{ display: 'contents' }}>
        {k.file.pages.map((p, i) => (
          <Menu key={p.id} openOnContext positioning="below-start">
            <MenuTrigger disableButtonEnhancement>
              <button
                type="button" role="tab" aria-selected={i === k.at} aria-label={`Slide ${i + 1}${p.name ? `, ${p.name}` : ''}`} tabIndex={i === k.at ? 0 : -1} className={`pnx-slide${to === i && from !== i ? ' to' : ''}`} draggable
                onClick={() => k.go(i)}
                onKeyDown={(e) => {
                  const by = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
                  if (by) {
                    e.preventDefault();
                    const n = Math.max(0, Math.min(k.file.pages.length - 1, i + by));
                    if (e.altKey) move(i, n); else k.go(n);
                    requestAnimationFrame(() => list.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus());
                  } else if (e.key === 'Delete') { e.preventDefault(); remove(i); }
                }}
                onDragStart={(e) => { e.dataTransfer.setData('text/plain', ' '); e.dataTransfer.effectAllowed = 'move'; setFrom(i); }}
                onDragOver={(e) => { if (from !== null) { e.preventDefault(); setTo(i); } }}
                onDrop={(e) => { if (from === null) return; e.preventDefault(); e.stopPropagation(); move(from, i); }}
                onDragEnd={() => { setFrom(null); setTo(null); }}
              ><span>{i + 1}</span><Thumb file={k.file} at={i} /></button>
            </MenuTrigger>
            <MenuPopover><MenuList>
              <MenuItem icon={<PnxCopy />} onClick={() => k.set((f) => { const q = f.pages[i]!; return { ...f, pages: [...f.pages.slice(0, i + 1), { ...q, id: newId(), items: copies(q.items, 0, 0) }, ...f.pages.slice(i + 1)] }; })}>Duplicate</MenuItem>
              <MenuItem disabled={!i} onClick={() => move(i, i - 1)}>Move earlier</MenuItem>
              <MenuItem disabled={i === k.file.pages.length - 1} onClick={() => move(i, i + 1)}>Move later</MenuItem>
              <MenuDivider />
              <MenuItem icon={<PnxDelete />} onClick={() => remove(i)}>Delete</MenuItem>
            </MenuList></MenuPopover>
          </Menu>
        ))}
      </div>
      <Menu positioning="after-top">
        <MenuTrigger disableButtonEnhancement><Tooltip content="Add a slide" relationship="label"><Button className="pnx-slide-add" appearance="subtle" icon={<PnxAdd />} aria-label="Add a slide" /></Tooltip></MenuTrigger>
        <MenuPopover><MenuList style={{ maxHeight: '60vh', overflowY: 'auto' }}>
          {LAYOUTS.map((l, n) => <MenuItem key={l.name} className="pnx-layout" icon={<img alt="" src={layoutPicture(n, k.file.theme)} />} onClick={() => addSlide(k, n)}>{l.name}</MenuItem>)}
        </MenuList></MenuPopover>
      </Menu>
    </div>
  );
}

export function SlidesEditor(props: Props) {
  const [notes, setNotes] = useState(false);
  const [show, setShow] = useState<{ file: CanvasFile; at: number } | null>(null);
  return (
    <>
      <CanvasEditor
        {...props} mode="slides"
        left={(k) => (k.file.pages.length > 1 || k.page.items.length ? <Strip k={k} /> : null)}
        empty={(k) => (k.file.pages.length > 1 ? null : (
          <div className="pnx-canvas-empty cover">
            <strong>Nothing here yet</strong>
            <span className="quiet">Choose a first slide.</span>
            <div className="picks">
              {LAYOUTS.slice(0, 4).map((l, n) => <button key={l.name} type="button" className="pick" onClick={() => k.edit((p) => ({ ...p, name: l.name, items: l.make().length ? l.make() : [{ id: newId(), k: 'text', x: 92, y: 72, w: 400, h: 63, t: 'Text', fs: 48 }] }))}><span><img alt="" src={layoutPicture(n, k.file.theme)} /></span><span>{l.name}</span></button>)}
            </div>
          </div>
        ))}
        second={(k) => (
          <>
            <Menu positioning="below-start" checkedValues={{ theme: [themeOf(k.file).name] }}>
              <MenuTrigger disableButtonEnhancement><Tooltip content="Theme" relationship="label"><Button appearance="subtle" size="small" icon={<PnxPaintbrush />} aria-label="Theme" /></Tooltip></MenuTrigger>
              <MenuPopover><MenuList>
                {THEMES.map((t) => <MenuItemRadio key={t.name} name="theme" value={t.name} icon={<span className="pnx-theme" style={{ background: t.bg, color: t.ink, borderColor: t.accent }}>A</span>} onClick={() => k.set((f) => ({ ...f, theme: t.name }))}>{t.name}</MenuItemRadio>)}
              </MenuList></MenuPopover>
            </Menu>
            <Tooltip content="Speaker notes" relationship="label"><ToggleButton appearance="subtle" size="small" icon={<PnxNote />} checked={notes} aria-label="Speaker notes" onClick={() => setNotes((n) => !n)} /></Tooltip>
            <Tooltip content="Present" relationship="label"><Button appearance="subtle" size="small" icon={<PnxPlay />} aria-label="Present" onClick={() => setShow({ file: k.file, at: k.at })} /></Tooltip>
          </>
        )}
        under={(k) => notes && (
          <div className="pnx-notes">
            <Textarea resize="none" aria-label="Notes for this slide" placeholder="What you want to say. Only you see this while presenting." value={k.page.notes ?? ''} onChange={(_, d) => k.edit((p) => ({ ...p, notes: d.value || undefined }), `n${k.page.id}`)} />
          </div>
        )}
      />
      {show && <PresentCanvas title={props.title} file={show.file} at={show.at} onClose={() => setShow(null)} />}
    </>
  );
}

function Layers({ k }: { k: CanvasKit }) {
  const say = (i: Item) => i.name || i.t?.split('\n')[0] || { note: 'Note', text: 'Text', rect: 'Rectangle', ellipse: 'Ellipse', diamond: 'Diamond', tri: 'Triangle', frame: 'Artboard', pen: 'Drawing', line: 'Line', stamp: 'Stamp', image: 'Picture' }[i.k];
  return (
    <div className="pnx-layers" role="listbox" aria-label="Layers" aria-multiselectable="true">
      {[...k.page.items].reverse().map((i) => (
        <div key={i.id} role="option" aria-selected={k.sel.has(i.id)} tabIndex={0} className="layer" onClick={(e) => { k.select(e.ctrlKey || e.metaKey || e.shiftKey ? [...k.sel, i.id] : [i.id]); k.focus(); }} onKeyDown={(e) => { if (e.key === 'Enter') { k.select([i.id]); k.focus(); } }}>
          <span className={i.hide ? 'off' : undefined}>{say(i)}</span>
          <Button size="small" appearance="transparent" icon={i.lock ? <PnxLock /> : <PnxLockOpen />} aria-label={i.lock ? 'Unlock' : 'Lock'} aria-pressed={!!i.lock} onClick={(e) => { e.stopPropagation(); k.patch([i.id], { lock: i.lock ? undefined : 1 }); }} />
          <Button size="small" appearance="transparent" icon={i.hide ? <PnxEyeOff /> : <PnxEye />} aria-label={i.hide ? 'Show' : 'Hide'} aria-pressed={!!i.hide} onClick={(e) => { e.stopPropagation(); k.patch([i.id], { hide: i.hide ? undefined : 1 }); }} />
        </div>
      ))}
      {!k.page.items.length && <Caption1 className="quiet">Nothing on this page yet.</Caption1>}
    </div>
  );
}

export function DesignEditor(props: Props) {
  const [layers, setLayers] = useState(false);
  const [show, setShow] = useState<{ file: CanvasFile; at: number } | null>(null);
  const put = (k: CanvasKit, a: (typeof ARTBOARDS)[number]) => {
    const b = around(k.page.items.map(boxOf));
    k.add(artboardItems(a, b ? b.x + b.w + 80 : 0, b ? b.y : 0));
    k.select([]);
    requestAnimationFrame(() => k.fit());
  };
  return (
    <>
      <CanvasEditor
        {...props} mode="design"
        left={(k) => layers && <Layers k={k} />}
        empty={(k) => (
          <div className="pnx-canvas-empty">
            <strong>Nothing here yet</strong>
            <span className="quiet">Choose a first artboard.</span>
            <div className="picks">
              {ARTBOARDS.map((a) => <button key={a.name} type="button" className="pick" onClick={() => put(k, a)}><span><img alt="" src={svgDataUrl(svgOf({ v: 1, size: [a.w, a.h], theme: 'Paper', pages: [{ id: '1', name: '', items: a.make(0, 0) }] }, 0))} /></span><span>{a.name}</span></button>)}
            </div>
          </div>
        )}
        more={(k) => (
          <Menu>
            <MenuTrigger disableButtonEnhancement><MenuItem icon={<PnxFrame />}>Artboard</MenuItem></MenuTrigger>
            <MenuPopover><MenuList>{ARTBOARDS.map((a) => <MenuItem key={a.name} secondaryContent={`${a.w} × ${a.h}`} onClick={() => put(k, a)}>{a.name}</MenuItem>)}</MenuList></MenuPopover>
          </Menu>
        )}
        second={(k) => (
          <>
            <Tooltip content="Layers" relationship="label"><ToggleButton appearance="subtle" size="small" icon={<PnxBoard />} checked={layers} aria-label="Layers" onClick={() => setLayers((l) => !l)} /></Tooltip>
            <Tooltip content="Present" relationship="label"><Button appearance="subtle" size="small" icon={<PnxPlay />} aria-label="Present" disabled={!k.page.items.length} onClick={() => setShow({ file: k.file, at: k.at })} /></Tooltip>
          </>
        )}
      />
      {show && <PresentCanvas title={props.title} file={show.file} at={show.at} onClose={() => setShow(null)} />}
    </>
  );
}

/** One after another, over everything. Arrows, space, a click or a swipe turn them; N shows the notes. */
export function PresentCanvas({ title, file, at: first, onClose }: { title: string; file: CanvasFile; at: number; onClose: () => void }) {
  const slides = useMemo(() => showing(file, first), [file, first]);
  const [at, setAt] = useState(file.size ? first : 0);
  const [notes, setNotes] = useState(false);
  const [quiet, setQuiet] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const down = useRef<{ x: number; y: number } | null>(null);
  const { targetDocument } = useFluent();
  const last = slides.length - 1;
  const go = (n: number) => setAt(Math.max(0, Math.min(last, n)));
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    root.current?.focus();
    return () => before?.focus?.();
  }, []);
  // The bar goes when nothing has moved for a while, and comes back when something does.
  const still = useRef(0);
  const stir = () => {
    setQuiet(false);
    window.clearTimeout(still.current);
    still.current = window.setTimeout(() => setQuiet(true), 2500);
  };
  useEffect(() => { stir(); return () => window.clearTimeout(still.current); }, []);
  const now = slides[at]!;
  return createPortal(
    <div
      ref={root} className={`pnx-show${quiet ? ' quiet' : ''}`} role="dialog" aria-modal="true" aria-label={`Presenting ${title}`} tabIndex={-1} onPointerMove={stir}
      onKeyDown={(e) => {
        const button = (e.target as HTMLElement).closest('button');
        if (e.key === 'Escape') onClose();
        else if (['ArrowRight', 'ArrowDown', 'PageDown'].includes(e.key) || (e.key === ' ' && !button)) go(at + 1);
        else if (['ArrowLeft', 'ArrowUp', 'PageUp'].includes(e.key)) go(at - 1);
        else if (e.key === 'Home') go(0);
        else if (e.key === 'End') go(last);
        else if (e.key.toLowerCase() === 'n') setNotes((n) => !n);
        else return;
        e.preventDefault();
        e.stopPropagation();
      }}
    >
      <div
        className="stage" onPointerDown={(e) => { down.current = { x: e.clientX, y: e.clientY }; }}
        onPointerUp={(e) => {
          const from = down.current;
          down.current = null;
          if (!from) return;
          const dx = e.clientX - from.x;
          if (Math.abs(dx) > 50) go(at + (dx < 0 ? 1 : -1));
          else if (Math.abs(dx) < 6) go(at + (e.clientX < window.innerWidth / 3 ? -1 : 1));
        }}
      ><img key={at} className="pnx-reply-in" alt={now.name || `${at + 1} of ${slides.length}`} src={svgDataUrl(now.svg)} draggable={false} /></div>
      {notes && <div className="said">{now.notes || 'No notes for this one.'}</div>}
      <div className="foot">
        <Caption1 className="name">{title}</Caption1>
        {file.size && <Tooltip content="Notes (N)" relationship="label"><ToggleButton appearance="subtle" icon={<PnxNote />} checked={notes} aria-label="Notes" onClick={() => setNotes((n) => !n)} /></Tooltip>}
        <Tooltip content="Back" relationship="label"><Button appearance="subtle" icon={<PnxChevronLeft />} disabled={!at} onClick={() => go(at - 1)} /></Tooltip>
        <Caption1>{at + 1} of {slides.length}</Caption1>
        <Tooltip content="Next" relationship="label"><Button appearance="subtle" icon={<PnxChevronRight />} disabled={at === last} onClick={() => go(at + 1)} /></Tooltip>
        <Tooltip content="Stop presenting (Esc)" relationship="label"><Button appearance="subtle" icon={<PnxDismiss />} onClick={onClose} /></Tooltip>
      </div>
    </div>,
    (targetDocument ?? document).querySelector('.fui-FluentProvider') ?? document.body,
  );
}
