import { useMemo, useRef, type CSSProperties } from 'react';
import { Menu, MenuItem, MenuList, MenuPopover, MenuTrigger, Button, Caption1, makeStyles, tokens } from '@fluentui/react-components';
import { PnxList } from '@primnox/ui';
import { API } from '../../lib/crs';

type Run = { t?: string; b?: 1; i?: 1; u?: 1; x?: 1; code?: 1; c?: string; href?: string };
type DocCell = { runs: Run[]; bg?: string; align?: string; span?: number };
export type DocBlock = {
  type: 'heading' | 'subtitle' | 'paragraph' | 'bullet' | 'number' | 'quote' | 'table' | 'image' | 'break';
  text: string;
  runs?: Run[];
  level?: number;
  depth?: number;
  n?: number;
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
  bar: { flex: 'none', display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
  desk: { flex: 1, minHeight: 0, overflow: 'auto', borderRadius: '8px', backgroundColor: tokens.colorNeutralBackground4, padding: 'clamp(0px, 2.5cqw, 24px)', containerType: 'inline-size' },
  // Paper is white in a dark app too: the document's own colours were chosen for it.
  page: {
    maxWidth: '760px', margin: '0 auto', minHeight: '100%', boxSizing: 'border-box', padding: 'clamp(20px, 8cqw, 72px)', backgroundColor: '#fff', color: '#1b1f24', colorScheme: 'light',
    boxShadow: '0 8px 30px -18px rgba(0,0,0,.6)', borderRadius: '2px', fontFamily: '"Segoe UI", system-ui, sans-serif', fontSize: '15px', lineHeight: 1.55, overflowWrap: 'break-word',
    '& p': { margin: '0 0 10px' },
    '& h1, & h2, & h3, & h4, & h5': { lineHeight: 1.2, fontWeight: 600, textWrap: 'balance', scrollMarginTop: '16px' },
    '& a': { color: '#1d4ed8' },
  },
  item: { display: 'grid', gridTemplateColumns: '22px minmax(0, 1fr)', margin: '0 0 5px' },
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
export function DocViewer({ blocks, assetId }: { blocks: DocBlock[]; assetId: string }) {
  const s = useStyles();
  const page = useRef<HTMLElement>(null);
  const heads = useMemo(() => blocks.map((b, i) => ({ b, i })).filter(({ b }) => b.type === 'heading'), [blocks]);
  const words = useMemo(() => blocks.reduce((n, b) => n + (b.text || (b.rows ?? []).flat().join(' ')).split(/\s+/).filter(Boolean).length, 0), [blocks]);

  const say = (runs: Run[] | undefined, text: string) =>
    !runs?.length ? text : runs.map((r, k) => {
      const look: CSSProperties = {
        fontWeight: r.b ? 600 : undefined, fontStyle: r.i ? 'italic' : undefined, textDecoration: r.u ? 'underline' : r.x ? 'line-through' : undefined, color: r.c, whiteSpace: 'pre-wrap',
      };
      const inner = <span key={k} style={look} className={r.code ? s.code : undefined}>{r.t}</span>;
      return r.href ? <a key={k} href={r.href} target="_blank" rel="noreferrer noopener">{inner}</a> : inner;
    });
  const table = (b: DocBlock, i: number) => {
    const rows: DocCell[][] = b.cells ?? (b.rows ?? []).map((r) => r.map((t) => ({ runs: [{ t }] })));
    if (rows.length === 1 && rows[0]!.length === 1) return <div key={i} className={s.callout} style={{ backgroundColor: rows[0]![0]!.bg }}>{say(rows[0]![0]!.runs, '')}</div>;
    const line = (r: DocCell[], k: number, Tag: 'td' | 'th') => (
      <tr key={k}>{r.map((c, n) => <Tag key={n} colSpan={c.span} scope={Tag === 'th' ? 'col' : undefined} style={{ textAlign: c.align as CSSProperties['textAlign'], backgroundColor: c.bg }}>{say(c.runs, '')}</Tag>)}</tr>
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
    <div className={s.root}>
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
        <Caption1>{words.toLocaleString()} words · about {Math.max(1, Math.round(words / 230))} min to read</Caption1>
      </div>
      <div className={s.desk} tabIndex={0} role="region" aria-label="Document">
        <article ref={page} className={s.page}>
          {blocks.length === 0 && <p>This document has no text in it.</p>}
          {blocks.map((b, i) => {
            const align = b.align as CSSProperties['textAlign'];
            if (b.type === 'heading') {
              const level = Math.min(5, b.level ?? 1);
              const Tag = `h${Math.max(1, level)}` as 'h1';
              return <Tag key={i} data-block={i} style={{ fontSize: SIZES[level], color: b.color, textAlign: align, margin: i === 0 ? '0 0 6px' : `${level < 2 ? 28 : 20}px 0 8px` }}>{b.text}</Tag>;
            }
            if (b.type === 'subtitle') return <p key={i} style={{ color: b.color ?? '#5b6370', fontSize: 17, marginBottom: 24, textAlign: align }}>{b.text}</p>;
            if (b.type === 'bullet' || b.type === 'number')
              return <div key={i} role="listitem" className={s.item} style={{ marginLeft: (b.depth ?? 0) * 22 }}><span aria-hidden="true">{b.type === 'number' ? `${b.n}.` : '•'}</span><span>{say(b.runs, b.text)}</span></div>;
            if (b.type === 'quote') return <blockquote key={i} className={s.quote} style={{ color: b.color }}>{say(b.runs, b.text)}</blockquote>;
            if (b.type === 'table') return table(b, i);
            if (b.type === 'image') return <img key={i} className={s.image} src={`${API}/assets/${assetId}/slide-image/${b.ref}`} alt={b.alt ?? ''} style={{ width: b.w ? `min(100%, ${Math.round(b.w * 1.333)}px)` : undefined }} />;
            if (b.type === 'break') return <hr key={i} className={s.break} />;
            return <p key={i} style={{ textAlign: align }}>{say(b.runs, b.text)}</p>;
          })}
        </article>
      </div>
    </div>
  );
}
