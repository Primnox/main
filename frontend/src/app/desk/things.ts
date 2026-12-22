/* What lies on the desk: the newest of your chats, files, Code sessions and notes, and what is
 * next in the calendar, and the questions due from your lessons. All real; a desk with room left over offers things to start instead. */
import type { ArtifactRow, CalendarEvent, CodeSessionRow, ReviewOverview, WorkspaceRow } from '../../lib/crs';
import type { DeskPins } from './pins';
import { readTile, type DeskTile } from './tiles';

export type ChatRow = { id: string; title: string; updated_at?: number | null; turn_count?: number; incognito?: boolean; tile?: unknown };

export type Thing = {
  key: string;
  kind: 'chat' | 'file' | 'code' | 'event' | 'note' | 'review' | 'start';
  id: string;
  title: string;
  /** The line at the tile's foot. */
  line?: string;
  /** One figure to read from across the room: the minutes to something that is nearly here. */
  big?: string;
  at: number;
  /** A file's kind and version, for its picture. */
  file?: { kind: string; version: number; conversationId: string };
  live?: 'working' | 'waiting' | 'failed' | null;
  /** How the model designed a chat's tile (tiles.ts); absent, the desk's own look. */
  tile?: DeskTile;
  /** What a starter writes in the box (`hint` shows there while you point at it), or the screen it opens. */
  starts?: { text?: string; hint?: string; view?: 'code' | 'study' | 'calendar' | 'library' };
};

export const SLOTS = 5;

export const STARTERS: Thing[] = [
  { key: 'start-plan', kind: 'start', id: 'plan', title: 'Plan something', line: 'A trip, a week, a budget', at: 0, starts: { text: 'Plan ', hint: 'Plan a weekend by the sea…' } },
  { key: 'start-make', kind: 'start', id: 'make', title: 'Make a file', line: 'Slides, a sheet, a document', at: 0, starts: { text: 'Make a presentation about ', hint: 'Make a presentation about…' } },
  { key: 'start-code', kind: 'start', id: 'code', title: 'Work on code', line: 'Open a folder and say what to change', at: 0, starts: { view: 'code' } },
  { key: 'start-learn', kind: 'start', id: 'learn', title: 'Learn a topic', line: 'Drawn while it is explained', at: 0, starts: { view: 'study' } },
  { key: 'start-day', kind: 'start', id: 'day', title: 'See your week', line: 'Events and reminders', at: 0, starts: { view: 'calendar' } },
];

const base = (folder: string) => folder.replace(/[\\/]+$/, '').split(/[\\/]/).pop() || folder;

const clock = (d: Date) => d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });

/** An event within the hour counts down, then says "Now" until it is over. */
export function eventBig(e: CalendarEvent, now = new Date()): string | undefined {
  if (e.all_day) return undefined;
  const mins = Math.ceil((new Date(e.start).getTime() - now.getTime()) / 60_000);
  if (mins > 60) return undefined;
  if (mins > 0) return `${mins} min`;
  return now.getTime() < new Date(e.end).getTime() ? 'Now' : undefined;
}

export function eventLine(e: CalendarEvent, now = new Date()): string {
  const start = new Date(e.start);
  if (eventBig(e, now) === 'Now') return `Until ${clock(new Date(e.end))}${e.location ? `, ${e.location}` : ''}`;
  const day = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((day(start) - day(now)) / 86_400_000);
  const when = days <= 0 ? 'Today' : days === 1 ? 'Tomorrow' : start.toLocaleDateString(undefined, { weekday: 'long' });
  const time = e.all_day ? '' : ` at ${clock(start)}`;
  return `${when}${time}${e.location ? `, ${e.location}` : ''}`;
}

/** A chat, as the model designed its tile when it has: its headline, and its line before the time. */
function chatThing(c: ChatRow, when: string, at: number): Thing {
  const tile = readTile(c.tile);
  if (!tile) return { key: c.id, kind: 'chat', id: c.id, title: c.title, line: when, at };
  return { key: c.id, kind: 'chat', id: c.id, title: tile.headline, line: tile.line ? `${tile.line} · ${when}` : when, at, tile };
}

const doing = { working: 'Working now', waiting: 'Waiting for your answer', failed: 'Stopped with an error' } as const;

/** What a thing is pinned as. The next event is pinned as that, whichever it is by then. */
export const pinKey = (t: Thing): string => (t.kind === 'event' ? 'event' : t.key);

const SCRIPTS = new Set(['node', 'python', 'shell']);
/** What Study wants to ask today. */
export type Due = Pick<ReviewOverview, 'due' | 'about'>;
type Lying = { chats: ChatRow[]; files: ArtifactRow[]; code: CodeSessionRow[]; notes: WorkspaceRow[]; events: CalendarEvent[]; due?: Due | null };

/** "Merge sort, Stacks and 2 more": what a round of review is about. */
export function aboutLine(about: readonly string[]): string {
  if (about.length <= 3) return about.join(', ');
  return `${about.slice(0, 2).join(', ')} and ${about.length - 2} more`;
}

function reviewThing(due: Due | null | undefined): Thing | null {
  if (!due?.due) return null;
  const title = `${due.due} question${due.due === 1 ? '' : 's'} to review`;
  return { key: 'review', kind: 'review', id: 'review', title, line: aboutLine(due.about), at: 0, tile: { headline: title, drawing: { scene: 'lessons' } } };
}

const nextEvent = (events: readonly CalendarEvent[], now: Date): CalendarEvent | undefined =>
  events
    .filter((e) => new Date(e.end).getTime() >= now.getTime() || e.all_day)
    .sort((a, b) => a.start.localeCompare(b.start))[0];

/** The newest thing that happened, in a word. While it is the same nothing on the desk moves by
 *  itself after you have moved something (pins.ts, Settled). */
export const newsOf = ({ chats, files, code, notes, events, due }: Lying, now = new Date()): string =>
  `${Math.max(0, ...[...chats.filter((c) => !c.incognito && (c.turn_count ?? 0) > 0), ...files, ...code, ...notes].map((x) => x.updated_at ?? 0))} ${nextEvent(events, now)?.id ?? ''}${due?.due ? ' review' : ''}`;

/** Newest first, but never a desk of one kind while there is something else to show. What you pinned
 *  is in its place; the rest is arranged around it. */
export function arrange(
  { chats, files, code, notes, events, due }: Lying,
  ago: (ms: number) => string,
  { starters = STARTERS, now = new Date(), pinned }: { starters?: Thing[]; now?: Date; pinned?: DeskPins } = {},
): Thing[] {
  // A chat that made a file is shown as that file: it is what you would recognise.
  const byChat = new Map<string, ArtifactRow>();
  for (const f of [...files].sort((a, b) => b.updated_at - a.updated_at)) if (!byChat.has(f.conversation_id)) byChat.set(f.conversation_id, f);
  // One with a file in it is something to come back to, though nothing was said in it.
  const kept = chats.filter((c) => !c.incognito && ((c.turn_count ?? 0) > 0 || byChat.has(c.id)));
  const things: Thing[] = [
    ...kept.map((c): Thing => {
      const f = byChat.get(c.id);
      const at = Math.max(c.updated_at ?? 0, f?.updated_at ?? 0);
      return f
        ? { key: c.id, kind: 'file', id: f.id, title: f.title, line: ago(at), at, file: { kind: f.kind, version: f.current_version, conversationId: c.id } }
        : chatThing(c, ago(at), at);
    }),
    ...code.filter((s) => s.turn_count > 0).map((s): Thing => ({
      key: s.id, kind: 'code', id: s.id, title: s.title, line: `${base(s.folder)}, ${s.activity ? doing[s.activity].toLowerCase() : ago(s.updated_at)}`, at: s.updated_at, live: s.activity,
    })),
    // A script is how something in a chat was made, and the chat is here already.
    ...notes.filter((n) => !SCRIPTS.has(n.kind)).map((n): Thing => ({ key: n.id, kind: 'note', id: n.id, title: n.title, line: ago(n.updated_at), at: n.updated_at })),
  ].sort((a, b) => Number(!!b.live) - Number(!!a.live) || b.at - a.at);

  const next = nextEvent(events, now);
  const event: Thing | null = next ? { key: next.id, kind: 'event', id: next.id, title: next.title, line: eventLine(next, now), big: eventBig(next, now), at: 0 } : null;

  const review = reviewThing(due);

  const places: (Thing | undefined)[] = Array.from({ length: SLOTS });
  const all = [...things, ...(event ? [event] : []), ...(review ? [review] : []), ...starters];
  const hold = (place: number, key: string) => {
    const t = all.find((x) => pinKey(x) === key);
    if (t && !places[place] && !places.includes(t)) places[place] = t;
  };
  for (const [place, key] of Object.entries(pinned?.pins ?? {})) hold(Number(place), key);
  // Just moved, and nothing new since: everything else is where it was, whatever the rules below
  // would now choose. Pinning a chat makes room for one more of them, and it came in at once.
  if (pinned?.settled?.was === newsOf({ chats, files, code, notes, events, due }, now)) for (const [key, place] of Object.entries(pinned.settled.at)) hold(place, key);
  const held = places.filter((t): t is Thing => !!t);
  const showEvent = !!event && !held.includes(event) && held.length < SLOTS;
  const showReview = !!review && !held.includes(review) && held.length + (showEvent ? 1 : 0) < SLOTS;

  // Counted without what is pinned: two pinned chats must not keep the newest ones off.
  const free = things.filter((t) => !held.includes(t));
  const room = SLOTS - held.length - (showEvent ? 1 : 0) - (showReview ? 1 : 0);
  const picked: Thing[] = [];
  const count = (k: Thing['kind']) => picked.filter((t) => t.kind === k).length;
  for (const t of free) if (picked.length < room && count(t.kind) < 2) picked.push(t);
  for (const t of free) if (picked.length < room && !picked.includes(t)) picked.push(t);
  picked.sort((a, b) => things.indexOf(a) - things.indexOf(b));
  const hasCode = count('code') > 0 || held.some((t) => t.kind === 'code');
  for (const t of starters) if (picked.length < room && !held.includes(t) && !(t.id === 'code' && hasCode) && !(t.id === 'day' && next) && !(t.id === 'learn' && review)) picked.push(t);

  const put = (t: Thing, from = 0) => {
    let place = places.findIndex((p, i) => i >= from && !p);
    if (place < 0) place = places.findIndex((p) => !p);
    if (place >= 0) places[place] = t;
  };
  // The next event is by the clock, not by how new it is: the fourth place, or the nearest after it.
  if (showEvent) put(event, 3);
  // Waiting on you, but not the newest thing: the last place.
  if (showReview) put(review, SLOTS - 1);
  picked.forEach((t) => put(t));
  // Fewer than five things (the web has no Code to offer): no gaps.
  return places.filter((t): t is Thing => !!t);
}
