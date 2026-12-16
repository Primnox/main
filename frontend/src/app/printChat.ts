import { docAsPage, printPage } from './artifactMeta';

const escapeHtml = (t: string) => t.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string);

/* What a printed page has no use for: buttons, tooltips' anchors, our own tools. */
const SKIP = 'button,[data-print-skip],[data-find-skip],script,style,iframe';

/** The chat as a page for paper: each question as a heading, then its reply exactly as
 *  it is drawn (tables, maths, diagrams), in dark ink on white. */
export function chatAsPage(title: string, turns: { id: string; userText: string }[], scroller: ParentNode | null): string {
  const body = turns
    .map((t) => {
      const reply = scroller?.querySelector(`[data-turn="${CSS.escape(t.id)}"] [data-reply]`)?.cloneNode(true) as HTMLElement | undefined;
      reply?.querySelectorAll('th button, th [role="button"]').forEach((b) => b.replaceWith(...Array.from(b.childNodes)));
      reply?.querySelectorAll(SKIP).forEach((el) => el.remove());
      // Words split up for the fade-in, and classes that mean nothing there.
      return `<section><p class="q" dir="auto">${escapeHtml(t.userText)}</p>${reply ? `<div dir="auto">${reply.innerHTML}</div>` : ''}</section>`;
    })
    .join('');
  return docAsPage(title, `<h1>${escapeHtml(title)}</h1>${body}`).replace(
    '</style>',
    `main{max-width:none;padding:0;overflow-wrap:anywhere}th{text-align:left}td,th{overflow-wrap:break-word}
section{margin:0 0 26px}
.q{white-space:pre-wrap;font-weight:600;background:#f1f1fb;border-radius:12px;padding:10px 14px;break-after:avoid}
pre{white-space:pre-wrap;break-inside:avoid}pre *{color:#1b1b1f!important}table{width:100%;break-inside:auto}tr{break-inside:avoid}h1,h2,h3{break-after:avoid}
.katex .katex-html{display:none}.katex math{font-size:1.1em}
@page{margin:18mm}</style>`,
  );
}

export function printChat(title: string, turns: { id: string; userText: string }[], scroller: ParentNode | null) {
  printPage(chatAsPage(title, turns, scroller));
}
