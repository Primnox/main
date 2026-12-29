import { cardsInWords } from '../cards';
import type { CodeTurn, Item } from './codeFold';

/* A Code session written out as Markdown (tracker 9.15): what was asked, what
 * Primnox did in the order it did it, what it said, and how each question and
 * permission was answered. Readable as plain text and as rendered Markdown.
 *
 * Kept out on purpose: attachments' bytes (only their names), and tool output
 * past OUTPUT_LINES (the count of what was cut is said, never silently lost).
 * Thinking goes in a closed <details>, so it is there without taking the page.
 */

export const OUTPUT_LINES = 40;

const PERMISSION: Record<string, string> = {
  allow_once: 'allowed once',
  allow_turn: 'allowed for this turn',
  allow_site: 'allowed on this site',
  allow_auto: 'allowed automatically',
  deny: 'not allowed',
};
const ENDED: Record<string, string> = {
  __unclear__: 'None of these',
  none: 'None of these',
  __timeout__: 'No answer in time',
  __cancelled__: 'Stopped before an answer',
};

/** A fence longer than any run of backticks in the text, so code that itself
 *  holds ``` can't close the block early. */
export function fence(text: string, lang = ''): string {
  const longest = Math.max(0, ...(text.match(/`+/g) ?? []).map((r) => r.length));
  const f = '`'.repeat(Math.max(3, longest + 1));
  return `${f}${lang}\n${text.replace(/\n+$/, '')}\n${f}`;
}

/** Prefix every line, so a multi-line quote stays one quote. */
const quote = (text: string) => text.trim().split('\n').map((l) => (l ? `> ${l}` : '>')).join('\n');

function capped(lines: string[]): string {
  const text = lines.join('').replace(/\n+$/, '');
  const all = text.split('\n');
  if (all.length <= OUTPUT_LINES) return text;
  const more = all.length - OUTPUT_LINES;
  return `${all.slice(0, OUTPUT_LINES).join('\n')}\n… ${more} more line${more === 1 ? '' : 's'}`;
}

function toolLine(it: Extract<Item, { k: 'tool' }>): string {
  const what = it.summary || it.path || (typeof it.args?.command === 'string' ? it.args.command : '') || '';
  const mark = it.status === 'error' ? ' — failed' : it.status === 'running' ? ' — still running' : '';
  return `- **${it.name}**${what ? ` \`${what.replace(/`/g, "'").replace(/\s*\n\s*/g, ' ')}\`` : ''}${mark}`;
}

function item(it: Item): string {
  switch (it.k) {
    case 'text':
      return cardsInWords(it.text).trim();
    case 'thinking':
      return it.text.trim() ? `<details><summary>Thinking</summary>\n\n${it.text.trim()}\n\n</details>` : '';
    case 'tool': {
      const parts = [toolLine(it)];
      if (it.diff) parts.push(fence(it.diff, 'diff'));
      else if (it.output.length) parts.push(fence(capped(it.output)));
      return parts.join('\n\n');
    }
    case 'permission': {
      const chosen = it.resolved
        ? it.options.find((o) => o.id === it.resolved)?.label ?? PERMISSION[it.resolved] ?? it.resolved
        : 'not answered';
      return `- Asked to **${it.action}** — ${chosen}`;
    }
    case 'question': {
      let answer: string;
      if (it.answered === '__text__') answer = it.answeredText ? `“${it.answeredText}”` : 'answered in their own words';
      else if (!it.answered) answer = 'not answered';
      else answer = it.options.find((o) => o.id === it.answered)?.label ?? ENDED[it.answered] ?? it.answered;
      return `${quote(`**Question:** ${it.question}`)}\n>\n> **Answer:** ${answer}`;
    }
    case 'notice':
      return `_${it.text.trim()}_`;
    case 'note':
      return quote(`Sent while it worked${it.delivered ? '' : ' (not delivered)'}: ${it.text}`);
    case 'files':
      return it.files.length ? `Attached: ${it.files.map((f) => `\`${f.name}\``).join(', ')}` : '';
    case 'artifact':
      return `Made ${it.kind} artifact: ${it.title}`;
  }
}

export function sessionMarkdown(
  session: { title: string; folder: string; branch?: string | null },
  turns: CodeTurn[],
  now = new Date(),
): string {
  const out: string[] = [`# ${session.title.trim() || 'Code session'}`];
  const meta = [`Folder: \`${session.folder}\``];
  if (session.branch) meta.push(`Branch: \`${session.branch}\``);
  meta.push(`Exported ${now.toISOString().slice(0, 16).replace('T', ' ')} UTC from Primnox`);
  out.push(meta.join(' · '));

  turns.forEach((t, i) => {
    out.push('---', `## ${i + 1}. You`, t.userText.trim() ? quote(t.userText) : '_(no text)_', ...(t.sent?.length ? [`Attached: ${t.sent.map((f) => `\`${f.name}\``).join(', ')}`] : []), '### Primnox');
    const body = t.items.map(item).filter(Boolean);
    if (body.length) out.push(...body);
    if (t.error) out.push(`**Stopped with an error:** ${t.error.message}`);
    else if (t.status === 'cancelled') out.push('_Stopped before it finished._');
    else if (t.status === 'queued') out.push('_Not started yet when this was exported._');
    else if (t.status !== 'completed') out.push('_Still working when this was exported._');
    else if (!body.length) out.push('_(no reply)_');
  });
  return `${out.join('\n\n')}\n`;
}

/** A file name that every system accepts: no reserved characters, not empty. */
export function markdownFileName(title: string): string {
  const base = title
    .normalize('NFKC')
    .replace(/[\\/:*?"<>|\x00-\x1f]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^\.+|\.+$/g, '')
    .slice(0, 80)
    .trim();
  return `${base || 'Code session'}.md`;
}
