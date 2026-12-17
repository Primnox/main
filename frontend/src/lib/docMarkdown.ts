/* A document is kept as Markdown and edited as a page (app/artifact/DocEditor.tsx). This turns
 * one into the other.
 *
 * Going back, a block nobody touched is written exactly as it was: the same bullets, the same
 * line lengths, the same spacing. Only what was changed is written afresh, so the history shows
 * the edit and not a reformatted document. What the page can't edit (a diagram, a footnote, raw
 * HTML) stands in it whole, as an "island" that carries its own Markdown. */
import katex from 'katex';
import { toMarkdown } from 'mdast-util-to-markdown';
import { gfmToMarkdown } from 'mdast-util-gfm';
import { mathToMarkdown } from 'mdast-util-math';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import remarkParse from 'remark-parse';
import { unified } from 'unified';
import { protectCurrency } from '../app/markdownText';

// eslint-disable-next-line @typescript-eslint/no-explicit-any -- mdast, whose shape the parser guarantees
type Md = any;

const reader = unified().use(remarkParse).use(remarkGfm, { singleTilde: false }).use(remarkMath);
const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
/** Where a link in a document may go. Anything else keeps its words and loses its address. */
const safeHref = (u: string) => (/^(https?:|mailto:|tel:|#|\/(?!\/))/i.test(u.trim()) ? u.trim() : '');

/** Thrown by a piece the page can't edit: its whole block becomes an island. */
class Island extends Error {}

function inline(nodes: Md[]): string {
  return nodes
    .map((n: Md): string => {
      switch (n.type) {
        case 'text':
          // One line end in a paragraph is a line break here, as it is everywhere in Primnox.
          return esc(n.value).replace(/\n/g, '<br>');
        case 'strong':
          return `<strong>${inline(n.children)}</strong>`;
        case 'emphasis':
          return `<em>${inline(n.children)}</em>`;
        case 'delete':
          return `<s>${inline(n.children)}</s>`;
        case 'inlineCode':
          return `<code>${esc(n.value)}</code>`;
        case 'break':
          return '<br>';
        case 'link':
          return `<a href="${esc(safeHref(n.url))}">${inline(n.children)}</a>`;
        case 'inlineMath':
          return `<span data-math="${esc(n.value)}" contenteditable="false">${katex.renderToString(n.value, { throwOnError: false })}</span>`;
        case 'html':
          if (/^<br\s*\/?>$/i.test(n.value)) return '<br>';
          throw new Island();
        default:
          throw new Island();
      }
    })
    .join('');
}

const filled = (html: string) => html || '<br>';

function block(n: Md): string {
  switch (n.type) {
    case 'paragraph':
      return `<p>${filled(inline(n.children))}</p>`;
    case 'heading':
      return `<h${n.depth}>${filled(inline(n.children))}</h${n.depth}>`;
    case 'blockquote':
      return `<blockquote>${n.children.map(block).join('') || '<p><br></p>'}</blockquote>`;
    case 'thematicBreak':
      return '<hr>';
    case 'code':
      if (n.lang === 'mermaid') throw new Island();
      return `<pre data-lang="${esc(n.lang ?? '')}"><code>${esc(n.value)}\n</code></pre>`;
    case 'list': {
      const tag = n.ordered ? 'ol' : 'ul';
      const items = n.children.map((li: Md) => {
        const [first, ...rest] = li.children;
        const task = typeof li.checked === 'boolean' ? ` data-task="${li.checked}"` : '';
        // An item is a line of words and what hangs under it; anything else in one isn't edited here.
        if (first && first.type !== 'paragraph') throw new Island();
        if (rest.some((r: Md) => r.type !== 'list')) throw new Island();
        return `<li${task}>${filled(first ? inline(first.children) : '')}${rest.map(block).join('')}</li>`;
      });
      return `<${tag}${n.ordered && n.start > 1 ? ` start="${n.start}"` : ''}>${items.join('')}</${tag}>`;
    }
    case 'table': {
      const row = (r: Md, tag: string) =>
        `<tr>${n.children[0].children.map((_: Md, i: number) => `<${tag}${n.align?.[i] ? ` style="text-align:${n.align[i]}"` : ''}>${filled(inline(r.children[i]?.children ?? []))}</${tag}>`).join('')}</tr>`;
      return `<table><thead>${row(n.children[0], 'th')}</thead><tbody>${n.children.slice(1).map((r: Md) => row(r, 'td')).join('')}</tbody></table>`;
    }
    default:
      throw new Island();
  }
}

/** A document's blocks, as they are written and where. */
export const pieces = (md: string): { src: string; start: number; end: number }[] =>
  reader.parse(md).children.map((n: Md) => ({ src: md.slice(n.position.start.offset, n.position.end.offset), start: n.position.start.offset, end: n.position.end.offset }));

/** The page for a piece of Markdown, without remembering where it came from (a paste). */
export function pageOf(md: string): string {
  return reader.parse(protectCurrency(md)).children.map((n: Md) => {
    try {
      return block(n);
    } catch {
      return islandOf(md.slice(n.position.start.offset, n.position.end.offset));
    }
  }).join('');
}
export const islandOf = (src: string) => `<div data-island="${esc(src)}" contenteditable="false"></div>`;

export type Source = { /** What each numbered block was written as, and what the page made of it. */ blocks: { src: string; html: string }[]; gaps: string[]; head: string; tail: string };

/** A document as a page, and what is needed to write it back. */
export function openDoc(md: string): { html: string; source: Source } {
  const text = md.replace(/\r\n/g, '\n');
  // A sum of money is not maths; escaping it moves the places, so each block is read on its own.
  const top = reader.parse(text).children as Md[];
  const blocks: Source['blocks'] = [];
  const gaps: string[] = [];
  let end = 0;
  let head = '';
  // Settings at the top of a file, between two lines of dashes, are kept and not shown.
  const front = /^---\n[\s\S]*?\n---(?=\n|$)/.exec(text)?.[0];
  if (front) {
    head = front;
    end = front.length;
  }
  const refs = /^\s{0,3}\[[^\]]+\]:/m.test(text);
  const html = top
    .filter((n) => n.position.start.offset >= end || !front)
    .map((n) => {
      const [a, b] = [n.position.start.offset as number, n.position.end.offset as number];
      const src = text.slice(a, b);
      if (blocks.length) gaps.push(text.slice(end, a));
      else head += text.slice(front ? front.length : 0, a);
      end = b;
      let made: string;
      try {
        const own = reader.parse(protectCurrency(src)).children as Md[];
        // Read alone it came out differently (a reference to somewhere else in the document).
        if (own.length !== 1 || own[0].type !== n.type || (refs && /\]\[|\[\^/.test(src)) || /\[\^/.test(src)) throw new Island();
        made = block(own[0]);
      } catch {
        made = islandOf(src);
      }
      const i = blocks.length;
      const numbered = made.replace(/^<([a-z0-9]+)/, `<$1 data-b="${i}"`);
      blocks.push({ src, html: '' });
      return numbered;
    })
    .join('');
  return { html: html || '<p><br></p>', source: { blocks, gaps, head, tail: blocks.length ? text.slice(end) : text.slice(head.length) } };
}

/* ── back to Markdown ─────────────────────────────────────────────────────── */
const BLOCKS = /^(P|DIV|H[1-6]|UL|OL|LI|BLOCKQUOTE|PRE|TABLE|HR|SECTION|ARTICLE)$/;

/** Neighbouring words that look alike are one: typing beside bold leaves them in pieces. */
function joined(nodes: Md[]): Md[] {
  const out: Md[] = [];
  for (const n of nodes) {
    const last = out[out.length - 1];
    if (last?.type === n.type && n.type === 'text') last.value += n.value;
    else if (last?.type === n.type && ['strong', 'emphasis', 'delete'].includes(n.type)) last.children = joined([...last.children, ...n.children]);
    else out.push(n);
  }
  return out;
}
/** Markdown can't begin or end bold with a space: the space goes outside. */
function marked(type: string, children: Md[]): Md[] {
  const text = children.map((c) => (c.type === 'text' ? c.value : '\u0001')).join('');
  if (!text.trim()) return children;
  const before = /^\s*/.exec(text)![0];
  const after = /\s*$/.exec(text)![0];
  const inner = children.map((c) => ({ ...c }));
  if (before && inner[0].type === 'text') inner[0].value = inner[0].value.slice(before.length);
  const last = inner[inner.length - 1];
  if (after && last.type === 'text') last.value = last.value.slice(0, last.value.length - after.length);
  return [
    ...(before ? [{ type: 'text', value: before }] : []),
    { type, children: inner.filter((c) => c.type !== 'text' || c.value) },
    ...(after ? [{ type: 'text', value: after }] : []),
  ];
}

function spans(from: Iterable<Node>): Md[] {
  const out: Md[] = [];
  for (const n of from) {
    if (n.nodeType === Node.TEXT_NODE) {
      const value = (n as Text).data.replace(/[​﻿]/g, '').replace(/ /g, ' ').replace(/\s*\n\s*/g, ' ');
      if (value) out.push({ type: 'text', value });
      continue;
    }
    if (!(n instanceof Element) || BLOCKS.test(n.tagName)) continue;
    if (n.hasAttribute('data-math')) {
      out.push({ type: 'inlineMath', value: n.getAttribute('data-math') });
      continue;
    }
    const kids = () => spans(Array.from(n.childNodes));
    const style = (n as HTMLElement).style;
    switch (n.tagName) {
      case 'BR':
        out.push({ type: 'break' });
        break;
      case 'CODE':
        if (n.textContent) out.push({ type: 'inlineCode', value: n.textContent.replace(/ /g, ' ') });
        break;
      case 'A': {
        const url = safeHref(n.getAttribute('href') ?? '');
        const inside = joined(kids());
        if (inside.length) out.push(...(url ? [{ type: 'link', url, children: inside }] : inside));
        break;
      }
      case 'SCRIPT': case 'STYLE': case 'TEMPLATE': case 'TITLE': case 'META':
        break;
      default: {
        let inside = joined(kids());
        const bold = /^(B|STRONG)$/.test(n.tagName) ? !/^(normal|[1-4]00)$/.test(style?.fontWeight ?? '') : /^(bold|bolder|[6-9]00)$/.test(style?.fontWeight ?? '');
        const slant = /^(I|EM)$/.test(n.tagName) || style?.fontStyle === 'italic';
        const struck = /^(S|STRIKE|DEL)$/.test(n.tagName) || /line-through/.test(style?.textDecorationLine ?? style?.textDecoration ?? '');
        if (struck) inside = marked('delete', inside);
        if (slant) inside = marked('emphasis', inside);
        if (bold) inside = marked('strong', inside);
        out.push(...inside);
      }
    }
  }
  return joined(out);
}
/** Line breaks at the very end only hold an empty line open. */
function trimmed(list: Md[]): Md[] {
  const out = [...list];
  while (out.length && (out[out.length - 1].type === 'break' || (out[out.length - 1].type === 'text' && !out[out.length - 1].value.trim()))) out.pop();
  while (out.length && (out[0].type === 'break' || (out[0].type === 'text' && !out[0].value.trim()))) out.shift();
  if (out[0]?.type === 'text') out[0] = { ...out[0], value: out[0].value.trimStart() };
  return out;
}

function blocksOf(el: Element | DocumentFragment): Md[] {
  const out: Md[] = [];
  let loose: Node[] = [];
  const flush = () => {
    const words = trimmed(spans(loose));
    if (words.length) out.push({ type: 'paragraph', children: words });
    loose = [];
  };
  for (const n of Array.from(el.childNodes)) {
    const holds = n instanceof Element && (BLOCKS.test(n.tagName) || n.hasAttribute('data-island') || !!n.querySelector('p,h1,h2,h3,h4,h5,h6,ul,ol,table,pre,blockquote'));
    if (holds) {
      flush();
      out.push(...blockOf(n as Element));
    } else loose.push(n);
  }
  flush();
  return out;
}

function blockOf(el: Element): Md[] {
  const words = () => trimmed(spans(Array.from(el.childNodes)));
  if (el.hasAttribute('data-island')) return [{ type: 'html', value: el.getAttribute('data-island') }];
  const tag = el.tagName;
  if (/^H[1-6]$/.test(tag)) {
    const children = words().map((c) => (c.type === 'break' ? { type: 'text', value: ' ' } : c));
    return children.length ? [{ type: 'heading', depth: Number(tag[1]), children }] : [];
  }
  if (tag === 'HR') return [{ type: 'thematicBreak' }];
  if (tag === 'PRE') return [{ type: 'code', lang: el.getAttribute('data-lang') || null, value: textIn(el).replace(/\n$/, '') }];
  if (tag === 'UL' || tag === 'OL') return [list(el)];
  if (tag === 'TABLE') {
    const rows = Array.from(el.querySelectorAll('tr')).filter((r) => r.closest('table') === el);
    if (!rows.length) return [];
    const cols = Math.max(...rows.map((r) => r.children.length));
    const align = Array.from({ length: cols }, (_, i) => (rows[0]!.children[i] as HTMLElement | undefined)?.style.textAlign || null).map((a) => (a && ['left', 'center', 'right'].includes(a) ? a : null));
    const cell = (c?: Element): Md => ({
      type: 'tableCell',
      // A cell is one line in Markdown; its line breaks are written as HTML, which the page reads back.
      children: c ? trimmed(c.querySelector('p,div') ? Array.from(c.childNodes).flatMap((n, i) => [...(i ? [{ type: 'break' }] : []), ...spans(n instanceof Element && BLOCKS.test(n.tagName) ? Array.from(n.childNodes) : [n])]) : spans(Array.from(c.childNodes))).map((x) => (x.type === 'break' ? { type: 'html', value: '<br>' } : x)) : [],
    });
    return [{ type: 'table', align, children: rows.map((r) => ({ type: 'tableRow', children: Array.from({ length: cols }, (_, i) => cell(r.children[i])) })) }];
  }
  if (tag === 'BLOCKQUOTE') {
    const children = blocksOf(el);
    return children.length ? [{ type: 'blockquote', children }] : [];
  }
  return blocksOf(el);
}
/** Code as typed: a line break may be a letter or a <br>. */
const textIn = (el: Node): string => Array.from(el.childNodes).map((n) => (n.nodeType === Node.TEXT_NODE ? (n as Text).data : n instanceof Element ? (n.tagName === 'BR' ? '\n' : textIn(n) + (/^(DIV|P)$/.test(n.tagName) ? '\n' : '')) : '')).join('').replace(/[​﻿]/g, '');

function list(el: Element): Md {
  const items: Md[] = [];
  for (const li of Array.from(el.children)) {
    // Browsers leave a list directly in a list: it belongs to the item before it.
    if (/^(UL|OL)$/.test(li.tagName)) {
      if (items.length) items[items.length - 1].children.push(list(li));
      else items.push(...list(li).children);
      continue;
    }
    const inner = blocksOf(li);
    const first = inner[0]?.type === 'paragraph' ? [] : [{ type: 'paragraph', children: [] }];
    const task = li.getAttribute('data-task');
    items.push({ type: 'listItem', spread: false, checked: task === null ? null : task === 'true', children: [...first, ...inner] });
  }
  return { type: 'list', ordered: el.tagName === 'OL', start: el.tagName === 'OL' ? Number(el.getAttribute('start')) || 1 : null, spread: false, children: items };
}

const write = (children: Md[]): string =>
  toMarkdown({ type: 'root', children } as Md, {
    bullet: '-', rule: '-', emphasis: '*', strong: '*', fences: true, listItemIndent: 'one', incrementListMarker: true,
    extensions: [gfmToMarkdown({ tableCellPadding: true }), mathToMarkdown()],
    // Two spaces at the end of a line are invisible, and lost by the first editor that trims.
    handlers: { break: () => '\\\n' },
  } as Md).replace(/\n$/, '');

/** A piece of a page (a paste, say) as Markdown. */
export const markdownOf = (el: Element | DocumentFragment): string => write(blocksOf(el));

/** The page's own mark-up of a block, without what only shows on the screen. */
export function bare(el: Element): string {
  const c = el.cloneNode(true) as Element;
  c.removeAttribute('data-b');
  for (const x of [c, ...Array.from(c.querySelectorAll('*'))]) {
    x.removeAttribute('data-empty');
    if (x.hasAttribute('data-island') || x.hasAttribute('data-math')) x.replaceChildren();
  }
  return c.outerHTML;
}

/** Remember how the browser holds each block, once it is on the page. */
export function settle(root: Element, source: Source): void {
  for (const el of Array.from(root.children)) {
    const b = source.blocks[Number(el.getAttribute('data-b') ?? -1)];
    if (b && !b.html) b.html = bare(el);
  }
}

/** The page as Markdown. Blocks nobody touched are written as they were. */
export function writeDoc(root: Element, source: Source): string {
  const parts: { text: string; n: number }[] = [];
  const used = new Set<number>();
  let fresh: Md[] = [];
  const flush = () => {
    if (fresh.length) {
      const text = write(fresh);
      if (text.trim()) parts.push({ text, n: -1 });
    }
    fresh = [];
  };
  for (const n of Array.from(root.childNodes)) {
    const i = n instanceof Element && n.hasAttribute('data-b') ? Number(n.getAttribute('data-b')) : -1;
    const was = source.blocks[i];
    // Splitting a block copies its number: the first that still reads the same keeps it.
    if (was && !used.has(i) && bare(n as Element) === was.html) {
      flush();
      used.add(i);
      parts.push({ text: was.src, n: i });
    } else if (n instanceof Element) fresh.push(...(BLOCKS.test(n.tagName) || n.hasAttribute('data-island') ? blockOf(n) : [{ type: 'paragraph', children: spans([n]) }]));
    else if (n.nodeType === Node.TEXT_NODE && (n as Text).data.trim()) fresh.push({ type: 'paragraph', children: spans([n]) });
  }
  flush();
  let out = source.head;
  parts.forEach((p, k) => {
    const before = parts[k - 1];
    if (before) out += before.n >= 0 && p.n === before.n + 1 ? source.gaps[before.n] : '\n\n';
    out += p.text;
  });
  // A file that ended without a line end still does; a page that was blank gets one.
  return out + (source.blocks.length || !parts.length ? source.tail : source.tail || '\n');
}
