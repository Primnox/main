import { unified } from 'unified';
import remarkParse from 'remark-parse';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import { cardsAsText, isCardJson } from './cards';

/* A reply as plain text (tracker 1.7): what a person would type if they
 * retyped it into an email or a form that doesn't read Markdown. Parsed, not
 * regex-stripped, so `snake_case`, a lone * in maths, or ** inside code are
 * never mistaken for formatting.
 *
 * - Code (blocks and inline) is kept exactly; only the fences go.
 * - Lists keep a bullet or their number, nested lists keep their indent.
 * - A link reads "text (url)", or just the url when the text is the url.
 * - A table becomes one row per line, cells separated by tabs, so it pastes
 *   into a spreadsheet as a table.
 */

type Node = { type: string; value?: string; children?: Node[]; [k: string]: any };

const parser = unified().use(remarkParse).use(remarkGfm).use(remarkMath);

function inline(n: Node): string {
  switch (n.type) {
    case 'text':
    case 'inlineCode':
    case 'inlineMath':
      return n.value ?? '';
    case 'break':
      return '\n';
    case 'link': {
      const text = kids(n);
      const url = String(n.url ?? '');
      if (!url || text === url || `mailto:${text}` === url) return text || url;
      return `${text} (${url})`;
    }
    case 'image':
      return n.alt ? `[${n.alt}]` : '';
    case 'footnoteReference':
      return `[${n.label ?? n.identifier}]`;
    case 'html':
      return n.value ?? '';
    default:
      return kids(n);
  }
}
const kids = (n: Node) => (n.children ?? []).map(inline).join('');

function block(n: Node, indent = ''): string {
  switch (n.type) {
    case 'paragraph':
    case 'heading':
      return indent + kids(n).split('\n').join(`\n${indent}`);
    case 'code':
    case 'math':
      return (n.lang === 'cards' || n.lang === 'card' || (n.lang === 'json' && isCardJson(n.value ?? '')) ? cardsAsText(n.value ?? '') : n.value ?? '').split('\n').map((l) => (l ? indent + l : l)).join('\n');
    case 'blockquote':
      return blocks(n.children ?? [], indent);
    case 'list': {
      let num = typeof n.start === 'number' ? n.start : 1;
      return (n.children ?? [])
        .map((item) => {
          const mark = n.ordered ? `${num++}. ` : '• ';
          const box = item.checked === true ? '☑ ' : item.checked === false ? '☐ ' : '';
          const inner = blocks(item.children ?? [], indent + ' '.repeat(mark.length), item.spread ? '\n\n' : '\n');
          return indent + mark + box + inner.slice(indent.length + mark.length);
        })
        .join(n.spread ? '\n\n' : '\n');
    }
    case 'table':
      return (n.children ?? []).map((row) => indent + (row.children ?? []).map((c) => kids(c).trim()).join('\t')).join('\n');
    case 'thematicBreak':
      return '';
    case 'html':
      return indent + (n.value ?? '');
    case 'definition':
      return '';
    case 'footnoteDefinition':
      return `${indent}[${n.label ?? n.identifier}] ${blocks(n.children ?? [], '').trim()}`;
    default:
      return indent + kids(n);
  }
}

function blocks(nodes: Node[], indent = '', sep = '\n\n'): string {
  return nodes
    .map((c) => block(c, indent))
    .filter((s) => s !== '')
    .join(sep);
}

export function markdownToPlain(md: string): string {
  if (!md.trim()) return '';
  const tree = parser.parse(md) as Node;
  return blocks(tree.children ?? []).replace(/\n{3,}/g, '\n\n').trim();
}
