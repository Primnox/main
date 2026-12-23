/* Corrections to how a reply's markdown is read, kept apart from the
 * renderer so they can be tested on plain strings. */

/* Most models write maths as \(…\) and \[…\]. Markdown reads those backslashes
 * as escapes and drops them, so the formula arrived as raw TeX in brackets.
 * Rewritten to the dollar form remark-math understands, outside code. */
const CODE = /(```[\s\S]*?(?:```|$)|~~~[\s\S]*?(?:~~~|$)|`[^`\n]*`)/;

export function bracketMath(markdown: string): string {
  if (!markdown.includes('\\(') && !markdown.includes('\\[')) return markdown;
  return markdown
    .split(CODE)
    .map((part, i) =>
      i % 2
        ? part // the captured code
        : part
            .replace(
              /^([ \t]*)\\\[([\s\S]+?)\\\][ \t]*$/gm,
              (_, indent: string, body: string) => `${indent}$$\n${indent}${body.trim()}\n${indent}$$`,
            )
            .replace(/\\\((.+?)\\\)/g, (_, body: string) => `$${body.trim()}$`),
    )
    .join('');
}

/* A number followed by an operator and closed by `$` is maths (`$2^n$`,
 * `$2 \times n$`), not a price. The closing `$` must touch the text before it
 * and not start another number, which is what "$5-$10" does. */
const NUMERIC_MATH = /^\$\d[\d.,]*[ \t]*[\^_=+\-*<>\\][^$]*[^\s$\-+=]\$(?!\d)/;
/* One that starts with a number and a letter needs TeX in it to count: a command, or a
 * sub- or superscript (`$6CO_2 + 6H_2O \rightarrow C_6H_{12}O_6$`, `$3x^2$`). Chemistry and
 * algebra showed as raw code; "$5 for file_a and $6" must not become maths. */
const TEX_MATH = /^\$\d[^$\n]*?(?:\\[a-zA-Z]+|[A-Za-z)\]}][_^](?:\{|\d))[^$\n]*[^\s$]\$(?!\d)|^\$\d[\d.]*[A-Za-z)][_^][\dA-Za-z{][^$\s]*\$(?!\d)/;

/* A lone `$` directly before a digit is money, not the start of maths.
 *
 * remark-math treats any `$…$` in a paragraph as inline TeX, so "Starter
 * ($12/user/mo), Pro ($20/user/mo)" rendered everything between the two
 * dollar signs as italic maths, spaces and signs gone. Escaping the currency
 * sign leaves real inline maths (`$x^2$`, `$\alpha$`) and display maths
 * (`$$…$$`) alone. Fenced and inline code are copied untouched: a shell
 * variable in a code block is not a price either. */
export function protectCurrency(markdown: string): string {
  if (!markdown.includes('$')) return markdown;
  const lines = markdown.split('\n');
  let fence: string | null = null;
  return lines
    .map((line) => {
      const marker = /^\s*(`{3,}|~{3,})/.exec(line)?.[1];
      if (fence) {
        if (marker && marker[0] === fence[0] && marker.length >= fence.length) fence = null;
        return line;
      }
      if (marker) {
        fence = marker;
        return line;
      }
      return escapeOutsideInlineCode(line);
    })
    .join('\n');
}

function escapeOutsideInlineCode(line: string): string {
  let out = '';
  let i = 0;
  while (i < line.length) {
    if (line[i] === '`') {
      // An inline code span runs to the next run of the same number of backticks.
      const run = /^`+/.exec(line.slice(i))![0];
      const end = line.indexOf(run, i + run.length);
      if (end !== -1) {
        out += line.slice(i, end + run.length);
        i = end + run.length;
        continue;
      }
      out += run;
      i += run.length;
      continue;
    }
    const ch = line[i];
    const math = ch === '$' ? (NUMERIC_MATH.exec(line.slice(i)) ?? TEX_MATH.exec(line.slice(i)))?.[0] : undefined;
    if (math) {
      out += math;
      i += math.length;
      continue;
    }
    if (
      ch === '$' &&
      line[i - 1] !== '\\' &&
      line[i - 1] !== '$' &&
      line[i + 1] !== '$' &&
      /[0-9]/.test(line[i + 1] ?? '')
    ) {
      out += '\\$';
    } else {
      out += ch;
    }
    i += 1;
  }
  return out;
}

/* A single newline in a reply is a line break, as it is in every chat product.
 *
 * Plain markdown folds it into a space, so "each on its own line" — 1: One,
 * 2: Two… — arrived with the newlines intact and rendered as one run-on
 * paragraph. Small local models write lists this way constantly. The same
 * thing `remark-breaks` does, without adding a package for twenty lines. */
export function remarkSoftBreaks() {
  return (tree: any) => {
    const walk = (node: any) => {
      if (!Array.isArray(node.children)) return;
      const next: any[] = [];
      for (const child of node.children) {
        if (child.type === 'text' && typeof child.value === 'string' && child.value.includes('\n')) {
          child.value.split(/\r?\n/).forEach((part: string, index: number) => {
            if (index > 0) next.push({ type: 'break' });
            if (part) next.push({ type: 'text', value: part });
          });
        } else {
          walk(child);
          next.push(child);
        }
      }
      node.children = next;
    };
    walk(tree);
  };
}

/* While a reply is still arriving, its last paragraph may be cut mid-marker:
 * "this is **important" shows two raw asterisks until the closing pair comes.
 * Closing an open `code span`, **bold** or ~~strike~~ in that paragraph, for
 * the drawing only, keeps raw symbols from flashing. Only the last paragraph is
 * touched, and nothing inside an open code fence, so a finished reply is never
 * changed (the caller passes the text through only while it streams). */
export function healStreaming(markdown: string): string {
  if (!markdown) return markdown;
  const fences = (markdown.match(/^ {0,3}(?:```|~~~)/gm) ?? []).length;
  if (fences % 2 === 1) return markdown;
  const cut = markdown.lastIndexOf('\n\n');
  const head = cut === -1 ? '' : markdown.slice(0, cut + 2);
  let tail = cut === -1 ? markdown : markdown.slice(cut + 2);
  const outsideCode = tail.replace(/`[^`\n]*`/g, '');
  if ((outsideCode.match(/`/g) ?? []).length % 2 === 1) return `${head}${tail}\``;
  if ((outsideCode.match(/\*\*/g) ?? []).length % 2 === 1) tail += '**';
  if ((outsideCode.match(/~~/g) ?? []).length % 2 === 1) tail += '~~';
  return head + tail;
}

/* How deep a reply may nest and still be drawn. Each level is several calls inside one another in
 * the reader, the sanitiser and React, and past a few hundred the browser gives up ("Maximum call
 * stack size exceeded"). No one writes sixty quotes inside each other; a model going round in
 * circles writes thousands. */
const MOST_MARKS = /^(?![ \t]*([-*])(?:[ \t]*\1)*[ \t]*$)(?:[ \t]*(?:>|(?:[-*+]|\d{1,9}[.)])(?=[ \t]))){60}/m;
const MOST_TAGS = 150;
const TAG = /<(\/?)([a-z][a-z0-9-]*)[^<>]*>/gi;
const EMPTY_TAGS = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr']);

export function nestedTooDeep(markdown: string): boolean {
  if (markdown.length < 120) return false;
  if (MOST_MARKS.test(markdown)) return true;
  if (!markdown.includes('<')) return false;
  let depth = 0;
  for (const [tag, closing, name] of markdown.matchAll(TAG)) {
    if (closing) depth = Math.max(0, depth - 1);
    else if (!EMPTY_TAGS.has(name.toLowerCase()) && !tag.endsWith('/>') && ++depth > MOST_TAGS) return true;
  }
  return false;
}
