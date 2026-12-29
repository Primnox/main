/* One file on the shelf, as a picture: what is really in it where the app can read it, otherwise its colour, its kind's
 * drawing and its name. All of it is hidden from a screen reader, which has the name from the place it stands in. */
import { memo, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { API } from '../../lib/crs';
import { PicturesIn } from '../../lib/assetUrl';
import { IN_BROWSER } from '../../lib/platform';
import { ArtifactThumb, contentOf } from '../ArtifactThumb';
import { seedOf, TileSkin } from '../liquid/Skin';
import type { DocBlock, DocRun } from '../viewer/DocViewer';
import type { Cell } from '../viewer/SheetViewer';
import { SlidePicture } from '../viewer/SlideViewer';
import { KindArt } from './KindArt';
import { askFor, madeAlready, maker, type Picture } from './pictures';
import type { ShelfItem } from './shelfItems';

/** The size words are set at before the place's own size is taken into account. */
const SET_AT = 400;

const HEAD = [25, 25, 20, 17, 15, 15];
const runs = (all: DocRun[] | undefined, text: string) =>
  !all?.length ? text : all.map((r, i) => <span key={i} style={{ fontWeight: r.b ? 700 : undefined, fontStyle: r.i ? 'italic' : undefined, color: r.c }}>{r.t}</span>);

function Page({ blocks }: { blocks: DocBlock[] }) {
  return (
    <div className="pnx-files-paper">
      {blocks.map((b, i) => {
        const align = b.align as CSSProperties['textAlign'];
        if (b.type === 'table') {
          const rows = b.cells ?? (b.rows ?? []).map((r) => r.map((t) => ({ runs: [{ t }] as DocRun[], bg: undefined })));
          return <table key={i}><tbody>{rows.map((r, n) => <tr key={n}>{r.slice(0, 5).map((c, k) => <td key={k} style={{ background: c.bg }}>{runs(c.runs, '')}</td>)}</tr>)}</tbody></table>;
        }
        if (b.type === 'heading') return <p key={i} style={{ fontSize: HEAD[Math.min(5, b.level ?? 1)], lineHeight: 1.2, fontWeight: 700, letterSpacing: '-0.02em', color: b.color, textAlign: align }}>{b.text}</p>;
        const mark = b.type === 'bullet' ? '• ' : b.type === 'number' ? `${b.mark ?? `${b.n}.`} ` : '';
        return <p key={i} style={{ textAlign: align, color: b.color }}>{mark}{runs(b.runs, b.text)}</p>;
      })}
    </div>
  );
}

function Cells({ rows, widths }: { rows: (Cell | null)[][]; widths: number[] }) {
  // Columns as wide as they are in the file, but no wider than the place: past it there is nothing to see.
  let room = SET_AT * 1.15;
  const cols = widths.filter((w) => { const fits = room > 40; room -= w; return fits; });
  return (
    <table className="pnx-files-cells">
      <colgroup>{cols.map((w, i) => <col key={i} style={{ width: `${Math.max(48, w)}px` }} />)}</colgroup>
      <tbody>
        {rows.map((r, n) => (
          <tr key={n}>{cols.map((_, k) => { const c = r[k]; return <td key={k} style={{ fontWeight: c?.b ? 700 : undefined, fontStyle: c?.i ? 'italic' : undefined, color: c?.c, background: c?.bg, textAlign: (c?.a as CSSProperties['textAlign']) ?? (c?.n ? 'right' : undefined) }}>{c?.t ?? ''}</td>; })}</tr>
        ))}
      </tbody>
    </table>
  );
}

/* On the web the pictures in a deck are fetched into this tab, and lib/assetUrl.ts holds those of one file at a time: two
   decks side by side let go of each other's. Here each has its own. */
function useOwnPictures(id: string) {
  const own = useMemo(() => {
    if (!IN_BROWSER) return null;
    const got = new Map<number, Promise<string | undefined>>();
    return {
      got,
      reads: {
        version: 0,
        picture: (n: number) => {
          if (!got.has(n)) got.set(n, fetch(`${API}/assets/${id}/slide-image/${n}`).then(async (r) => (r.ok ? URL.createObjectURL(await r.blob()) : undefined)).catch(() => undefined));
          return got.get(n)!;
        },
      },
    };
  }, [id]);
  useEffect(() => () => own?.got.forEach((u) => void u.then((x) => x && URL.revokeObjectURL(x))), [own]);
  return own?.reads ?? null;
}
function Slide({ of }: { of: Extract<Picture, { is: 'slide' }> }) {
  const reads = useOwnPictures(of.id);
  return (
    <PicturesIn.Provider value={reads}>
      <div className="pnx-files-slide" style={{ background: of.slide.bg ?? '#fff' }}><SlidePicture slide={of.slide} aspect={of.aspect} wide={of.wide} assetId={of.id} quiet /></div>
    </PicturesIn.Provider>
  );
}

function Seen({ of, ratio }: { of: Picture; ratio: number }) {
  const [broken, setBroken] = useState(false);
  if (of.is === 'image') return broken ? null : <img src={of.url} alt="" draggable={false} data-laid={of.laid(ratio)} style={of.laid(ratio) === 'whole' ? ({ '--most': `${Math.max(96, of.w * 2)}px` } as CSSProperties) : undefined} onError={() => setBroken(true)} />;
  if (of.is === 'slide') return <Slide of={of} />;
  if (of.is === 'cells') return <Cells rows={of.rows} widths={of.widths} />;
  if (of.is === 'blocks') return <Page blocks={of.blocks} />;
  return <pre className="pnx-files-paper" data-code={of.code || undefined} data-few={(!of.code && of.text.length < 180) || undefined} dir="auto">{of.text}</pre>;
}

/** Undefined while it is being made, null when there is none. */
function usePicture(item: ShelfItem, ready: boolean, turn: number): Picture | 'artifact' | null | undefined {
  const key = `${item.key}@${item.made?.current_version ?? 0}`;
  const [got, setGot] = useState<{ key: string; turn: number; p: Picture | 'artifact' | null } | null>(() => {
    const p = madeAlready(key);
    return p === undefined ? null : { key, turn, p };
  });
  const have = got?.key === key && got.turn === turn;
  useEffect(() => {
    if (have || !ready) return undefined;
    if (item.shows === 'artifact') {
      let live = true;
      const say = (p: 'artifact' | null) => live && setGot({ key, turn, p });
      contentOf(item.id, item.made!.current_version).then((c) => say(c.trim() ? 'artifact' : null), () => say(null));
      return () => { live = false; };
    }
    const make = maker(item, turn > 0);
    if (!make) { setGot({ key, turn, p: null }); return undefined; }
    return askFor(key, make, (p) => setGot({ key, turn, p }));
  }, [have, ready, key, turn]); // eslint-disable-line react-hooks/exhaustive-deps -- the item is its key
  return have ? got.p : item.shows === null ? null : undefined;
}

/** `ready`: the shelf has come to rest near it. Until then it is its colour and its name, which cost nothing. */
export const FilePicture = memo(function FilePicture({ item, ready, turn, w, h, small }: { item: ShelfItem; ready: boolean; /** Goes up when it was changed here. */ turn: number; w: number; h: number; /** Beside its name already, as with a message: no name on it, and quiet. */ small?: boolean }) {
  const picture = usePicture(item, ready, turn);
  const whole = !!picture && picture !== 'artifact' && picture.is === 'image' && picture.laid(w / h) === 'whole';
  // Its slab is behind its name, or round a picture that doesn't fill it. Behind one that does it is never seen.
  const slab = ready && !small && (picture === null || whole);
  return (
    <div className="pnx-files-face" data-shows={picture ? (picture === 'artifact' ? 'artifact' : picture.is) : 'name'} data-whole={whole || undefined} data-small={small || undefined} style={{ '--tone': item.colour } as CSSProperties} aria-hidden="true">
      {slab && <TileSkin colour={item.colour} seed={seedOf(item.key)} />}
      {!small && <span className="pnx-files-said" dir="auto">{item.title}</span>}
      <KindArt name={item.art} className="pnx-files-art" />
      {picture && (
        <div className="pnx-files-picture" data-of={item.made?.kind}>
          {picture === 'artifact'
            // Words in a miniature are set for one 300 wide: a larger place shows the same, larger.
            ? <div style={{ zoom: Math.max(1, w / 300) }}><ArtifactThumb id={item.id} kind={item.made!.kind} version={item.made!.current_version} title={item.title} width={Math.min(300, w)} height={Math.ceil(h / Math.max(1, w / 300))} /></div>
            : <Seen of={picture} ratio={w / h} />}
        </div>
      )}
    </div>
  );
});
