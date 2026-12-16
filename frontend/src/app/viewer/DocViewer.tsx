import { useContext, useMemo, useRef, useState, type CSSProperties } from 'react';
import { Menu, MenuItem, MenuList, MenuPopover, MenuTrigger, Button, Caption1, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { PnxAdd, PnxList, PnxMinus } from '@primnox/ui';
import { InnerPicture } from '../../lib/assetUrl';
import { EditText, Editing } from './EditText';
import { FindBox, findKey, useFind } from './FindBox';
import './viewer.css';

export type DocRun = { t?: string; b?: 1; i?: 1; u?: 1; x?: 1; code?: 1; c?: string; v?: 'super' | 'sub'; href?: string };
/** `at` names a paragraph of a file open for editing (web/office/edit.ts). */
export type DocCell = { runs: DocRun[]; bg?: string; align?: string; span?: number; lines?: { at: string; runs: DocRun[] }[] };
export type DocBlock = {
  type: 'heading' | 'subtitle' | 'paragraph' | 'bullet' | 'number' | 'quote' | 'table' | 'image' | 'break';
  text: string;
  at?: string;
  runs?: DocRun[];
  level?: number;
  depth?: number;
  n?: number;
  /** Its number as the list writes it, when that isn't "3.": c), iv., 2.1 */
  mark?: string;
  align?: string;
  color?: string;
  rows?: string[][];
  cells?: DocCell[][];
  head?: boolean;
  ref?: number;
  w?: number | null;
  alt?: string;
};

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0, gap: tokens.spacingVerticalS },
  bar: { flex: 'none', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '2px', minHeight: '32px', color: tokens.colorNeutralForeground3 },
  about: { flex: '1 1 60px', minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', paddingLeft: '4px' },
  desk: { flex: 1, minHeight: 0, overflow: 'auto', borderRadius: '8px', backgroundColor: tokens.colorNeutralBackground4, padding: 'clamp(0px, 2.5cqw, 24px)', containerType: 'inline-size' },
  // Paper is white in a dark app too: the document's own colours were chosen for it.
  page: {
    maxWidth: '760px', margin: '0 auto', minHeight: '100%', boxSizing: 'border-box', padding: 'clamp(20px, 8cqw, 72px)', backgroundColor: '#fff', color: '#1b1f24', colorScheme: 'light',
    boxShadow: '0 8px 30px -18px rgba(0,0,0,.6)', borderRadius: '2px', fontFamily: '"Segoe UI", system-ui, sans-serif', fontSize: '15px', lineHeight: 1.55, overflowWrap: 'break-word',
    '& p': { margin: '0 0 10px' },
    '& h1, & h2, & h3, & h4, & h5': { lineHeight: 1.2, fontWeight: 600, textWrap: 'balance', scrollMarginTop: '16px' },
    '& a': { color: '#1d4ed8' },
  },
  item: { display: 'grid', gridTemplateColumns: 'minmax(22px, max-content) minmax(0, 1fr)', columnGap: '4px', margin: '0 0 5px' },
  quote: { margin: '10px 0 16px', paddingLeft: '24px', color: '#5b6370', fontSize: '16px' },
  scroll: { overflowX: 'auto', margin: '10px 0 18px' },
  table: {
    width: '100%', borderCollapse: 'collapse', fontSize: '14px',
    '& td, & th': { padding: '8px 10px', borderBottom: '1px solid #dcdfe3', textAlign: 'left', verticalAlign: 'top', fontWeight: 'inherit' },
    '& thead': { fontWeight: 600 },
  },
  callout: { margin: '14px 0 20px', padding: '14px 18px', borderRadius: '6px', backgroundColor: '#f3f4f5' },
  image: { display: 'block', maxWidth: '100%', height: 'auto', margin: '12px 0' },
  break: { height: '1px', border: 'none', backgroundColor: '#dcdfe3', margin: '32px 0' },
  code: { fontFamily: tokens.fontFamilyMonospace, fontSize: '.92em' },
});

const SIZES = [30, 22, 18, 16, 15, 15];

/** A Word document on its page: type, tables and pictures where they belong. */
export function DocViewer({ blocks, assetId, cut = false }: { blocks: DocBlock[]; assetId: string; cut?: boolean }) {
  const s = useStyles();
  const page = useRef<HTMLElement>(null);
  const box = useRef<HTMLInputElement>(null);
  const search = useFind(page, blocks);
  const [size, setSize] = useState(1);
  const heads = useMemo(() => blocks.map((b, i) => ({ b, i })).filter(({ b }) => b.type === 'heading'), [blocks]);
  const words = useMemo(() => blocks.reduce((n, b) => n + (b.text || (b.rows ?? []).flat().join(' ')).split(/\s+/).filter(Boolean).length, 0), [blocks]);

  const editing = !!useContext(Editing);
  const lookOf = (r: DocRun): CSSProperties => ({
    fontWeight: r.b ? 600 : undefined, fontStyle: r.i ? 'italic' : undefined, textDecoration: r.u ? 'underline' : r.x ? 'line-through' : undefined, color: r.c, whiteSpace: 'pre-wrap',
    ...(r.v ? { verticalAlign: r.v, fontSize: '.75em', lineHeight: 0 } : {}),
  });
  const typed = (r: DocRun): CSSProperties => ({ ...lookOf(r), ...(r.href ? { color: '#1d4ed8', textDecoration: 'underline' } : {}), ...(r.code ? { fontFamily: 'Consolas, monospace', fontSize: '.92em' } : {}) });
  /** The words of a block: to read, or to type in. */
  const body = (b: DocBlock, read: React.ReactNode = say(b.runs, b.text)) => (editing && b.at ? <EditText at={b.at} runs={b.runs ?? []} look={typed} label={b.type === 'heading' ? 'Heading' : 'Text'} /> : read);
  const inCell = (c: DocCell) => (editing && c.lines ? c.lines.map((l) => <EditText key={l.at} at={l.at} runs={l.runs} look={typed} label="Cell" />) : say(c.runs, ''));

  const say = (runs: DocRun[] | undefined, text: string) =>
    !runs?.length ? text : runs.map((r, k) => {
      const inner = <span key={k} style={lookOf(r)} className={r.code ? s.code : undefined}>{r.t}</span>;
      return r.href ? <a key={k} href={r.href} target="_blank" rel="noreferrer noopener">{inner}</a> : inner;
    });
  const table = (b: DocBlock, i: number) => {
    const rows: DocCell[][] = b.cells ?? (b.rows ?? []).map((r) => r.map((t) => ({ runs: [{ t }] })));
    if (rows.length === 1 && rows[0]!.length === 1) return <div key={i} className={s.callout} style={{ backgroundColor: rows[0]![0]!.bg }}>{inCell(rows[0]![0]!)}</div>;
    const line = (r: DocCell[], k: number, Tag: 'td' | 'th') => (
      <tr key={k}>{r.map((c, n) => <Tag key={n} colSpan={c.span} scope={Tag === 'th' ? 'col' : undefined} style={{ textAlign: c.align as CSSProperties['textAlign'], backgroundColor: c.bg }}>{inCell(c)}</Tag>)}</tr>
    );
    return (
      <div key={i} className={s.scroll}>
        <table className={s.table}>
          {b.head && <thead>{line(rows[0]!, 0, 'th')}</thead>}
          <tbody>{rows.slice(b.head ? 1 : 0).map((r, k) => line(r, k, 'td'))}</tbody>
        </table>
      </div>
    );
  };

  return (
    <div className={s.root} onKeyDown={(e) => findKey(e, box)}>
      <div className={s.bar}>
        {heads.length > 2 && (
          <Menu>
            <MenuTrigger disableButtonEnhancement>
              <Button appearance="subtle" size="small" icon={<PnxList />}>Outline</Button>
            </MenuTrigger>
            <MenuPopover>
              <MenuList>
                {heads.map(({ b, i }) => (
                  <MenuItem key={i} style={{ paddingLeft: 8 + Math.max(0, (b.level ?? 1) - 1) * 14 }} onClick={() => page.current?.querySelector(`[data-block="${i}"]`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}>{b.text}</MenuItem>
                ))}
              </MenuList>
            </MenuPopover>
          </Menu>
        )}
        <Caption1 className={s.about}>{words.toLocaleString()} words · about {Math.max(1, Math.round(words / 230))} min to read</Caption1>
        <Tooltip content="Smaller text" relationship="label"><Button appearance="subtle" size="small" icon={<PnxMinus />} disabledFocusable={size <= 0.8} onClick={() => setSize((z) => Math.max(0.8, +(z - 0.1).toFixed(1)))} /></Tooltip>
        <Tooltip content="Larger text" relationship="label"><Button appearance="subtle" size="small" icon={<PnxAdd />} disabledFocusable={size >= 1.8} onClick={() => setSize((z) => Math.min(1.8, +(z + 0.1).toFixed(1)))} /></Tooltip>
        <FindBox label="Find in this document" value={search.find} onChange={search.setFind} count={search.count} at={search.at} onStep={search.step} inputRef={box} />
      </div>
      <div className={s.desk} tabIndex={0} role="region" aria-label="Document">
        <article ref={page} className={s.page} style={{ zoom: size } as CSSProperties}>
          {blocks.length === 0 && <p>This document has no text in it.</p>}
          {blocks.map((b, n) => {
            // Named by the file while it is edited: a line added above must not move the caret's own.
            const i = b.at ?? n;
            const align = b.align as CSSProperties['textAlign'];
            if (b.type === 'heading') {
              const level = Math.min(5, b.level ?? 1);
              const Tag = `h${Math.max(1, level)}` as 'h1';
              return <Tag key={i} data-block={n} style={{ fontSize: SIZES[level], color: b.color, textAlign: align, margin: n === 0 ? '0 0 6px' : `${level < 2 ? 28 : 20}px 0 8px` }}>{body(b, b.runs?.some((r) => r.c || r.i || r.v) ? say(b.runs, b.text) : b.text)}</Tag>;
            }
            if (b.type === 'subtitle') return <p key={i} style={{ color: b.color ?? '#5b6370', fontSize: 17, marginBottom: 24, textAlign: align }}>{body(b, b.text)}</p>;
            if (b.type === 'bullet' || b.type === 'number')
              return <div key={i} role="listitem" className={s.item} style={{ marginLeft: (b.depth ?? 0) * 22 }}><span aria-hidden={b.type === 'bullet' || undefined}>{b.type === 'number' ? b.mark ?? `${b.n}.` : '•'}</span><span>{body(b)}</span></div>;
            if (b.type === 'quote') return <blockquote key={i} className={s.quote} style={{ color: b.color }}>{body(b)}</blockquote>;
            if (b.type === 'table') return table(b, n);
            if (b.type === 'image') return <InnerPicture key={i} className={s.image} assetId={assetId} pic={b.ref!} alt={b.alt ?? ''} style={{ width: b.w ? `min(100%, ${Math.round(b.w * 1.333)}px)` : undefined }} />;
            if (b.type === 'break') return <hr key={i} className={s.break} />;
            return <p key={i} style={{ textAlign: align }}>{body(b)}</p>;
          })}
          {cut && <p style={{ color: '#5b6370' }}>The rest of this document isn’t shown here. Download it to read it all.</p>}
        </article>
      </div>
    </div>
  );
}
