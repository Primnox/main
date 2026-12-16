import { useEffect, useRef, useState } from 'react';
import { Button, Caption1, Menu, MenuButton, MenuItemRadio, MenuList, MenuPopover, MenuTrigger, Tab, TabList, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { ArtifactFrame, CardLinesSkeleton, PnxArrowSwap, PnxDismiss, svgDataUrl, type FrameHandle } from '@primnox/ui';
import { api, errorText, type ArtifactVersionInfo } from '../../lib/crs';
import { DiagramBlock } from '../DiagramBlock';
import { MarkdownMessage } from '../MarkdownMessage';
import { useElementWidth } from '../useWidth';
import { since, whatHappened } from './ArtifactTimeline';

const useStyles = makeStyles({
  root: { flex: 1, minHeight: 0, display: 'flex', flexDirection: 'column' },
  bar: { flex: 'none', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}` },
  grow: { flex: 1 },
  toggle: {
    padding: '2px', borderRadius: '12px', backgroundColor: 'color-mix(in srgb, currentColor 7%, transparent)',
    '& .fui-Tab': { minWidth: 0, padding: '3px 10px', borderRadius: '8px' },
    '& .fui-Tab[aria-selected="true"]': { backgroundColor: tokens.colorNeutralBackground1 },
    '& .fui-Tab::after, & .fui-Tab::before': { display: 'none' },
  },
  heads: { flex: 'none', display: 'flex', gap: '2px', padding: `0 ${tokens.spacingHorizontalS} ${tokens.spacingVerticalXS}` },
  head: { flex: 1, minWidth: 0, display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS },
  right: { flexDirection: 'row-reverse' },
  what: { flex: 1, minWidth: 0, color: tokens.colorNeutralForeground3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  stage: { flex: 1, minHeight: 0, position: 'relative', display: 'flex', gap: '2px', overflow: 'hidden' },
  side: { flex: 1, minWidth: 0, minHeight: 0, display: 'flex', flexDirection: 'column', overflow: 'auto', backgroundColor: tokens.colorNeutralBackground2 },
  layer: { position: 'absolute', inset: 0 },
  doc: { padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalXL}`, maxWidth: '720px', width: '100%', boxSizing: 'border-box', margin: '0 auto' },
  picture: { flex: 1, display: 'grid', placeItems: 'center', padding: tokens.spacingHorizontalL, backgroundColor: '#fff' },
  image: { maxWidth: '100%', height: 'auto' },
  // While the line is dragged the pages under it must not take the pointer.
  still: { pointerEvents: 'none' },
  line: {
    position: 'absolute', top: 0, bottom: 0, width: '44px', marginLeft: '-22px', cursor: 'ew-resize', touchAction: 'none', display: 'grid', placeItems: 'center', outlineStyle: 'none', zIndex: 2,
    '::before': { content: '""', position: 'absolute', top: 0, bottom: 0, left: '21px', width: '2px', backgroundColor: 'var(--pnx-main, #8e95e1)', boxShadow: '0 0 12px rgba(0,0,0,.4)' },
    ':focus-visible > span': { outline: `3px solid ${tokens.colorStrokeFocus2}` },
  },
  grip: {
    position: 'relative', width: '36px', height: '36px', borderRadius: '50%', display: 'grid', placeItems: 'center', fontSize: '18px', color: '#14152b', backgroundColor: 'var(--pnx-light, #c2c4ef)', boxShadow: '0 4px 16px rgba(0,0,0,.4)',
    transition: 'transform 160ms var(--pnx-ease-out)', ':hover': { transform: 'scale(1.08)' },
  },
  status: { padding: tokens.spacingHorizontalL },
});

type Got = { text: string } | { error: string };

/** Two versions at once: beside each other, or one over the other with a line to drag. */
export function ArtifactCompare({ id, kind, title, versions, shown, storage, busy, onKeep, onClose }: {
  id: string;
  kind: string;
  title: string;
  versions: ArtifactVersionInfo[];
  /** The version being looked at when this opened: it goes on the right, unless it is the first. */
  shown: number;
  /** What the page has saved, so both open as they would for the person. Neither can change it. */
  storage: () => Record<string, string>;
  busy: boolean;
  onKeep: (version: number) => void;
  onClose: () => void;
}) {
  const s = useStyles();
  const list = [...versions].sort((a, b) => a.version - b.version);
  const last = list[list.length - 1]!.version;
  const before = (v: number) => list[Math.max(0, list.findIndex((x) => x.version === v) - 1)]!.version;
  const [pair, setPair] = useState<[number, number]>(() => (shown === list[0]!.version ? [shown, last] : shown === last ? [before(last), last] : [shown, last]));
  const [got, setGot] = useState<Record<number, Got>>({});
  useEffect(() => {
    let live = true;
    for (const v of pair)
      if (!got[v])
        api.artifact(id, v).then(
          (a) => live && setGot((g) => ({ ...g, [v]: { text: a.content } })),
          (e) => live && setGot((g) => ({ ...g, [v]: { error: errorText(e, 'Could not open this version.') } })),
        );
    return () => {
      live = false;
    };
  }, [id, pair]); // eslint-disable-line react-hooks/exhaustive-deps -- what is read stays read

  const stage = useRef<HTMLDivElement>(null);
  const width = useElementWidth(stage);
  const narrow = width < 620;
  const [mode, setMode] = useState<'side' | 'line' | null>(null);
  const how = mode ?? (narrow ? 'line' : 'side');
  const [at, setAt] = useState(50);
  const [dragging, setDragging] = useState(false);

  // Scrolling one scrolls the other to the same share of its height.
  const frames = [useRef<FrameHandle>(null), useRef<FrameHandle>(null)];
  const boxes = [useRef<HTMLDivElement>(null), useRef<HTMLDivElement>(null)];
  const told = useRef(0);
  const follow = (other: 0 | 1, share: number) => {
    frames[other]!.current?.scrollTo(share);
    const b = boxes[other]!.current;
    if (b && kind !== 'html') {
      told.current = Date.now() + 80;
      b.scrollTop = share * (b.scrollHeight - b.clientHeight);
    }
  };

  const page = (k: 0 | 1) => {
    const v = pair[k];
    const g = got[v];
    if (!g) return <div className={s.status}><CardLinesSkeleton label={`Opening version ${v}…`} lines={4} /></div>;
    if ('error' in g) return <Caption1 className={s.status}>{g.error}</Caption1>;
    if (kind === 'html')
      return <ArtifactFrame key={v} html={g.text} title={`${title}, version ${v}`} handle={frames[k]} onScrolled={(share) => follow(k ? 0 : 1, share)} storage={{ initial: storage, onChange: () => undefined }} />;
    if (kind === 'svg') return <div className={s.picture}><img src={svgDataUrl(g.text)} alt={`${title}, version ${v}`} className={s.image} draggable={false} /></div>;
    if (kind === 'markdown') return <div className={s.doc}><MarkdownMessage text={g.text} /></div>;
    return <div className={s.picture}><DiagramBlock source={g.text} /></div>;
  };
  const side = (k: 0 | 1, style?: React.CSSProperties) => (
    <div
      key={k}
      ref={boxes[k]}
      className={mergeClasses(s.side, how === 'line' && s.layer, dragging && s.still)}
      style={style}
      role="group"
      aria-label={`Version ${pair[k]}`}
      onScroll={(e) => {
        const b = e.currentTarget;
        if (e.target === b && Date.now() > told.current && b.scrollHeight > b.clientHeight) follow(k ? 0 : 1, b.scrollTop / (b.scrollHeight - b.clientHeight));
      }}
    >
      {page(k)}
    </div>
  );
  const head = (k: 0 | 1) => {
    const v = list.find((x) => x.version === pair[k])!;
    return (
      <div className={mergeClasses(s.head, k === 1 && s.right)}>
        <Menu checkedValues={{ v: [String(v.version)] }} onCheckedValueChange={(_, d) => { const n = Number(d.checkedItems[0]); setPair((p) => (k ? [p[0] === n ? p[1] : p[0], n] : [n, p[1] === n ? p[0] : p[1]])); }}>
          <MenuTrigger disableButtonEnhancement>
            <MenuButton size="small" appearance="subtle" aria-label={`${k ? 'Right' : 'Left'}: version ${v.version}. Choose another`}>{v.version === last ? 'Now' : `Version ${v.version}`}</MenuButton>
          </MenuTrigger>
          <MenuPopover>
            <MenuList style={{ maxHeight: '50vh', overflowY: 'auto' }}>
              {[...list].reverse().map((x) => <MenuItemRadio key={x.version} name="v" value={String(x.version)} secondaryContent={since(x.created_at)}>{x.version === last ? 'Now' : `Version ${x.version}`} · {whatHappened(x)}</MenuItemRadio>)}
            </MenuList>
          </MenuPopover>
        </Menu>
        {!narrow && <Caption1 className={s.what} style={{ textAlign: k ? 'right' : undefined }}>{whatHappened(v)}</Caption1>}
        <Button size="small" appearance={v.version === last ? 'subtle' : 'primary'} disabled={busy} onClick={() => onKeep(v.version)} aria-label={`Keep version ${v.version}`}>Keep this</Button>
      </div>
    );
  };
  const drag = (x: number) => {
    const r = stage.current?.getBoundingClientRect();
    if (r?.width) setAt(Math.max(0, Math.min(100, ((x - r.left) / r.width) * 100)));
  };
  return (
    <div className={mergeClasses('pnx-reply-in', s.root)} role="region" aria-label={`Compare versions of ${title}`}>
      <div className={s.bar}>
        <TabList size="small" className={s.toggle} selectedValue={how} onTabSelect={(_, d) => setMode(d.value as 'side' | 'line')} aria-label="Compare as">
          <Tab value="side">Side by side</Tab>
          <Tab value="line">Slide between</Tab>
        </TabList>
        <span className={s.grow} />
        <Tooltip content="Swap sides" relationship="label"><Button size="small" appearance="subtle" icon={<PnxArrowSwap />} onClick={() => setPair(([a, b]) => [b, a])} /></Tooltip>
        <Tooltip content="Stop comparing" relationship="label"><Button size="small" appearance="subtle" icon={<PnxDismiss />} onClick={onClose} /></Tooltip>
      </div>
      <div className={s.heads}>{head(0)}{head(1)}</div>
      <div ref={stage} className={s.stage}>
        {how === 'side' ? (
          <>{side(0)}{side(1)}</>
        ) : (
          <>
            {side(1)}
            {side(0, { clipPath: `inset(0 ${100 - at}% 0 0)`, zIndex: 1 })}
            <div
              className={s.line}
              style={{ left: `${at}%` }}
              role="slider"
              tabIndex={0}
              aria-label={`How much of version ${pair[0]} shows`}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(at)}
              onPointerDown={(e) => { e.preventDefault(); e.currentTarget.focus(); e.currentTarget.setPointerCapture?.(e.pointerId); setDragging(true); }}
              onPointerMove={(e) => dragging && drag(e.clientX)}
              onPointerUp={() => setDragging(false)}
              onPointerCancel={() => setDragging(false)}
              onDoubleClick={() => setAt(50)}
              onKeyDown={(e) => {
                const by = ({ ArrowLeft: -5, ArrowDown: -5, ArrowRight: 5, ArrowUp: 5, Home: -100, End: 100 } as Record<string, number>)[e.key];
                if (!by) return;
                e.preventDefault();
                setAt((v) => Math.max(0, Math.min(100, v + by)));
              }}
            >
              <span className={s.grip} aria-hidden="true"><PnxArrowSwap /></span>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
