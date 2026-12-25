import { docAsPage, printPage } from './artifactMeta';

const escapeHtml = (t: string) => t.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c] as string);

/* What a printed page has no use for: buttons, tooltips' anchors, our own tools. */
const SKIP = 'button,[data-print-skip],[data-find-skip],script,style,iframe';

/* On paper a card is its words in ink, in a box with a bar of its colour. None of the app's stylesheet goes with it, so
 * its own colours came alone: bone words of a deep card on white paper, its drawing the width of the page, and where the
 * drop pours the card, a blank canvas as tall as the card above it. */
const NOT_WORDS = '.pnx-card-skin,.pnx-card-pattern,.pnx-card-art,.pnx-card-stamp,.pnx-card-ghost,.pnx-card-bars i';
function cardsForPaper(reply: HTMLElement) {
  reply.querySelectorAll(NOT_WORDS).forEach((el) => el.remove());
  reply.querySelectorAll<HTMLElement>('.pnx-card').forEach((card) => {
    const colour = card.style.getPropertyValue('--pnx-card').trim();
    card.removeAttribute('style');
    if (/^#[0-9a-f]{6}$/i.test(colour)) card.style.borderLeftColor = colour;
  });
}

/** The chat as a page for paper: each question as a heading, then its reply exactly as
 *  it is drawn (tables, maths, diagrams), in dark ink on white. */
export function chatAsPage(title: string, turns: { id: string; userText: string }[], scroller: ParentNode | null): string {
  const body = turns
    .map((t) => {
      const reply = scroller?.querySelector(`[data-turn="${CSS.escape(t.id)}"] [data-reply]`)?.cloneNode(true) as HTMLElement | undefined;
      reply?.querySelectorAll('th button, th [role="button"]').forEach((b) => b.replaceWith(...Array.from(b.childNodes)));
      reply?.querySelectorAll(SKIP).forEach((el) => el.remove());
      if (reply) cardsForPaper(reply);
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
.pnx-card{margin:12px 0;padding:12px 16px;border:1px solid #b9b9c4;border-left-width:8px;border-radius:12px;color:#1b1b1f;break-inside:avoid}
.pnx-card p{margin:0 0 6px}.pnx-card :is(dl,ul){margin:6px 0 0}.pnx-card dd{margin:0}
.pnx-card :is(.pnx-card-title,.pnx-card-label,.pnx-card-strip){font-weight:600}.pnx-card-big{font-size:26px;line-height:1.2;font-weight:700}
.pnx-card dl>div{display:flex;justify-content:space-between;gap:18px;padding:4px 0;border-top:1px solid #e0e0e6}.pnx-card dd{font-weight:600;text-align:end}
.pnx-card-bars{list-style:none;padding:0}.pnx-card-bars li{display:flex;justify-content:space-between;gap:18px}
@page{margin:18mm}</style>`,
  );
}

export function printChat(title: string, turns: { id: string; userText: string }[], scroller: ParentNode | null) {
  printPage(chatAsPage(title, turns, scroller));
}
