/* Home: a desk with your things on it, and a place to put the next one.
 *
 * Direction chosen by the user on 2026-12-17 from three drawn ones (Page, Liquid, Desk). The tiles
 * are solid colour with ink on them; pressing one opens it, and the tile becomes the head of what it
 * opened (lib/morph.ts, openInto). */
import { createContext, useContext, useEffect, useMemo, useRef, useState, type AnimationEvent as ReactAnimationEvent, type CSSProperties } from 'react';
import { Menu, MenuDivider, MenuGroup, MenuGroupHeader, MenuItem, MenuList, MenuPopover, Tooltip, useAnnounce } from '@fluentui/react-components';
import { PnxPin, PnxPinFilled, PnxPinOff } from '@primnox/ui';
import { ago } from '../../lib/ago';
import { api, type ArtifactRow, type CalendarEvent, type CodeSessionRow, type Todo, type WorkspaceRow } from '../../lib/crs';
import { openInto, tradePlaces } from '../../lib/morph';
import { IS_WEB } from '../../lib/platform';
import { useMinute } from '../../lib/useMinute';
import { ArtifactThumb } from '../ArtifactThumb';
import { useReplyMarks } from '../data/replyMarks';
import { seedOf, TileSkin } from '../liquid/Skin';
import { COLOURS, dress, INK, prefer } from './colours';
import { DeskArt } from './DeskArt';
import { Motif } from './Motif';
import { placeOf, togglePin, trade, useDeskPins } from './pins';
import { Rolling } from './Rolling';
import { Scene } from './Scene';
import { inkOf } from './age';
import { inOrder, useDeskFirst } from './first';
import { arrange, newsOf, pinKey, STARTERS, type ChatRow, type Thing } from './things';
import { designMissing } from './tiles';
import { useTileDrag } from './useTileDrag';

export type DeskActions = {
  chats: ChatRow[];
  /** Resolves once the chat is on screen. */
  openChat: (id: string) => Promise<unknown>;
  openFile: (id: string) => void;
  openCode: (id: string) => void;
  openNote: (id: string) => void;
  go: (view: 'code' | 'study' | 'calendar' | 'library' | 'todo') => void;
};
/** Given by the app; without it (a test, an incognito chat) Home is the box alone. */
export const DeskContext = createContext<DeskActions | null>(null);

type Found = { files: ArtifactRow[]; code: CodeSessionRow[]; notes: WorkspaceRow[]; events: CalendarEvent[]; todos: Todo[] };
// Shown again at once when you come back; looked up afresh behind it.
let last: Found | null = null;

function useFound(chats: ChatRow[]): Found | null {
  const [found, setFound] = useState<Found | null>(last);
  const newest = chats[0] ? `${chats[0].id}${chats[0].updated_at}` : '';
  useEffect(() => {
    let live = true;
    const now = new Date();
    const week = new Date(now.getTime() + 7 * 86_400_000);
    // One that can't be had leaves its tiles off; it never empties the desk.
    const or = <T, R>(p: Promise<T>, pick: (v: T) => R[] | undefined) => p.then((v) => pick(v) ?? [], () => [] as R[]);
    const look = () =>
      void Promise.all([
        or(api.artifacts(), (r) => r.artifacts),
        IS_WEB ? [] : or(api.codeSessions(), (r) => r.sessions),
        or(api.workspaces(), (r) => r.workspaces),
        or(api.calendarEvents(now, week), (r) => r.events),
        IS_WEB ? [] : or(api.todos(), (r) => r.open),
      ]).then(([files, code, notes, events, todos]) => {
        last = { files, code, notes, events, todos };
        if (live) setFound(last);
      });
    look();
    // A session at work changes what its tile says while you look at it.
    const t = window.setInterval(() => document.visibilityState === 'visible' && last?.code.some((s) => s.activity === 'working') && look(), 5000);
    return () => {
      live = false;
      window.clearInterval(t);
    };
  }, [newest]);
  return found;
}

/* What can be recognised from a glance; the rest (code, a diagram) gets its colour's drawing. */
const PICTURED = ['html', 'svg', 'slides', 'design', 'board', 'markdown', 'sheet'];

function Picture({ thing, big }: { thing: Thing; big: boolean }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [at, setAt] = useState<{ w: number; h: number } | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => setAt({ w: Math.round(el.clientWidth), h: Math.round(el.clientHeight) }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  // Words and figures at a size you can read on the desk, not a page seen from far off.
  const near = thing.file?.kind === 'markdown' || thing.file?.kind === 'sheet' ? (big ? 1.9 : 1.4) : 1;
  return (
    <span ref={ref} className="pnx-tile-picture" data-of={thing.file?.kind} aria-hidden="true">
      {at && at.w > 160 && at.h > 60 && thing.file && (
        <span style={{ display: 'block', width: at.w / near, height: at.h / near, zoom: near }}>
          <ArtifactThumb id={thing.id} kind={thing.file.kind} version={thing.file.version} title={thing.title} width={Math.floor(at.w / near)} height={Math.floor(at.h / near)} />
        </span>
      )}
    </span>
  );
}

/** The drawing on a tile: what the model chose when it designed the tile (a picture of its topic,
 *  mostly), else the colour's own pattern until it has. */
function Art({ thing, colour }: { thing: Thing; colour: string }) {
  const drawn = thing.tile?.drawing;
  if (drawn === 'none') return null;
  if (drawn && 'motif' in drawn) return <Motif name={drawn.motif} className="pnx-tile-art pnx-tile-scene" />;
  if (drawn && 'scene' in drawn) return <Scene name={drawn.scene} className="pnx-tile-art pnx-tile-scene" />;
  return <DeskArt seed={thing.key} drawn={drawn && 'pattern' in drawn ? drawn.pattern : (COLOURS as readonly string[]).indexOf(colour)} />;
}

export function Desk({ onStart, onHint }: { onStart: (text: string) => void; onHint?: (text: string | null) => void }) {
  const desk = useContext(DeskContext);
  const found = useFound(desk?.chats ?? []);
  // "2m ago" and "48 min" stay true while you look at them.
  const minute = useMinute();
  const pinned = useDeskPins();
  const first = useDeskFirst();
  const things = useMemo(
    () => (desk && found ? arrange({ chats: desk.chats, ...found }, (ms) => ago(ms, minute), { starters: inOrder(IS_WEB ? STARTERS.filter((s) => s.id !== 'code') : STARTERS, first), now: new Date(minute), pinned }) : []),
    [desk, found, minute, pinned, first],
  );
  // A chat you left while it was answering says so, and then that it has (data/replyMarks.ts).
  const marks = useReplyMarks();
  /* The chat being folded back into its tile (lib/morph.ts, foldInto): that tile is already
     arriving, and rising in as well made it land twice. Asked once, as the desk appears. */
  const [landing] = useState(() => document.documentElement.dataset.pnxFold);
  useEffect(() => () => onHint?.(null), [onHint]);
  const colours = useMemo(() => {
    for (const t of things) if (t.tile?.colour !== undefined) prefer(t.key, t.tile.colour);
    // A starter wears whatever is left over, unless you gave it a place of its own.
    return dress(things.map((t) => t.key), (k) => !k.startsWith('start-') || placeOf(pinned.pins, k) !== undefined);
  }, [things, pinned]);
  // Chats from before tiles were designed get one, once (tiles.ts).
  const undesigned = things.filter((t) => t.kind === 'chat' && !t.tile).map((t) => t.id).join(' ');
  useEffect(() => {
    if (undesigned) void designMissing(undesigned.split(' '));
  }, [undesigned]);

  const board = useRef<HTMLUListElement>(null);
  /* A tile arrives, and its line draws itself, once. When tiles trade places the browser takes some of
     them out of the page and puts them back, which began both again for the whole desk. */
  const arrived = (e: ReactAnimationEvent<HTMLLIElement>) => {
    if (e.animationName === 'pnx-tile-in') e.currentTarget.dataset.landed = '';
    if (e.animationName === 'pnx-draw') e.currentTarget.dataset.drawn = '';
  };
  const { announce } = useAnnounce();
  const [menu, setMenu] = useState<{ key: string; x: number; y: number } | null>(null);
  const order = things.map(pinKey);
  const news = () => newsOf({ chats: desk?.chats ?? [], ...found! }, new Date(minute));
  const slotAt = (i: number) => board.current?.querySelectorAll<HTMLElement>('.pnx-slot')[i];
  /** `letGo`: what puts a carried tile down, in the same moment as it gets its new place. */
  const move = (from: number, to: number, letGo?: () => void) => {
    // Both keep the colours they have: a starter's would otherwise stay behind at its old place.
    for (const i of [from, to]) if (things[i].kind === 'start') prefer(things[i].key, (COLOURS as readonly string[]).indexOf(colours[i]));
    tradePlaces([slotAt(from), slotAt(to)], () => {
      letGo?.();
      trade(order, news(), from, to);
    });
    announce(`${things[from].title} and ${things[to].title} traded places. ${things[from].title} is pinned.`);
  };
  /* The drop beside the message box takes a little of the colour being pointed at, as anything glossy
     would (desk.css, "The drop catches"). Straight on the element: nothing is drawn again for it. */
  const caught = (from: EventTarget | null) => {
    const home = board.current?.closest<HTMLElement>('.pnx-desk');
    const colour = from instanceof Element ? from.closest<HTMLElement>('.pnx-tile')?.style.getPropertyValue('--pnx-thing') : '';
    if (!home) return;
    if (colour) home.style.setProperty('--pnx-catch', colour);
    home.toggleAttribute('data-catching', !!colour);
  };
  const pin = (i: number) => togglePin(order, news(), i);
  const pickUp = useTileDrag(board, move);
  if (!desk) return null;

  const open = (t: Thing, tile: HTMLElement) => {
    if (t.starts?.text) onStart(t.starts.text);
    else if (t.starts?.view) desk.go(t.starts.view);
    else if (t.kind === 'chat') void openInto(tile, '.pnx-cover', () => desk.openChat(t.id));
    else if (t.kind === 'file') desk.openFile(t.id);
    else if (t.kind === 'code') desk.openCode(t.id);
    else if (t.kind === 'note') desk.openNote(t.id);
    else desk.go(t.kind === 'todo' ? 'todo' : 'calendar');
  };
  return (
    <>
    <ul ref={board} className="pnx-board" aria-label="On your desk" data-ready={found ? '' : undefined} onPointerDown={pickUp} onPointerOver={(e) => caught(e.target)} onPointerLeave={() => caught(null)} onFocus={(e) => caught(e.target)} onBlur={() => caught(null)}>
      {things.map((t, i) => {
        const mark = t.kind === 'chat' || t.kind === 'file' ? marks.get(t.key) : undefined;
        const working = t.live === 'working' || mark === 'writing';
        const hint = t.starts?.hint;
        const isPinned = placeOf(pinned.pins, pinKey(t)) !== undefined;
        return (
          <li key={t.key} className="pnx-slot" data-slot={i} data-pinned={isPinned ? '' : undefined} onAnimationEnd={arrived} style={landing === t.key ? { animation: 'none' } : { animationDelay: `${i * 45}ms` }}>
            <button
              type="button"
              className="pnx-tile"
              data-kind={t.kind}
              data-thing={t.key}
              data-working={working ? '' : undefined}
              data-designed={t.tile ? '' : undefined}
              data-big={t.big || t.tile?.big ? '' : undefined}
              style={{ backgroundColor: colours[i], color: INK, '--pnx-thing': colours[i], '--pnx-ink-left': isPinned ? 1 : inkOf(t.at, minute) } as CSSProperties}
              onClick={(e) => open(t, e.currentTarget)}
              onContextMenu={(e) => {
                e.preventDefault();
                // The context-menu key gives no pointer: open at the tile's own corner.
                const r = e.currentTarget.getBoundingClientRect();
                const fromKey = e.clientX === 0 && e.clientY === 0;
                setMenu({ key: t.key, x: fromKey ? r.left + 24 : e.clientX, y: fromKey ? r.top + 48 : e.clientY });
              }}
              onPointerEnter={hint ? (e) => e.pointerType !== 'touch' && onHint?.(hint) : undefined}
              onPointerLeave={hint ? () => onHint?.(null) : undefined}
              onFocus={hint ? () => onHint?.(hint) : undefined}
              onBlur={hint ? () => onHint?.(null) : undefined}
            >
              <TileSkin colour={colours[i]} seed={seedOf(t.key)} stirs />
              {i < 2 && t.file && PICTURED.includes(t.file.kind) ? <Picture thing={t} big={i === 0} /> : <Art thing={t} colour={colours[i]} />}
              <span className="pnx-tile-title" id={`pnx-on-desk-${i}`}>{t.title}</span>
              {t.big ? <Rolling className="pnx-tile-big" text={t.big} /> : t.tile?.big && <span className="pnx-tile-big">{t.tile.big}</span>}
              <span className="pnx-tile-line">
                {working && <i className="pnx-tile-live" aria-hidden="true" />}
                {mark === 'writing' ? 'Writing now' : mark === 'new' ? 'New reply' : t.line}
              </span>
            </button>
            <Tooltip content={isPinned ? 'Unpin' : 'Pin here'} relationship="inaccessible">
              <button type="button" className="pnx-tile-pin" aria-label="Pin here" aria-describedby={`pnx-on-desk-${i}`} aria-pressed={isPinned} onClick={() => pin(i)}>
                {isPinned ? <PnxPinFilled fontSize={16} className="pnx-pop" /> : <PnxPin fontSize={16} />}
              </button>
            </Tooltip>
          </li>
        );
      })}
    </ul>
    {(() => {
      const i = menu ? things.findIndex((t) => t.key === menu.key) : -1;
      if (!menu || i < 0) return null;
      const at = { x: menu.x, y: menu.y, left: menu.x, top: menu.y, right: menu.x, bottom: menu.y, width: 0, height: 0 } as DOMRect;
      const isPinned = placeOf(pinned.pins, order[i]) !== undefined;
      return (
        <Menu open onOpenChange={(_, d) => !d.open && setMenu(null)} positioning={{ target: { getBoundingClientRect: () => at }, position: 'below', align: 'start' }}>
          <MenuPopover>
            <MenuList>
              <MenuItem icon={isPinned ? <PnxPinOff /> : <PnxPin />} onClick={() => pin(i)}>{isPinned ? 'Unpin' : 'Pin here'}</MenuItem>
              <MenuDivider />
              <MenuGroup>
                <MenuGroupHeader>Trade places with</MenuGroupHeader>
                {things.map((t, to) => (to === i ? null : <MenuItem key={t.key} onClick={() => move(i, to)}>{t.title}</MenuItem>))}
              </MenuGroup>
            </MenuList>
          </MenuPopover>
        </Menu>
      );
    })()}
    </>
  );
}
