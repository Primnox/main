/* Home: a desk with your things on it, and a place to put the next one.
 *
 * Direction chosen by the user on 2026-12-17 from three drawn ones (Page, Liquid, Desk). The tiles
 * are solid colour with ink on them; pressing one opens it, and the tile becomes the head of what it
 * opened (lib/morph.ts, openInto). */
import { createContext, useContext, useEffect, useMemo, useRef, useState } from 'react';
import { ago } from '../../lib/ago';
import { api, type ArtifactRow, type CalendarEvent, type CodeSessionRow, type WorkspaceRow } from '../../lib/crs';
import { openInto } from '../../lib/morph';
import { IS_WEB } from '../../lib/platform';
import { ArtifactThumb } from '../ArtifactThumb';
import { COLOURS, dress, INK, prefer } from './colours';
import { DeskArt } from './DeskArt';
import { Motif } from './Motif';
import { Scene } from './Scene';
import { arrange, STARTERS, type ChatRow, type Thing } from './things';
import { designMissing } from './tiles';

export type DeskActions = {
  chats: ChatRow[];
  /** Resolves once the chat is on screen. */
  openChat: (id: string) => Promise<unknown>;
  openFile: (id: string) => void;
  openCode: (id: string) => void;
  openNote: (id: string) => void;
  go: (view: 'code' | 'study' | 'calendar' | 'library') => void;
};
/** Given by the app; without it (a test, an incognito chat) Home is the box alone. */
export const DeskContext = createContext<DeskActions | null>(null);

type Found = { files: ArtifactRow[]; code: CodeSessionRow[]; notes: WorkspaceRow[]; events: CalendarEvent[] };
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
      ]).then(([files, code, notes, events]) => {
        last = { files, code, notes, events };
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

export function Desk({ onStart }: { onStart: (text: string) => void }) {
  const desk = useContext(DeskContext);
  const found = useFound(desk?.chats ?? []);
  const things = useMemo(
    () => (desk && found ? arrange({ chats: desk.chats, ...found }, (ms) => ago(ms), { starters: IS_WEB ? STARTERS.filter((s) => s.id !== 'code') : STARTERS }) : []),
    [desk, found],
  );
  const colours = useMemo(() => {
    for (const t of things) if (t.tile?.colour !== undefined) prefer(t.key, t.tile.colour);
    return dress(things.map((t) => t.key), (k) => !k.startsWith('start-'));
  }, [things]);
  // Chats from before tiles were designed get one, once (tiles.ts).
  const undesigned = things.filter((t) => t.kind === 'chat' && !t.tile).map((t) => t.id).join(' ');
  useEffect(() => {
    if (undesigned) void designMissing(undesigned.split(' '));
  }, [undesigned]);
  if (!desk) return null;

  const open = (t: Thing, tile: HTMLElement) => {
    if (t.starts?.text) onStart(t.starts.text);
    else if (t.starts?.view) desk.go(t.starts.view);
    else if (t.kind === 'chat') void openInto(tile, '.pnx-cover', () => desk.openChat(t.id));
    else if (t.kind === 'file') desk.openFile(t.id);
    else if (t.kind === 'code') desk.openCode(t.id);
    else if (t.kind === 'note') desk.openNote(t.id);
    else desk.go('calendar');
  };
  return (
    <ul className="pnx-board" aria-label="On your desk" data-ready={found ? '' : undefined}>
      {things.map((t, i) => (
        <li key={t.key} className="pnx-slot" data-slot={i} style={{ animationDelay: `${i * 45}ms` }}>
          <button type="button" className="pnx-tile" data-kind={t.kind} data-designed={t.tile ? '' : undefined} style={{ backgroundColor: colours[i], color: INK }} onClick={(e) => open(t, e.currentTarget)}>
            {i < 2 && t.file && PICTURED.includes(t.file.kind) ? <Picture thing={t} big={i === 0} /> : i !== 2 && <Art thing={t} colour={colours[i]} />}
            <span className="pnx-tile-title">{t.title}</span>
            {t.tile?.big && <span className="pnx-tile-big">{t.tile.big}</span>}
            <span className="pnx-tile-line">
              {t.live === 'working' && <i className="pnx-tile-live" aria-hidden="true" />}
              {t.line}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
