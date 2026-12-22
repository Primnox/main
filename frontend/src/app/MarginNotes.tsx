/* Notes you write beside a reply, next to the words they are about. In your hand: these are yours, and
 * the model never reads them (backend chat/margin.py). They are kept with the chat.
 *
 * With room beside the column a note stands there, level with its words, one below another where they
 * would meet. Without, a small pencil stands at the line's end and opens it. A note is never lost from
 * sight: when its words can't be found as they were, it stands at the top of its reply. */
import '@fontsource/patrick-hand/400.css';
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react';
import { Button, Tooltip } from '@fluentui/react-components';
import { PnxDelete16, PnxEdit16 } from '@primnox/ui';
import { api, errorText, type MarginNote } from '../lib/crs';
import { rangeOfPlace, type Mark } from '../lib/marks';
import { isComposing } from '../lib/keys';
import { offerUndo } from './undo';

export type NoteDraft = { turn: string; place: Mark };
export type Margin = {
  notes: MarginNote[];
  add: (d: NoteDraft, text: string) => Promise<MarginNote>;
  change: (id: string, text: string) => Promise<void>;
  remove: (n: MarginNote) => Promise<void>;
};

/** The notes of the chat on screen. An incognito chat has none and can have none. */
export function useMargin(chatId: string | null, incognito: boolean): Margin {
  const [notes, setNotes] = useState<MarginNote[]>([]);
  const chat = useRef(chatId);
  chat.current = chatId;
  useEffect(() => {
    setNotes([]);
    if (!chatId || incognito) return undefined;
    let live = true;
    api.marginNotes(chatId).then((r) => live && setNotes(Array.isArray(r?.notes) ? r.notes : []), () => undefined);
    return () => {
      live = false;
    };
  }, [chatId, incognito]);
  const add = useCallback(async (d: NoteDraft, text: string) => {
    const at = chat.current;
    const n = await api.addMarginNote(d.turn, { ...d.place, text });
    if (chat.current === at) setNotes((l) => [...l, n]);
    return n;
  }, []);
  const change = useCallback(async (id: string, text: string) => {
    const n = await api.changeMarginNote(id, text);
    setNotes((l) => l.map((x) => (x.id === id ? n : x)));
  }, []);
  const remove = useCallback(async (n: MarginNote) => {
    await api.deleteMarginNote(n.id);
    setNotes((l) => l.filter((x) => x.id !== n.id));
    offerUndo('Note deleted.', () => add({ turn: n.turn_id, place: { at: n.at, size: n.size, of: n.of } }, n.text));
  }, [add]);
  return { notes, add, change, remove };
}

const DRAFT = 'draft';
const GAP = 10;
/** Room beside the column for a note, the map of the chat, and air around both. */
const MARGIN_ROOM = 248;
const COLUMN = 760;

export function MarginNotes({ scroller, margin, draft, onDraft, open, onOpen }: {
  scroller: RefObject<HTMLElement>;
  margin: Margin;
  /** A note being started. */
  draft: NoteDraft | null;
  onDraft: (d: NoteDraft | null) => void;
  /** The one whose words were pressed. */
  open: string | null;
  onOpen: (id: string | null) => void;
}) {
  const layer = useRef<HTMLDivElement>(null);
  const [tops, setTops] = useState<Record<string, { y: number; loose: boolean }>>({});
  const { notes } = margin;
  /* Beside the column of messages, whatever else is open: a panel takes from this, not from the window.
     Measured with the places below, once the box around this is on the page (a layout effect here runs
     before it is, and never heard of it). */
  const [room, setRoom] = useState(Number.POSITIVE_INFINITY);
  const wide = room >= MARGIN_ROOM;

  // Where each one's words are, looked at again when the messages change or are laid out anew.
  useEffect(() => {
    const box = scroller.current;
    if (!box || (!notes.length && !draft)) {
      setTops({});
      return undefined;
    }
    let timer = 0;
    const measure = () => {
      const across = box.getBoundingClientRect().width;
      if (across > 0) setRoom((across - COLUMN) / 2);
      const from = layer.current?.getBoundingClientRect().top ?? 0;
      const next: typeof tops = {};
      for (const [id, turn, place] of [...notes.map((n) => [n.id, n.turn_id, n] as const), ...(draft ? [[DRAFT, draft.turn, draft.place] as const] : [])]) {
        const reply = box.querySelector(`[data-turn="${CSS.escape(turn)}"] [data-reply]`);
        if (!reply) continue; // not on the page yet, or another version of it is
        const range = rangeOfPlace(reply, place);
        next[id] = { y: Math.round((range?.getClientRects?.()[0] ?? reply.getBoundingClientRect()).top - from), loose: !range };
      }
      setTops((was) => (JSON.stringify(was) === JSON.stringify(next) ? was : next));
    };
    measure();
    const soon = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(measure, 120);
    };
    const changed = new MutationObserver((all) => all.some((m) => !layer.current?.contains(m.target)) && soon());
    changed.observe(box, { childList: true, subtree: true, characterData: true });
    const sized = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(soon);
    sized?.observe(box);
    return () => {
      window.clearTimeout(timer);
      changed.disconnect();
      sized?.disconnect();
    };
  }, [scroller, notes, draft, room]);

  // One below another where they would meet.
  useLayoutEffect(() => {
    let end = -Infinity;
    const els = [...(layer.current?.children ?? [])] as HTMLElement[];
    els.sort((a, b) => Number(a.dataset.y) - Number(b.dataset.y)).forEach((el) => {
      const y = Math.max(Number(el.dataset.y), end);
      el.style.top = `${y}px`;
      end = y + (wide ? el.offsetHeight : 26) + (wide ? GAP : 2);
    });
  });

  const shown = [...notes.map((n) => ({ id: n.id, note: n as MarginNote | null })), ...(draft ? [{ id: DRAFT, note: null }] : [])].filter((x) => tops[x.id]);
  if (!notes.length && !draft) return null;
  return (
    <div ref={layer} className="pnx-margin" data-wide={wide || undefined} data-tight={room < 40 || undefined} data-find-skip>
      {shown.map(({ id, note }) => (
        <OneNote
          key={id}
          y={tops[id].y}
          loose={tops[id].loose}
          note={note}
          open={wide || open === id || id === DRAFT}
          focus={open === id}
          onOpen={(o) => onOpen(o ? id : null)}
          onSave={async (text) => {
            if (note) await margin.change(note.id, text);
            else if (draft) {
              await margin.add(draft, text);
              onDraft(null);
            }
          }}
          onDelete={note ? () => margin.remove(note) : undefined}
          onDrop={() => onDraft(null)}
        />
      ))}
    </div>
  );
}

function OneNote({ y, loose, note, open, focus, onOpen, onSave, onDelete, onDrop }: {
  y: number;
  loose: boolean;
  note: MarginNote | null;
  open: boolean;
  focus: boolean;
  onOpen: (open: boolean) => void;
  onSave: (text: string) => Promise<void>;
  onDelete?: () => Promise<void>;
  onDrop: () => void;
}) {
  const [text, setText] = useState<string | null>(note ? null : '');
  const [failed, setFailed] = useState<string | null>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const root = useRef<HTMLDivElement>(null);
  const saving = useRef(false);
  const writing = text !== null;
  useEffect(() => {
    const el = box.current;
    if (!writing || !el) return;
    el.focus({ preventScroll: true });
    el.setSelectionRange(el.value.length, el.value.length);
  }, [writing]);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    el.style.height = '0';
    el.style.height = `${el.scrollHeight}px`;
  }, [text]);
  useEffect(() => {
    if (focus) root.current?.querySelector<HTMLElement>('.pnx-note-words')?.focus({ preventScroll: true });
  }, [focus]);

  const done = async () => {
    if (text === null || saving.current) return;
    const said = text.trim();
    if (!said || said === note?.text) {
      setText(null);
      setFailed(null);
      if (!note) onDrop();
      return;
    }
    saving.current = true;
    try {
      await onSave(said);
      setText(null);
      setFailed(null);
    } catch (e) {
      // What was written stays in the note, to be tried again.
      setFailed(errorText(e, 'The note could not be saved.'));
    } finally {
      saving.current = false;
    }
  };
  if (!open) {
    return (
      <div ref={root} className="pnx-note" data-y={y} data-closed="">
        <Tooltip content={note!.text.length > 160 ? `${note!.text.slice(0, 159)}…` : note!.text} relationship="description">
          <button type="button" className="pnx-note-pencil" aria-label="Open your note" onClick={() => onOpen(true)}><PnxEdit16 /></button>
        </Tooltip>
      </div>
    );
  }
  return (
    <div
      ref={root}
      className="pnx-note"
      data-y={y}
      data-loose={loose || undefined}
      role="note"
      aria-label="Your note"
      onKeyDown={(e) => {
        if (e.key !== 'Escape' || e.defaultPrevented) return;
        e.preventDefault();
        e.stopPropagation();
        setText(null);
        setFailed(null);
        if (note) onOpen(false);
        else onDrop();
      }}
      onBlur={(e) => {
        if (root.current?.contains(e.relatedTarget as Node | null)) return;
        void done();
        if (note && !failed) onOpen(false);
      }}
    >
      {writing ? (
        <textarea
          ref={box}
          className="pnx-note-words"
          aria-label="Your note"
          placeholder="Write a note…"
          dir="auto"
          rows={1}
          maxLength={4000}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (e.key !== 'Enter' || e.shiftKey || isComposing(e)) return;
            e.preventDefault();
            void done();
          }}
        />
      ) : (
        <button type="button" className="pnx-note-words" dir="auto" title="Change this note" onClick={() => setText(note!.text)}>{note!.text}</button>
      )}
      {loose && !writing && <span className="pnx-note-loose">Its words aren’t shown the way they were.</span>}
      {failed && <span className="pnx-note-loose" role="alert">{failed}</span>}
      {onDelete && !writing && (
        <Button className="pnx-note-delete" appearance="subtle" size="small" icon={<PnxDelete16 />} aria-label="Delete this note" onClick={() => void onDelete().catch((e) => setFailed(errorText(e, 'The note could not be deleted.')))} />
      )}
    </div>
  );
}
