/* Two corrections to how a reply's markdown is read, kept apart from the
 * renderer so they can be tested on plain strings. */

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
