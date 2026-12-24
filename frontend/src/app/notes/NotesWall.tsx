/* Notes with none of them open, in Poured and in Liquid: a wall of them, each a tile in its own colour that says how it
 * begins. The newest is the largest. In Flat there is the list, and the newest is opened for you (views/NotesView.tsx).
 *
 * A tile isn't one big button with everything in it, which is read out as a single name a paragraph long: its title is the
 * button, stretched over all of it, so the words can be read as words and the headings gone through. */
import { memo, useLayoutEffect, useMemo, useRef, useState, type CSSProperties } from 'react';
import { Button, Menu, MenuItem, MenuList, MenuPopover, MenuTrigger, MessageBar, MessageBarBody, SearchBox } from '@fluentui/react-components';
import { PnxAdd, PnxCheck, PnxDownload, PnxEdit, PnxMore, PnxOpen } from '@primnox/ui';
import { ago } from '../../lib/ago';
import { api, errorText, type WorkspaceRow } from '../../lib/crs';
import { useMinute } from '../../lib/useMinute';
import { downloadDocument } from '../CanvasBlock';
import { CouldntLoad } from '../CouldntLoad';
import { COLOURS, INK } from '../desk/colours';
import { DeskArt } from '../desk/DeskArt';
import { Motif } from '../desk/Motif';
import { Scene } from '../desk/Scene';
import { seedOf, TileSkin } from '../liquid/Skin';
import { EmptyState, PageHeader } from '../PageChrome';
import { glimpse, plainTitle, program, type What } from './glimpse';
import { fit, noteColour, noteColours, onWall, sizeOf, spanOf, type Shown, type Size } from './wall';

const full = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });
function When({ at, now }: { at: number; now: number }) {
  return <time dateTime={new Date(at).toISOString()} title={full.format(at)}>{ago(at, now)}</time>;
}

/** Where the words leave room, and nowhere else: never behind them. */
function Drawing({ id, colour, only, first }: { id: string; colour: string; only: What | null; first: boolean }) {
  return (
    <span className="pnx-jot-art" aria-hidden="true">
      {only === 'code' ? <Motif name="code" className="pnx-jot-scene" />
        : only === 'diagram' ? <Scene name="graph" className="pnx-jot-scene" />
        : only === 'picture' ? <Scene name="made" className="pnx-jot-scene" />
        : only === 'table' ? <DeskArt seed={id} drawn={5} className="pnx-jot-pattern" />
        : first ? <Scene name="notes" className="pnx-jot-scene" />
        : <DeskArt seed={id} drawn={(COLOURS as readonly string[]).indexOf(colour)} className="pnx-jot-pattern" />}
    </span>
  );
}

function Words({ shown, more, cut: unread }: { shown: Shown[]; more: number; cut?: boolean }) {
  const cut = (l: Shown): CSSProperties => ({ WebkitLineClamp: l.rows });
  // One run of a list is one list, as it is in the note.
  const runs = shown.reduce<Shown[][]>((out, l) => {
    const run = out[out.length - 1];
    if (run && inList(l) && inList(run[0])) run.push(l);
    else out.push([l]);
    return out;
  }, []);
  return (
    <div className="pnx-jot-words">
      {runs.map((run, i) => inList(run[0]) ? (
        <ul key={i} role="list">
          {run.map((l, k) => (
            <li key={k} dir="auto" data-tick={l.tick === undefined ? undefined : l.tick ? 'done' : 'open'}>
              {l.tick === undefined
                ? <i className="pnx-jot-point" aria-hidden={l.point === '•' || undefined}>{l.point}</i>
                : <i className="pnx-jot-tick" aria-hidden="true">{l.tick && <PnxCheck fontSize={14} />}</i>}
              {l.tick !== undefined && <span className="pnx-jot-hidden">{l.tick ? 'Done:' : 'To do:'} </span>}
              <span className="pnx-jot-line" style={cut(l)}>{l.text}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p key={i} dir="auto" className="pnx-jot-line" data-head={run[0].head || undefined} data-is={run[0].is} style={cut(run[0])}>{run[0].text}</p>
      ))}
      {more > 0 && shown.length > 0 && inList(shown[shown.length - 1]) && <p className="pnx-jot-and">{unread ? 'and more' : `and ${more} more`}</p>}
    </div>
  );
}
const inList = (l: Shown) => l.tick !== undefined || !!l.point;

type Does = {
  onOpen: (id: string, tile: HTMLElement | null) => void;
  onEdit: (doc: WorkspaceRow) => void;
  onDownload: (doc: WorkspaceRow) => void;
};

const Tile = memo(function Tile({ doc, at, size, span, colour, now, arrives, onOpen, onEdit, onDownload }: Does & { doc: WorkspaceRow; at: number; size: Size; span?: number; colour: string; now: number; arrives: boolean }) {
  const tile = useRef<HTMLLIElement>(null);
  const [menu, setMenu] = useState(false);
  const title = plainTitle(doc.title);
  const what = program(doc.kind, doc.path, doc.files);
  const { lines, only } = useMemo(() => (what ? { lines: [{ text: what, is: 'code' as const }], only: 'code' as const } : glimpse(doc.start ?? '', doc.title, doc.cut)), [what, doc.start, doc.title, doc.cut]);
  const { shown, more } = useMemo(() => fit(lines, size), [lines, size]);
  return (
    <li
      ref={tile}
      className="pnx-jot"
      data-note={doc.id}
      data-size={size}
      data-arrives={arrives || undefined}
      style={{ backgroundColor: colour, color: INK, '--pnx-thing': colour, '--at': at, '--span': span } as CSSProperties}
      onContextMenu={(e) => { e.preventDefault(); setMenu(true); }}
    >
      <TileSkin colour={colour} seed={seedOf(doc.id)} stirs />
      <h2 className="pnx-jot-title" dir="auto" data-long={title.length > 80 ? 'very' : title.length > 34 || undefined}>
        <button type="button" className="pnx-jot-open" title={title.length > 60 ? title : undefined} onClick={() => onOpen(doc.id, tile.current)}><span>{title}</span></button>
      </h2>
      <p className="pnx-jot-when"><span className="pnx-jot-hidden">Changed </span><When at={doc.updated_at} now={now} /></p>
      {shown.length ? <Words shown={shown} more={more} cut={doc.cut} /> : <div className="pnx-jot-words"><p className="pnx-jot-line">Nothing written in it yet</p></div>}
      <Drawing id={doc.id} colour={colour} only={only} first={at === 0} />
      <Menu open={menu} onOpenChange={(_, d) => setMenu(d.open)} positioning={{ position: 'below', align: 'end' }}>
        <MenuTrigger disableButtonEnhancement>
          <button type="button" className="pnx-jot-more" aria-label={`Options for ${title}`}><PnxMore fontSize={20} /></button>
        </MenuTrigger>
        <MenuPopover>
          <MenuList>
            <MenuItem icon={<PnxOpen />} onClick={() => onOpen(doc.id, tile.current)}>Open</MenuItem>
            {!what && <MenuItem icon={<PnxEdit />} onClick={() => onEdit(doc)}>Edit</MenuItem>}
            <MenuItem icon={<PnxDownload />} onClick={() => onDownload(doc)}>Download</MenuItem>
          </MenuList>
        </MenuPopover>
      </Menu>
    </li>
  );
});

export function NotesWall({ docs, shown, query, onQuery, error, retry, onNew, onOpen, onEdit, from }: Omit<Does, 'onDownload'> & {
  docs: WorkspaceRow[] | null;
  shown: WorkspaceRow[];
  query: string;
  onQuery: (q: string) => void;
  error: string | null;
  retry: () => void;
  onNew: () => void;
  /** The note you came back from: the keyboard goes on from its tile. */
  from: string | null;
}) {
  const now = useMinute();
  const wall = useRef<HTMLDivElement>(null);
  const [trouble, setTrouble] = useState<string | null>(null);
  useLayoutEffect(() => {
    if (from) wall.current?.querySelector<HTMLElement>(`[data-note="${CSS.escape(from)}"] button, button[data-note="${CSS.escape(from)}"]`)?.focus();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once, as the wall comes back
  }, []);
  const tiles = shown.slice(0, onWall(shown.length));
  const rest = shown.slice(tiles.length);
  const ids = tiles.map((d) => d.id).join(' ');
  const colours = useMemo(() => (ids ? noteColours(ids.split(' ')) : []), [ids]);
  // The latest of these without drawing every tile again for them.
  const does = useRef({ onOpen, onEdit });
  does.current = { onOpen, onEdit };
  const [act] = useState<Does>(() => ({
    onOpen: (id, tile) => does.current.onOpen(id, tile),
    onEdit: (doc) => does.current.onEdit(doc),
    onDownload: (doc) => {
      setTrouble(null);
      api.workspace(doc.id).then((ws) => downloadDocument(ws), (e) => setTrouble(`Couldn't download ${plainTitle(doc.title)}. ${errorText(e)}`));
    },
  }));

  return (
    <div className="pnx-jots" ref={wall}>
      <div className="pnx-jots-page">
        <PageHeader
          title="Notes"
          meta={docs && docs.length > 0 ? `${docs.length} ${docs.length === 1 ? 'note' : 'notes'}` : undefined}
          description="Notes you write, and documents written with Primnox in a chat."
          actions={<>
            <SearchBox placeholder="Search notes" value={query} onChange={(_, d) => onQuery(d.value)} />
            <Button className="pnx-jelly pnx-drop" appearance="primary" icon={<PnxAdd />} onClick={onNew}>New note</Button>
          </>}
        />
        {error && <CouldntLoad what="your notes" error={error} retry={retry} className="pnx-jots-said" />}
        {trouble && <MessageBar intent="error" layout="multiline" className="pnx-jots-said"><MessageBarBody>{trouble}</MessageBarBody></MessageBar>}
        {docs === null && (
          <div className="pnx-jots-wall" data-of={5} role="progressbar" aria-label="Loading notes…">
            {[0, 1, 2, 3, 4].map((i) => <i key={i} className="pnx-jot-ghost" style={{ '--at': i } as CSSProperties} />)}
          </div>
        )}
        {docs?.length === 0 && !error && (
          <EmptyState scene="notes" title="Nothing written yet" action={<Button appearance="secondary" icon={<PnxAdd />} onClick={onNew}>Write a note</Button>}>
            Start a note, or ask Primnox in a chat to draft an essay, a proposal or a script. It will appear here.
          </EmptyState>
        )}
        {/* Always there, so what it says is heard when it is said. */}
        <p role="status" className="pnx-jots-none">{docs && docs.length > 0 && shown.length === 0 ? `No notes match "${query.trim()}".` : ''}</p>
        {tiles.length > 0 && (
          <ul role="list" className="pnx-jots-wall" aria-label={query.trim() ? 'Notes that match' : 'Your notes'} data-of={Math.min(5, tiles.length)} data-even={tiles.length % 2 === 0 || undefined}>
            {tiles.map((d, i) => <Tile key={d.id} doc={d} at={i} size={sizeOf(i, tiles.length)} span={spanOf(i, tiles.length)} colour={colours[i]} now={now} arrives={!from} {...act} />)}
          </ul>
        )}
        {rest.length > 0 && (
          <section aria-labelledby="pnx-jots-earlier">
            <h2 id="pnx-jots-earlier" className="pnx-jots-earlier">Earlier</h2>
            <ul role="list" className="pnx-jots-rest">
              {rest.map((d) => (
                <li key={d.id}>
                  <button type="button" data-note={d.id} onClick={(e) => onOpen(d.id, e.currentTarget)}>
                    <i className="pnx-mini-tile" aria-hidden="true" style={{ backgroundColor: noteColour(d.id) }} />
                    <span className="pnx-jots-name" dir="auto">{plainTitle(d.title)}</span>
                    <span className="pnx-jot-when"><When at={d.updated_at} now={now} /></span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </div>
  );
}
