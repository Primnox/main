import { svgOf } from '../lib/canvas';
import { openCanvas } from '../lib/slideLayouts';
import { useEffect, useMemo, useRef, useState } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PREVIEW_SANDBOX, svgDataUrl, useArtifactLibScripts, withArtifactCsp } from '@primnox/ui';
import { api } from '../lib/crs';
import type { firstCells as FirstCells } from '../lib/sheetDoc';
import { htmlFlavor, kindIcon, kindTile, type Flavor } from './artifactMeta';
import { INK } from './desk/colours';

/* A miniature of an artifact: what it actually looks like, not an icon.
 *
 *   html      the page itself, drawn at desktop width and scaled down, in the
 *             same sealed frame as the panel (ArtifactFrame's CSP and sandbox)
 *   svg       the image
 *   code      its first lines, in the code font
 *   markdown  its first heading and lines, set like a page
 *   mermaid   its kind's icon on a grid, since drawing a diagram per card is
 *             far heavier than a glance needs
 *
 * Below TEXT_MIN_W (the card in a chat) every kind but svg is its icon:
 * there is no size there at which a page or code is readable.
 *
 * The text is read once per artifact version and kept for the session, so a
 * long transcript or the Library grid doesn't fetch the same thing twice.
 * Anything that fails to load falls back to the kind's icon: a thumbnail is
 * decoration, never an error. */

const cache = new Map<string, Promise<string>>();

export function contentOf(id: string, version?: number): Promise<string> {
  const key = `${id}@${version ?? 'latest'}`;
  let p = cache.get(key);
  if (!p) {
    p = api.artifact(id, version).then((a) => a.content ?? '');
    p.catch(() => cache.delete(key));
    cache.set(key, p);
  }
  return p;
}

/* The page is laid out at twice the thumbnail's width and shown at half
   size, so its 16px body text lands at 8px or more. Shrunk further (it was
   laid out at 960px), text turns to unreadable mush. */
/** For a web page: whether it is an animation or a song (artifactMeta's
 *  htmlFlavor), from the cached content. Null for anything else. */
export function useFlavor(id: string, version: number | undefined, kind: string): Flavor {
  const [flavor, setFlavor] = useState<Flavor>(null);
  useEffect(() => {
    let live = true;
    setFlavor(null);
    if (kind !== 'html') return;
    contentOf(id, version)
      .then((c) => live && setFlavor(htmlFlavor(c)))
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, [id, version, kind]);
  return flavor;
}

const PAGE_SCALE = 0.5;
/* Below this width there is no room for readable text at all: the thumbnail
   is the kind's icon, drawn as a vector so it is sharp at any size. */
const TEXT_MIN_W = 160;

const useStyles = makeStyles({
  root: {
    position: 'relative',
    overflow: 'hidden',
    flex: 'none',
    borderRadius: '12px',
    backgroundColor: tokens.colorNeutralBackground3,
    boxShadow: `inset 0 0 0 1px ${tokens.colorNeutralStroke1}`,
    isolation: 'isolate',
  },
  /* A soft fade at the bottom, so cut-off text reads as "more below". */
  fade: {
    '::after': {
      content: '""',
      position: 'absolute',
      inset: 'auto 0 0 0',
      height: '40%',
      background: `linear-gradient(transparent, ${tokens.colorNeutralBackground3})`,
      pointerEvents: 'none',
    },
  },
  frame: {
    position: 'absolute',
    top: 0,
    left: 0,
    border: 0,
    transformOrigin: '0 0',
    pointerEvents: 'none',
    background: '#fff',
  },
  img: { position: 'absolute', inset: '8%', width: '84%', height: '84%', objectFit: 'contain' },
  text: {
    position: 'absolute',
    inset: 0,
    padding: '8px 10px',
    margin: 0,
    overflow: 'hidden',
    whiteSpace: 'pre',
    color: tokens.colorNeutralForeground3,
    /* Real text at a readable size, never scaled: no text in a thumbnail is
       drawn under 10px. */
    fontSize: '10px',
    lineHeight: '15px',
  },
  code: { fontFamily: tokens.fontFamilyMonospace },
  cells: { position: 'absolute', inset: 0, display: 'grid', alignContent: 'start' },
  cell: {
    padding: '4px 8px',
    minHeight: '22px',
    boxSizing: 'border-box',
    fontSize: '11px',
    lineHeight: '14px',
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
    color: tokens.colorNeutralForeground1,
    borderBottom: `1px solid ${tokens.colorNeutralStroke1}`,
  },
  doc: { whiteSpace: 'pre-wrap', fontFamily: tokens.fontFamilyBase },
  docTitle: { display: 'block', color: tokens.colorNeutralForeground1, fontSize: '13px', lineHeight: '18px', fontWeight: 600, marginBottom: '4px' },
  icon: {
    position: 'absolute',
    inset: 0,
    display: 'grid',
    placeItems: 'center',
    // The kind's own colour, solid, with ink on it: a small tile off the desk.
    color: INK,
    fontSize: '28px',
  },
  shimmer: {
    position: 'absolute',
    inset: 0,
    backgroundImage: `linear-gradient(100deg, transparent 30%, color-mix(in srgb, var(--pnx-main, #8e95e1) 12%, transparent) 50%, transparent 70%)`,
    backgroundSize: '200% 100%',
    animationName: { from: { backgroundPosition: '150% 0' }, to: { backgroundPosition: '-50% 0' } },
    animationDuration: '1.4s',
    animationIterationCount: 'infinite',
    '@media (prefers-reduced-motion: reduce)': { animationName: 'none' },
  },
});

export function ArtifactThumb({
  id,
  kind,
  version,
  title,
  width,
  height,
  className,
}: {
  id: string;
  kind: string;
  version?: number;
  title: string;
  width: number;
  height: number;
  className?: string;
}) {
  const styles = useStyles();
  const flavor = useFlavor(id, version, kind);
  const [content, setContent] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    setContent(null);
    setFailed(false);
    if (kind === 'mermaid' || (width < TEXT_MIN_W && kind !== 'svg')) return;
    contentOf(id, version)
      .then((c) => live && setContent(c))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [id, version, kind, width]);

  const libs = useArtifactLibScripts(kind === 'html' && content ? content : '');
  const doc = useMemo(() => (kind === 'html' && content && libs !== null ? withArtifactCsp(content, libs) : ''), [kind, content, libs]);
  /* The box is at least `width`, but a grid may stretch it: the page is laid out for
     what it really is. At a fixed 260px a wider tile had a black strip down its side. */
  const boxRef = useRef<HTMLSpanElement>(null);
  const [boxW, setBoxW] = useState(width);
  useEffect(() => {
    const el = boxRef.current;
    if (!el || kind !== 'html') return;
    const read = () => setBoxW(Math.max(width, Math.round(el.clientWidth)));
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, [kind, width]);
  const pageW = boxW / PAGE_SCALE;
  /* A board or a deck as the picture of its first page. */
  const drawn = useMemo(() => {
    if (!content || !['board', 'design', 'slides'].includes(kind)) return '';
    try {
      const f = openCanvas(kind, content);
      return f.pages[0]!.items.length || f.size ? svgOf(f, 0, { ink: '#8a8f9c' }) : '';
    } catch {
      return '';
    }
  }, [content, kind]);

  // Two columns are read where three were cut to their first letters.
  const narrow = boxW < 300;
  const rows = Math.min(24, Math.max(4, Math.ceil(height / 22)));
  /* A sheet as its first cells, worked out: it was the JSON it is kept as. */
  const [cells, setCells] = useState<ReturnType<typeof FirstCells> | null>(null);
  useEffect(() => {
    if (!content || kind !== 'sheet') return;
    let live = true;
    // The sums are a large file that most chats never need.
    import('../lib/sheetDoc').then((m) => live && setCells(m.firstCells(content, rows, narrow ? 2 : 3))).catch(() => undefined);
    return () => {
      live = false;
    };
  }, [content, kind, narrow, rows]);

  let body: JSX.Element;
  let fade = false;
  if (kind === 'mermaid' || (width < TEXT_MIN_W && kind !== 'svg') || failed || (content !== null && !content.trim())) {
    body = <span className={styles.icon} style={{ backgroundColor: kindTile(kind, flavor) }}>{kindIcon(kind, flavor)}</span>;
  } else if (content === null) {
    body = <span className={styles.shimmer} />;
  } else if (kind === 'html') {
    body = (
      <iframe
        title={`Preview of ${title}`}
        srcDoc={doc}
        sandbox={PREVIEW_SANDBOX}
        referrerPolicy="no-referrer"
        loading="lazy"
        tabIndex={-1}
        aria-hidden="true"
        className={styles.frame}
        style={{ width: pageW, height: height / PAGE_SCALE, transform: `scale(${PAGE_SCALE})` }}
      />
    );
  } else if (kind === 'svg' || drawn) {
    body = <img src={svgDataUrl(drawn || content)} alt="" className={styles.img} />;
  } else if (kind === 'sheet' && !cells) {
    body = <span className={styles.icon} style={{ backgroundColor: kindTile(kind, flavor) }}>{kindIcon(kind, flavor)}</span>;
  } else if (cells?.length) {
    body = (
      <span className={styles.cells} style={{ gridTemplateColumns: cells[0].map((_, i) => (cells.some((r) => r[i]?.num) ? 'max-content' : i ? 'minmax(0, 1fr)' : 'minmax(0, 1.8fr)')).join(' ') }}>
        {cells.flatMap((row, r) => row.map((c, i) => <span key={`${r}-${i}`} className={styles.cell} style={{ textAlign: c.num ? 'right' : 'left', ...c.look }}>{c.text}</span>))}
      </span>
    );
  } else if (kind === 'markdown') {
    const lines = content.split('\n');
    const head = lines.find((l) => /^#{1,3}\s/.test(l));
    const rest = lines
      .filter((l) => l !== head)
      .map((l) => l.replace(/^#{1,6}\s+|^>\s?|[*_`]/g, '').replace(/^\s*[-*]\s+/, '• '))
      .filter((l) => l.trim())
      .slice(0, 6)
      .join('\n');
    body = (
      <span className={mergeClasses(styles.text, styles.doc)}>
        {head && <span className={styles.docTitle}>{head.replace(/^#+\s*/, '')}</span>}
        {rest}
      </span>
    );
    fade = true;
  } else {
    body = <pre className={mergeClasses(styles.text, styles.code)}>{content.split('\n').slice(0, 9).join('\n')}</pre>;
    fade = true;
  }

  return (
    <span ref={boxRef} className={mergeClasses(styles.root, fade && styles.fade, className)} style={{ width, height }} aria-hidden="true">
      {body}
    </span>
  );
}
