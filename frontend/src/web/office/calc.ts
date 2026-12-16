/* Formulas, worked out as a cell is edited. Excel works everything out again when it opens the
 * file; this is so the total under a column moves when a number in it does. What isn't here
 * (array formulas, finance functions) is left for Excel and counted, never guessed. */
import { place, type Book } from './sheet';

export type Value = number | string | boolean | null | Bad;
export class Bad {
  constructor(readonly code: string) {}
}
/** A formula this can't work out; Excel may. */
class Beyond extends Error {}
/** A formula nobody could: a bracket or a quote left open. */
export class Unfinished extends Error {}

type Ref = { sheet: string; r1: number; c1: number; r2: number; c2: number };
type Node =
  | { k: 'v'; v: Value }
  | { k: 'ref'; ref: Ref }
  | { k: 'fn'; name: string; args: (Node | null)[] }
  | { k: 'op'; op: string; a: Node; b?: Node }
  | { k: 'beyond' };

const ROWS = 1_048_576;
const COLS = 16_384;
const TOKEN =
  /\s*(?:("(?:[^"]|"")*")|(#(?:DIV\/0!|N\/A|NAME\?|NULL!|NUM!|REF!|VALUE!))|((?:'(?:[^']|'')+'|[\p{L}_][\p{L}\d_.]*)!)?(\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?|\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}|\$?\d+:\$?\d+)(?![\p{L}\d_(.])|((?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)|([\p{L}_\\][\p{L}\d_.]*)|(<=|>=|<>|[-+*/^&=<>%(),;:{}\[\]@#]))/uy;

function reference(sheet: string, text: string): Ref {
  const [a, b = a] = text.replace(/\$/g, '').split(':') as [string, string?];
  if (/^\d+$/.test(a)) return { sheet, r1: Number(a), r2: Number(b), c1: 1, c2: COLS };
  if (/^[A-Za-z]+$/.test(a)) return { sheet, r1: 1, r2: ROWS, c1: place(`${a}1`)[1], c2: place(`${b}1`)[1] };
  const [p, q] = [place(a), place(b!)];
  return { sheet, r1: Math.min(p[0], q[0]), c1: Math.min(p[1], q[1]), r2: Math.max(p[0], q[0]), c2: Math.max(p[1], q[1]) };
}

/** A formula as a tree. `home` is the sheet it is on. */
export function read(formula: string, home: string, names: Map<string, string> = new Map(), deep = 0): Node {
  const src = formula.replace(/^=/, '');
  const toks: { t: string; v: string; sheet?: string }[] = [];
  TOKEN.lastIndex = 0;
  let depth = 0;
  while (TOKEN.lastIndex < src.length) {
    if (!src.slice(TOKEN.lastIndex).trim()) break;
    const m = TOKEN.exec(src);
    if (!m) throw new Unfinished();
    const [, str, err, sheet, ref, numb, name, op] = m;
    if (str !== undefined) toks.push({ t: 's', v: str.slice(1, -1).replace(/""/g, '"') });
    else if (err) toks.push({ t: 'e', v: err });
    else if (ref) toks.push({ t: 'r', v: ref, sheet: sheet ? sheet.slice(0, -1).replace(/^'|'$/g, '').replace(/''/g, "'") : home });
    else if (numb) toks.push({ t: 'n', v: numb });
    else if (name) toks.push({ t: 'w', v: name });
    else {
      depth += op === '(' ? 1 : op === ')' ? -1 : 0;
      if (depth < 0) throw new Unfinished();
      toks.push({ t: 'o', v: op! });
    }
  }
  if (depth || !toks.length) throw new Unfinished();
  // Arrays, table columns and spilled ranges: for Excel.
  if (toks.some((x) => x.t === 'o' && '{}[]@#'.includes(x.v))) return { k: 'beyond' };
  let i = 0;
  const is = (v: string) => toks[i]?.t === 'o' && toks[i]!.v === v;
  const LEVELS = [['=', '<>', '<', '>', '<=', '>='], ['&'], ['+', '-'], ['*', '/'], ['^']];
  const level = (n: number): Node => {
    if (n === LEVELS.length) return unary();
    let a = level(n + 1);
    while (toks[i]?.t === 'o' && LEVELS[n]!.includes(toks[i]!.v)) {
      const op = toks[i++]!.v;
      a = { k: 'op', op, a, b: level(n + 1) };
    }
    return a;
  };
  const unary = (): Node => {
    if (is('-') || is('+')) return { k: 'op', op: toks[i++]!.v === '-' ? 'neg' : 'pos', a: unary() };
    let a = atom();
    while (is('%')) {
      i++;
      a = { k: 'op', op: '%', a };
    }
    return a;
  };
  const atom = (): Node => {
    const t = toks[i++];
    if (!t) throw new Unfinished();
    if (t.t === 's') return { k: 'v', v: t.v };
    if (t.t === 'n') return { k: 'v', v: Number(t.v) };
    if (t.t === 'e') return { k: 'v', v: new Bad(t.v) };
    if (t.t === 'r') return { k: 'ref', ref: reference(t.sheet!, t.v) };
    if (t.t === 'w') {
      const name = t.v.toUpperCase().replace(/^_XLFN\.(_XLWS\.)?/, '');
      if (is('(')) {
        i++;
        const args: (Node | null)[] = [];
        while (!is(')')) {
          if (is(',') || is(';')) args.push(null);
          else args.push(level(0));
          if (is(',') || is(';')) {
            i++;
            if (is(')')) args.push(null);
          } else if (!is(')')) throw new Unfinished();
        }
        i++;
        return { k: 'fn', name, args };
      }
      if (name === 'TRUE' || name === 'FALSE') return { k: 'v', v: name === 'TRUE' };
      const named = names.get(name);
      return named && deep < 5 ? read(named, home, names, deep + 1) : { k: 'beyond' };
    }
    if (t.v === '(') {
      const a = level(0);
      if (!is(')')) throw new Unfinished();
      i++;
      return a;
    }
    throw new Unfinished();
  };
  const out = level(0);
  if (i < toks.length) throw new Unfinished();
  return out;
}

const refsIn = (n: Node | null): Ref[] => (!n ? [] : n.k === 'ref' ? [n.ref] : n.k === 'fn' ? n.args.flatMap(refsIn) : n.k === 'op' ? [...refsIn(n.a), ...refsIn(n.b ?? null)] : []);
/** The places a formula this can't read mentions. */
const mentioned = (f: string, home: string): Ref[] =>
  [...f.replace(/"[^"]*"/g, '').matchAll(/(?:('(?:[^']|'')+'|[\p{L}_][\p{L}\d_.]*)!)?(\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)(?![\p{L}\d_(])/giu)].map((m) => reference(m[1]?.replace(/^'|'$/g, '').replace(/''/g, "'") ?? home, m[2]!));

const DIV = new Bad('#DIV/0!');
const VALUE = new Bad('#VALUE!');
const NA = new Bad('#N/A');
const NUM = new Bad('#NUM!');

const text = (v: Value): string => (v === null ? '' : typeof v === 'boolean' ? (v ? 'TRUE' : 'FALSE') : v instanceof Bad ? v.code : typeof v === 'number' ? String(Number(v.toPrecision(15))) : v);
function number(v: Value): number {
  if (v instanceof Bad) throw v;
  if (v === null) return 0;
  if (typeof v === 'boolean') return Number(v);
  if (typeof v === 'number') return v;
  const n = v.trim() === '' ? NaN : Number(v.replace(/,(?=\d{3}\b)/g, '').replace(/%$/, ''));
  if (!Number.isFinite(n)) throw VALUE;
  return /%$/.test(v) ? n / 100 : n;
}
const truth = (v: Value): boolean => (typeof v === 'string' ? (/^true$/i.test(v) ? true : /^false$/i.test(v) ? false : (() => { throw VALUE; })()) : number(v) !== 0);
const rank = (v: Value) => (typeof v === 'number' ? 0 : typeof v === 'string' ? 1 : 2);
function compare(a: Value, b: Value): number {
  for (const v of [a, b]) if (v instanceof Bad) throw v;
  if (a === null) a = typeof b === 'string' ? '' : typeof b === 'boolean' ? false : 0;
  if (b === null) b = typeof a === 'string' ? '' : typeof a === 'boolean' ? false : 0;
  if (rank(a) !== rank(b)) return rank(a) - rank(b);
  if (typeof a === 'string') return a.toLowerCase() < (b as string).toLowerCase() ? -1 : a.toLowerCase() > (b as string).toLowerCase() ? 1 : 0;
  return Number(a) - Number(b);
}
/** ">=10", "Paid", "Jo*": the tests SUMIF and COUNTIF take. */
function matcher(want: Value): (v: Value) => boolean {
  if (typeof want !== 'string') return (v) => v !== null && !(v instanceof Bad) && compare(v, want) === 0;
  const m = /^(<=|>=|<>|=|<|>)?([\s\S]*)$/.exec(want)!;
  const op = m[1] ?? '=';
  const n = m[2]!.trim() === '' ? NaN : Number(m[2]);
  if (Number.isFinite(n))
    return (v) => {
      if (typeof v !== 'number') return op === '<>';
      return op === '=' ? v === n : op === '<>' ? v !== n : op === '<' ? v < n : op === '>' ? v > n : op === '<=' ? v <= n : v >= n;
    };
  if (op !== '=' && op !== '<>') return (v) => typeof v === 'string' && (op[0] === '<' ? compare(v, m[2]!) < 0 : compare(v, m[2]!) > 0) !== (op.length === 2 && compare(v, m[2]!) === 0 ? true : false);
  const like = new RegExp(`^${m[2]!.replace(/[.+^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*').replace(/\?/g, '.')}$`, 'i');
  return (v) => (v instanceof Bad ? false : like.test(text(v)) === (op === '='));
}
/** Halves go away from zero, and 1.005 is a half although it isn't stored as one. */
function rounded(v: number, places: number, how: (n: number) => number = Math.round): number {
  const k = 10 ** Math.trunc(places);
  const x = Number((Math.abs(v) * k).toPrecision(15));
  return (Math.sign(v) * how(x)) / k;
}

type Get = (sheet: string, r: number, c: number) => Value;
type Area = { rows: number; cols: number; at: (r: number, c: number) => Value };

export function evaluate(tree: Node, get: Get, size: (sheet: string) => [number, number]): Value {
  const area = (n: Node | null): Area => {
    if (n?.k === 'ref') {
      const { sheet, r1, c1, r2, c2 } = n.ref;
      // A whole column is as long as what is in it.
      const [h, w] = size(sheet);
      return { rows: (r2 === ROWS ? Math.max(h, r1) : r2) - r1 + 1, cols: (c2 === COLS ? Math.max(w, c1) : c2) - c1 + 1, at: (r, c) => get(sheet, r1 + r, c1 + c) };
    }
    const v = one(n);
    return { rows: 1, cols: 1, at: () => v };
  };
  const cells = (a: Area): Value[] => {
    if (a.rows * a.cols > 500_000) throw new Beyond();
    const out: Value[] = [];
    for (let r = 0; r < a.rows; r++) for (let c = 0; c < a.cols; c++) out.push(a.at(r, c));
    return out;
  };
  /** Numbers as SUM counts them: in a range only real numbers, written in the formula anything that reads as one. */
  const numbers = (args: (Node | null)[]): number[] =>
    args.flatMap((n) => {
      if (n?.k !== 'ref') return n ? [number(one(n))] : [];
      return cells(area(n)).flatMap((v) => {
        if (v instanceof Bad) throw v;
        return typeof v === 'number' ? [v] : [];
      });
    });
  const one = (n: Node | null): Value => {
    if (!n) return null;
    if (n.k === 'beyond') throw new Beyond();
    if (n.k === 'v') return n.v;
    if (n.k === 'ref') {
      if (n.ref.r1 !== n.ref.r2 || n.ref.c1 !== n.ref.c2) throw new Beyond();
      return get(n.ref.sheet, n.ref.r1, n.ref.c1);
    }
    if (n.k === 'op') {
      const a = one(n.a);
      if (n.op === 'neg') return -number(a);
      if (n.op === 'pos') return a;
      if (n.op === '%') return number(a) / 100;
      const b = one(n.b!);
      if (n.op === '&') {
        for (const v of [a, b]) if (v instanceof Bad) throw v;
        return text(a) + text(b);
      }
      const cmp = { '=': (x: number) => x === 0, '<>': (x: number) => x !== 0, '<': (x: number) => x < 0, '>': (x: number) => x > 0, '<=': (x: number) => x <= 0, '>=': (x: number) => x >= 0 }[n.op];
      if (cmp) return cmp(compare(a, b));
      const [x, y] = [number(a), number(b)];
      if (n.op === '/' && y === 0) throw DIV;
      const out = n.op === '+' ? x + y : n.op === '-' ? x - y : n.op === '*' ? x * y : n.op === '/' ? x / y : x ** y;
      if (!Number.isFinite(out)) throw NUM;
      // 0.3 - 0.1 - 0.2 is nothing, as Excel shows it.
      return (n.op === '+' || n.op === '-') && Math.abs(out) < 1e-15 * Math.max(Math.abs(x), Math.abs(y)) ? 0 : out;
    }
    return call(n.name, n.args);
  };
  const call = (name: string, args: (Node | null)[]): Value => {
    const a = (i: number) => one(args[i] ?? null);
    const num = (i: number, or?: number) => (args[i] == null && or !== undefined ? or : number(a(i)));
    const str = (i: number) => {
      const v = a(i);
      if (v instanceof Bad) throw v;
      return text(v);
    };
    const picks = (pairs: (Node | null)[]): boolean[] => {
      let keep: boolean[] = [];
      for (let i = 0; i < pairs.length; i += 2) {
        const test = matcher(one(pairs[i + 1] ?? null));
        cells(area(pairs[i]!)).forEach((v, k) => (keep[k] = (i ? !!keep[k] : true) && test(v)));
      }
      return keep;
    };
    const kept = (values: Value[], keep: boolean[]) => values.filter((v, i): v is number => !!keep[i] && typeof v === 'number');
    const add = (l: number[]) => Number(l.reduce((x, y) => x + y, 0).toPrecision(15));
    const mean = (l: number[]) => {
      if (!l.length) throw DIV;
      return add(l) / l.length;
    };
    switch (name) {
      case 'SUM': return add(numbers(args));
      case 'AVERAGE': return mean(numbers(args));
      case 'MIN': return Math.min(...(numbers(args).length ? numbers(args) : [0]));
      case 'MAX': return Math.max(...(numbers(args).length ? numbers(args) : [0]));
      case 'PRODUCT': return numbers(args).reduce((x, y) => x * y, 1);
      case 'COUNT': return args.reduce((n, x) => n + (x?.k === 'ref' ? cells(area(x)) : [one(x)]).filter((v) => typeof v === 'number').length, 0);
      case 'COUNTA': return args.reduce((n, x) => n + cells(area(x)).filter((v) => v !== null).length, 0);
      case 'COUNTBLANK': return cells(area(args[0]!)).filter((v) => v === null || v === '').length;
      case 'MEDIAN': {
        const l = numbers(args).sort((x, y) => x - y);
        if (!l.length) throw NUM;
        return l.length % 2 ? l[(l.length - 1) / 2]! : (l[l.length / 2 - 1]! + l[l.length / 2]!) / 2;
      }
      case 'ROUND': return rounded(num(0), num(1, 0));
      case 'ROUNDUP': return rounded(num(0), num(1, 0), Math.ceil);
      case 'ROUNDDOWN': case 'TRUNC': return rounded(num(0), num(1, 0), Math.floor);
      case 'INT': return Math.floor(num(0));
      case 'ABS': return Math.abs(num(0));
      case 'SQRT': if (num(0) < 0) throw NUM; return Math.sqrt(num(0));
      case 'POWER': return num(0) ** num(1);
      case 'MOD': if (!num(1)) throw DIV; return num(0) - num(1) * Math.floor(num(0) / num(1));
      case 'IF': return truth(a(0)) ? (args.length > 1 ? a(1) ?? 0 : true) : args.length > 2 ? a(2) ?? 0 : false;
      case 'IFERROR': case 'IFNA':
        try {
          const v = a(0);
          if (v instanceof Bad) throw v;
          return v;
        } catch (e) {
          if (!(e instanceof Bad) || (name === 'IFNA' && e.code !== '#N/A')) throw e;
          return a(1) ?? 0;
        }
      case 'AND': return args.flatMap((x) => cells(area(x))).filter((v) => v !== null && (typeof v !== 'string')).every(truth);
      case 'OR': return args.flatMap((x) => cells(area(x))).filter((v) => v !== null && (typeof v !== 'string')).some(truth);
      case 'NOT': return !truth(a(0));
      case 'SUMIF': case 'AVERAGEIF': {
        const l = kept(cells(area(args[2] ?? args[0]!)), picks([args[0]!, args[1]!]));
        return name === 'SUMIF' ? add(l) : mean(l);
      }
      case 'SUMIFS': case 'AVERAGEIFS': {
        const l = kept(cells(area(args[0]!)), picks(args.slice(1)));
        return name === 'SUMIFS' ? add(l) : mean(l);
      }
      case 'COUNTIF': case 'COUNTIFS': return picks(args).filter(Boolean).length;
      case 'SUMPRODUCT': {
        if (!args.every((x) => x?.k === 'ref')) throw new Beyond();
        const all = args.map((x) => cells(area(x)));
        if (all.some((l) => l.length !== all[0]!.length)) throw VALUE;
        return add(all[0]!.map((_, i) => all.reduce((p, l) => { const v = l[i]!; if (v instanceof Bad) throw v; return p * (typeof v === 'number' ? v : 0); }, 1)));
      }
      case 'CONCAT': case 'CONCATENATE': return args.flatMap((x) => cells(area(x))).map((v) => { if (v instanceof Bad) throw v; return text(v); }).join('');
      case 'LEFT': return str(0).slice(0, num(1, 1));
      case 'RIGHT': return num(1, 1) ? str(0).slice(-num(1, 1)) : '';
      case 'MID': return str(0).slice(num(1) - 1, num(1) - 1 + num(2));
      case 'LEN': return str(0).length;
      case 'UPPER': return str(0).toUpperCase();
      case 'LOWER': return str(0).toLowerCase();
      case 'TRIM': return str(0).trim().replace(/ +/g, ' ');
      case 'ISBLANK': return a(0) === null;
      case 'ISNUMBER': return typeof a(0) === 'number';
      case 'INDEX': {
        const t = area(args[0]!);
        let [r, c] = [num(1, 0), num(2, 0)];
        if (t.rows === 1 && args.length < 3) [r, c] = [1, r];
        if (!r || (!c && t.cols > 1)) throw new Beyond();
        if (r > t.rows || (c || 1) > t.cols) throw new Bad('#REF!');
        return t.at(r - 1, (c || 1) - 1);
      }
      case 'MATCH': {
        if (num(2, 1) !== 0) throw new Beyond();
        const want = a(0);
        const at = cells(area(args[1]!)).findIndex(matcher(want));
        if (at < 0) throw NA;
        return at + 1;
      }
      case 'VLOOKUP': {
        if (args.length < 4 || truth(a(3))) throw new Beyond();
        const t = area(args[1]!);
        const [test, col] = [matcher(a(0)), num(2)];
        if (col < 1 || col > t.cols) throw new Bad('#REF!');
        for (let r = 0; r < t.rows; r++) if (test(t.at(r, 0))) return t.at(r, col - 1);
        throw NA;
      }
      case 'XLOOKUP': {
        if (args.length > 4) throw new Beyond();
        const at = cells(area(args[1]!)).findIndex(matcher(a(0)));
        if (at >= 0) return cells(area(args[2]!))[at] ?? null;
        if (args[3]) return a(3);
        throw NA;
      }
      default: throw new Beyond();
    }
  };
  return one(tree);
}

const key = (sheet: string, r: number, c: number) => `${sheet}\n${r},${c}`;

/** Every formula the changed cells reach, worked out again. `late` are the ones left to Excel. */
export function again(book: Book, changed: { sheet: string; r: number; c: number }[]): { done: Map<string, { sheet: string; r: number; c: number; v: Value }>; late: number } {
  type F = { sheet: string; r: number; c: number; tree: Node | null; array: boolean };
  const formulas = new Map<string, F>();
  const single = new Map<string, F[]>();
  const wide: { ref: Ref; f: F }[] = [];
  for (const [sheet, page] of book.pages)
    for (const [r, row] of page.cells)
      for (const [c, raw] of row) {
        const f = raw.f ?? (raw.el && Array.from(raw.el.children).some((x) => x.localName === 'f' && x.textContent) ? raw.text : null);
        if (!f?.startsWith('=')) continue;
        const kind = raw.el && Array.from(raw.el.children).find((x) => x.localName === 'f')?.getAttribute('t');
        const one: F = { sheet, r, c, tree: null, array: kind === 'array' || kind === 'dataTable' };
        let refs: Ref[];
        try {
          one.tree = read(f, sheet, book.names);
          refs = one.tree.k === 'beyond' ? mentioned(f, sheet) : refsIn(one.tree);
        } catch {
          refs = mentioned(f, sheet);
        }
        formulas.set(key(sheet, r, c), one);
        for (const ref of refs) {
          if (ref.r1 !== ref.r2 || ref.c1 !== ref.c2) wide.push({ ref, f: one });
          else {
            const k = key(ref.sheet, ref.r1, ref.c1);
            single.set(k, [...(single.get(k) ?? []), one]);
          }
        }
      }
  const dirty = new Set<string>();
  const next = changed.map((x) => ({ ...x }));
  for (const x of next) if (formulas.has(key(x.sheet, x.r, x.c))) dirty.add(key(x.sheet, x.r, x.c));
  while (next.length) {
    const x = next.pop()!;
    const hit = [...(single.get(key(x.sheet, x.r, x.c)) ?? []), ...wide.filter(({ ref }) => ref.sheet === x.sheet && x.r >= ref.r1 && x.r <= ref.r2 && x.c >= ref.c1 && x.c <= ref.c2).map((w) => w.f)];
    for (const f of hit) {
      const k = key(f.sheet, f.r, f.c);
      if (!dirty.has(k)) {
        dirty.add(k);
        next.push(f);
      }
    }
  }
  const done = new Map<string, { sheet: string; r: number; c: number; v: Value }>();
  const late = new Set<string>();
  const doing = new Set<string>();
  const size = (sheet: string): [number, number] => book.pages.get(sheet)?.last ?? [1, 1];
  const get: Get = (sheet, r, c) => {
    const k = key(sheet, r, c);
    const page = book.pages.get(sheet);
    if (!page) throw new Bad('#REF!');
    if (dirty.has(k)) {
      if (late.has(k)) throw new Beyond();
      if (!done.has(k)) work(k);
      if (late.has(k)) throw new Beyond();
      return done.get(k)!.v;
    }
    const raw = page.cells.get(r)?.get(c);
    if (!raw || raw.v === null) return null;
    if (raw.n) return Number(raw.v);
    const t = raw.el?.getAttribute('t');
    if (t === 'b') return raw.text === 'TRUE';
    if (t === 'e') return new Bad(raw.text);
    if (formulas.has(k) && raw.text.startsWith('=') && !raw.f) throw new Beyond(); // never worked out
    return raw.text;
  };
  function work(k: string): void {
    const f = formulas.get(k)!;
    if (doing.has(k) || !f.tree || f.array) {
      late.add(k);
      return;
    }
    doing.add(k);
    let v: Value;
    try {
      v = evaluate(f.tree, get, size) ?? 0;
    } catch (e) {
      if (e instanceof Bad) v = e;
      else {
        // Not this one's to say (or it goes round in a circle): Excel will.
        doing.delete(k);
        late.add(k);
        return;
      }
    }
    doing.delete(k);
    done.set(k, { sheet: f.sheet, r: f.r, c: f.c, v });
  }
  for (const k of dirty) if (!done.has(k) && !late.has(k)) work(k);
  for (const k of late) done.delete(k);
  return { done, late: late.size };
}
