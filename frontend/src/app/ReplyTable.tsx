import { Children, createContext, isValidElement, useContext, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { Button, Table, TableBody, TableHeaderCell, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { PnxCheck, PnxCopy, PnxDownload } from '@primnox/ui';
import { stamp } from './stamp';

/* A table in a reply you can use: click a heading to sort by it, copy it into a
 * spreadsheet, or save it as CSV. The rows are only drawn in another order; the
 * reply's own text never changes. */

export type Sort = { col: number; dir: 'ascending' | 'descending' } | null;
const SortContext = createContext<{ sort: Sort; by: (col: number) => void } | null>(null);

/** The number a cell shows ("$1,200", "45%", "−3.5 kg"), or null for words. */
export function cellNumber(text: string): number | null {
  if (text.length > 100) return null;      // words; and thousands of spaces inside would hold the window still
  const m = /^\p{Sc}?\s*([+\-−]?)\s*\p{Sc}?\s*(\d[\d,]*(?:\.\d+)?|\.\d+)\s*(?:%|[a-z°µ/²³]{0,6})$/iu.exec(text.trim());
  if (!m) return null;
  const n = Number(m[2].replace(/,/g, ''));
  return Number.isFinite(n) ? (m[1] === '-' || m[1] === '−' ? -n : n) : null;
}

/** Rows' places in sorted order. Numbers by value, words as a person would order them
 *  ("Item 2" before "Item 10"), blanks last either way, and equals left as they were. */
export function sortedOrder(cells: string[], dir: 'ascending' | 'descending'): number[] {
  const nums = cells.map((c) => (c.trim() ? cellNumber(c) : null));
  const numeric = cells.every((c, i) => !c.trim() || nums[i] !== null);
  const flip = dir === 'ascending' ? 1 : -1;
  return cells
    .map((_, i) => i)
    .sort((a, b) => {
      const blankA = !cells[a].trim();
      const blankB = !cells[b].trim();
      if (blankA || blankB) return Number(blankA) - Number(blankB) || a - b;
      const d = numeric ? nums[a]! - nums[b]! : cells[a].localeCompare(cells[b], undefined, { numeric: true, sensitivity: 'base' });
      return d ? d * flip : a - b;
    });
}

/** One CSV cell. A reply is untrusted text, and a spreadsheet runs a cell that starts
 *  like a formula, so those get the apostrophe that makes them plain words. */
export function csvCell(text: string): string {
  const t = /^[=+\-@\t\r]/.test(text) && cellNumber(text) === null ? `'${text}` : text;
  return /[",\r\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
}
const tsvCell = (text: string) => (/^[=+\-@]/.test(text) && cellNumber(text) === null ? `'${text}` : text).replace(/[\t\r\n]+/g, ' ');

const useStyles = makeStyles({
  root: {
    position: 'relative',
    // Room for the two buttons, which stood on the words of the next line.
    margin: '4px 0 28px',
    ':last-child': { marginBottom: '4px' },
    '& .pnx-table-tools': { opacity: 0 },
    ':hover .pnx-table-tools': { opacity: 1 },
    ':focus-within .pnx-table-tools': { opacity: 1 },
    '@media (hover: none)': { '& .pnx-table-tools': { opacity: 1 } },
  },
  tools: {
    display: 'flex',
    justifyContent: 'flex-end',
    gap: '2px',
    height: '28px',
    color: tokens.colorNeutralForeground3,
    transition: 'opacity 160ms',
    // Only there on hover: no empty band kept for them under every table.
    '@media (hover: hover)': { position: 'absolute', right: 0, top: '100%', zIndex: 1 },
  },
});

export function ReplyTable({ wrapClass, className, children }: { wrapClass: string; className: string; children: React.ReactNode }) {
  const s = useStyles();
  const [sort, setSort] = useState<Sort>(null);
  const [copied, setCopied] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const ctx = useMemo(
    () => ({
      sort,
      // Up, down, then back to the order the reply gave.
      by: (col: number) =>
        setSort((was) => (was?.col !== col ? { col, dir: 'ascending' } : was.dir === 'ascending' ? { col, dir: 'descending' } : null)),
    }),
    [sort],
  );
  const grid = () =>
    [...(root.current?.querySelectorAll('tr') ?? [])].map((r) => [...r.querySelectorAll('th,td')].map((c) => (c.textContent ?? '').trim()));
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(grid().map((r) => r.map(tsvCell).join('\t')).join('\n'));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      /* refused by the browser: the button simply doesn't turn into a tick */
    }
  };
  const save = () => {
    // The mark at the front is what makes Excel read it as UTF-8.
    const csv = `﻿${grid().map((r) => r.map(csvCell).join(',')).join('\r\n')}`;
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'table.csv';
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    stamp('Exported', 'table.csv exported.');
  };
  return (
    <div className={s.root} ref={root}>
      <div className={wrapClass}>
        <SortContext.Provider value={ctx}>
          <Table size="small" className={className} sortable>{children}</Table>
        </SortContext.Provider>
      </div>
      <div className={`pnx-table-tools ${s.tools}`} data-find-skip data-print-skip>
        <Tooltip content={copied ? 'Copied' : 'Copy table'} relationship="label">
          <Button size="small" appearance="subtle" icon={copied ? <PnxCheck className="pnx-pop" /> : <PnxCopy />} onClick={() => void copy()} />
        </Tooltip>
        <Tooltip content="Download as CSV" relationship="label">
          <Button size="small" appearance="subtle" icon={<PnxDownload />} onClick={save} />
        </Tooltip>
      </div>
    </div>
  );
}

/** A heading that sorts. Its column is read from the page: markdown doesn't say. */
export function SortHead({ className, align, justify, children }: { className: string; align?: React.CSSProperties['textAlign']; justify: string; children: React.ReactNode }) {
  const ctx = useContext(SortContext);
  const ref = useRef<HTMLTableCellElement>(null);
  const [col, setCol] = useState(-1);
  useLayoutEffect(() => setCol(ref.current?.cellIndex ?? -1), []);
  return (
    <TableHeaderCell
      ref={ref}
      className={className}
      style={{ textAlign: align }}
      // The label sits in a flex child, which ignores text-align: a right-
      // aligned number column had its heading stuck on the left.
      button={{ style: { justifyContent: justify } }}
      sortDirection={ctx?.sort?.col === col ? ctx.sort.dir : undefined}
      onClick={() => ctx?.by(ref.current?.cellIndex ?? col)}
    >
      {children}
    </TableHeaderCell>
  );
}

/** The rows, in the order asked for. */
export function SortBody({ children, textOf }: { children: React.ReactNode; textOf: (n: React.ReactNode) => string }) {
  const sort = useContext(SortContext)?.sort ?? null;
  const rows = Children.toArray(children).filter(isValidElement) as React.ReactElement<{ children?: React.ReactNode }>[];
  const cells = sort
    ? rows.map((r) => textOf(Children.toArray(r.props.children).filter(isValidElement)[sort.col]))
    : [];
  return <TableBody>{sort ? sortedOrder(cells, sort.dir).map((i) => rows[i]) : rows}</TableBody>;
}
