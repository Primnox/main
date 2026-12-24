/* How a note begins, as a person would read it, for its tile on the wall (NotesWall.tsx). Parsed, as plainText.ts is, so
 * no star, hash or fence is ever shown, and what isn't words (a table, a picture, code, a diagram) is said by its name:
 * its source is of no use to someone looking for a note. */
import { unified } from 'unified';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import remarkParse from 'remark-parse';
import { languageLabel } from '../artifactMeta';
import { cardsAsText, isCards, readCards, tidyCards } from '../cards';
import { bracketMath, healStreaming, nestedTooDeep, protectCurrency } from '../markdownText';

export type What = 'table' | 'picture' | 'code' | 'diagram' | 'formula';
export type Line = {
  text: string;
  /** From a checklist: whether it is done. */
  tick?: boolean;
  /** From a list: its bullet or its number. */
  point?: string;
  head?: boolean;
  /** Not the note's words but the name of what is there. */
  is?: What;
};
export type Glimpse = {
  lines: Line[];
  /** What it is when there is nothing else in it: which drawing the tile has. */
  only: What | null;
};

type Node = { type: string; value?: string; children?: Node[]; [k: string]: any };
const parser = unified().use(remarkParse).use(remarkGfm).use(remarkMath);

/** Written as HTML in the note: its words. Read, never run or fetched: a document made this way has no window. */
function htmlWords(html: string): string {
  const spaced = html.replace(/<(script|style)\b[\s\S]*?(?:<\/\1>|$)/gi, '').replace(/<(?:br|\/p|\/li|\/div|\/tr|\/h\d|\/summary)\b[^>]*>/gi, '\n$&');
  return new DOMParser().parseFromString(spaced, 'text/html').body.textContent ?? '';
}

const said = (n: Node): string => (n.children ?? []).map(inline).join('');
const everyWord = (n: Node): string => n.value ?? (n.children ?? []).map(everyWord).join('');
function inline(n: Node): string {
  switch (n.type) {
    case 'text':
    case 'inlineCode':
      return n.value ?? '';
    // Letters and figures read as they are (x + 1); the rest is TeX.
    case 'inlineMath':
      return /[\\{}]/.test(n.value ?? '') ? '(a formula)' : n.value ?? '';
    case 'break':
      return '\n';
    // Crossed out is not what the note says any more.
    case 'delete':
    case 'image':
    case 'imageReference':
    case 'footnoteReference':
    case 'html':
      return '';
    default:
      return said(n);
  }
}
const tidy = (s: string) => s.replace(/[^\S\n]+/g, ' ').trim();
/** Its own lines, as the open note keeps them (markdownText.ts, remarkSoftBreaks). */
const linesOf = (text: string): string[] => text.split('\n').map(tidy).filter(Boolean);

const picture = (alt: unknown): Line => {
  const name = tidy(String(alt ?? '')).replace(/\n/g, ' ');
  return { text: name ? `A picture: ${name}` : 'A picture', is: 'picture' };
};
const pictures = (n: Node): Line[] => (n.type === 'image' || n.type === 'imageReference' ? [picture(n.alt)] : (n.children ?? []).flatMap(pictures));

function code(lang: string, value: string): Line[] {
  if (isCards(lang, value)) return readCards(value) ? linesOf(cardsAsText(value)).map((l) => ({ text: l.replace(/^[•☑☐]\s*/, ''), ...(/^[☑☐]/.test(l) ? { tick: l[0] === '☑' } : l[0] === '•' ? { point: '•' } : {}) })) : [];
  if (/^mermaid$/i.test(lang)) return [{ text: 'A diagram', is: 'diagram' }];
  if (/^svg$/i.test(lang)) return [picture('')];
  return [{ text: /^(?:text|txt|plain|plaintext)?$/i.test(lang) ? 'Code' : `Code in ${languageLabel(lang)}`, is: 'code' }];
}

function read(n: Node): Line[] {
  switch (n.type) {
    case 'heading':
      return linesOf(said(n)).map((text) => ({ text, head: true }));
    case 'paragraph': {
      const words = linesOf(said(n));
      const seen = words.length ? [] : pictures(n);
      // A thing to do that was crossed out as well as ticked is still what the line is about.
      return seen.length ? seen : (words.length || !n.children?.some((c) => c.type === 'delete') ? words : linesOf(everyWord(n))).map((text) => ({ text }));
    }
    case 'code':
      return code(n.lang ?? '', n.value ?? '');
    case 'math':
      return [{ text: 'A formula', is: 'formula' }];
    case 'table': {
      const names = (n.children?.[0]?.children ?? []).map((c) => tidy(said(c))).filter(Boolean);
      return [{ text: names.length ? `A table: ${names.join(', ')}` : 'A table', is: 'table' }];
    }
    case 'blockquote':
      return (n.children ?? []).flatMap(read).map((l) => ({ ...l, text: l.text.replace(/^\[!\w+\]\s*/, '') })).filter((l) => l.text);
    case 'list': {
      let number = typeof n.start === 'number' ? n.start : 1;
      return (n.children ?? []).flatMap((item) => {
        const [first, ...rest] = (item.children ?? []).flatMap(read);
        const point = n.ordered ? `${number++}.` : '•';
        if (!first) return [];
        if (first.is) return [first, ...rest];
        return [{ ...first, ...(typeof item.checked === 'boolean' ? { tick: item.checked } : { point }) }, ...rest];
      });
    }
    case 'html': {
      const html = n.value ?? '';
      const words = linesOf(htmlWords(html)).map((text) => ({ text }));
      return words.length ? words : /<(?:img|svg|picture)\b/i.test(html) ? [picture(/\balt=["']([^"']*)/i.exec(html)?.[1])] : [];
    }
    case 'definition':
    case 'footnoteDefinition':
    case 'thematicBreak':
      return [];
    default:
      return n.children ? n.children.flatMap(read) : linesOf(n.value ?? '').map((text) => ({ text }));
  }
}

/** Only the beginning came (backend workspaces/service.py, START_CHARS), and it may stop in the middle of a mark. A
 *  picture kept inside the note is a hundred thousand letters long, so a note that opens with one always does. */
const mend = (md: string) =>
  healStreaming(md.replace(/!\[([^\]]*)\]\([^)]*$/, '![$1](cut)').replace(/(^|[^!])\[([^\]]*)\]\([^)]*$/, '$1$2').replace(/<[a-z][^>]*$/i, (tag) => (/^<(?:img|svg)\b/i.test(tag) ? '![](cut)' : '')));

/** A title as it is meant. Models at times write one as a heading. */
export const plainTitle = (title: string): string =>
  title.replace(/^\s*#{1,6}\s+/, '').replace(/\*\*(.+?)\*\*/g, '$1').replace(/`([^`]+)`/g, '$1').trim() || 'Untitled note';

const SEVERAL: Record<What, string> = { table: 'Tables', picture: 'Pictures', code: 'Code', diagram: 'Diagrams', formula: 'Formulas' };

const same = (a: string, b: string) => a.localeCompare(b, undefined, { sensitivity: 'base' }) === 0;

export function glimpse(start: string, title = '', cut = false): Glimpse {
  const body = start.replace(/^---\n(?=[\w-]+:)[\s\S]*?\n---(?=\n|$)/, '');
  let lines: Line[];
  if (nestedTooDeep(body)) lines = linesOf(body.replace(/[>*#`_<-]+/g, ' ')).map((text) => ({ text }));
  else lines = read(parser.parse(protectCurrency(bracketMath(tidyCards(cut ? mend(body) : body)))) as Node);
  // The tile has the title already.
  if (lines.length && !lines[0].is && lines[0].tick === undefined && same(lines[0].text, plainTitle(title))) lines = lines.slice(1);
  // Five pictures one after another are said once.
  const all = lines.reduce<Line[]>((out, l) => {
    const last = out[out.length - 1];
    if (!l.is || last?.is !== l.is || (last.text !== l.text && last.text !== SEVERAL[l.is])) return [...out, l];
    return [...out.slice(0, -1), { ...l, text: SEVERAL[l.is] }];
  }, []);
  const rest = all.filter((l) => !l.head);
  const what = rest[0]?.is;
  return { lines: all, only: what && rest.every((l) => l.is === what) ? what : null };
}

/* A document that is a program, or a page of one: what it is, from its file's name, else from the kind a chat gave it. */
const PROGRAMS: Record<string, string> = {
  html: 'A web page', htm: 'A web page', react: 'A web app', jsx: 'A web app', tsx: 'A web app', python: 'A Python script', py: 'A Python script', node: 'A JavaScript program', js: 'A JavaScript program', mjs: 'A JavaScript program',
  ts: 'A TypeScript program', shell: 'A shell script', sh: 'A shell script', bash: 'A shell script', ps1: 'A PowerShell script', notebook: 'A notebook', ipynb: 'A notebook', css: 'A style sheet', csv: 'A table', json: 'Data', sql: 'A database query',
};
const PROSE_PATH = /\.(md|markdown|txt|rst)$/i;
/** Read as words, or said as what it is. The same rule as the open document's (CanvasBlock.tsx, isProse). */
export function program(kind: string, path: string | null | undefined, files = 1): string | null {
  const ext = /\.([a-z0-9]+)$/i.exec(path ?? '')?.[1]?.toLowerCase();
  if (ext ? PROSE_PATH.test(path!) : ['markdown', 'doc', 'text'].includes(kind)) return null;
  const what = PROGRAMS[ext ?? ''] ?? PROGRAMS[kind] ?? 'A document in code';
  return files > 1 ? `${what} in ${files} files` : what;
}
