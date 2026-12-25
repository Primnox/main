/* Draws the cards a reply brings (cards.ts). Tiles off the desk: solid colour, ink, one drawing. A theme gives one the
 * shape of what it is (a ticket, a receipt, a page off a calendar), cut from the same flat colour. */
import { createContext, memo, useContext, useEffect, useMemo, useState, type CSSProperties } from 'react';
import { wayOf } from '../lib/textDir';
import { CodeBlock } from './CodeBlock';
import { apart } from './cardColours';
import { useAppStyle } from './appStyle';
import { fontStyle, wear } from './cardFonts';
import { cardsAsText, cardsSoFar, MAX_CARDS, readCards, type Card } from './cards';
import { COLOURS, INK } from './desk/colours';
import { DeskArt } from './desk/DeskArt';
import { Motif, MOTIF_NAMES, type MotifName } from './desk/Motif';
import { Scene, type SceneName } from './desk/Scene';
import { LiquidSkin } from './liquid/Skin';

/** Sends what a card's button says as your next message, or answers false when it didn't (a reply is running and the
 *  words are in the message box, or it failed). Absent where nothing can be sent. */
export const SayContext = createContext<((text: string) => void | Promise<unknown>) | null>(null);

/** The picture on a card: of its subject, of a part of the app, or lines. */
function Art({ card, at, className }: { card: Card; at: number; className: string }) {
  if (!card.drawing) return null;
  if (card.drawing === 'lines') return <DeskArt className={className} seed={card.title + card.big} drawn={at} />;
  if ((MOTIF_NAMES as string[]).includes(card.drawing)) return <Motif name={card.drawing as MotifName} className={className} />;
  return <Scene name={card.drawing as SceneName} className={className} />;
}

/** A stamp on a postcard, in its accent. Its edge is a row of holes in the card's own colour. */
function Stamp({ card, at }: { card: Card; at: number }) {
  const { accent, ink, card: ground } = card.colours;
  // No accent chosen: another of the desk's colours, rather than a black stamp.
  const own = accent === ink ? { backgroundColor: COLOURS.find((c) => c !== ground && c !== COLOURS[0]), color: INK } : undefined;
  return (
    <span className="pnx-card-stamp" style={own} aria-hidden="true">
      <Art card={card} at={at} className="pnx-card-stamped" />
      <svg viewBox="0 0 130 104" preserveAspectRatio="none"><rect x="0" y="0" width="130" height="104" fill="none" stroke="var(--pnx-card)" strokeWidth="9" strokeLinecap="round" strokeDasharray="0 13" /></svg>
    </span>
  );
}

const Tile = memo(function Tile({ card, at, alone, fresh }: { card: Card; at: number; alone: boolean; fresh: boolean }) {
  const way = useAppStyle();
  const send = useContext(SayContext);
  // What was sent stays marked; the other buttons can still be pressed once it has gone.
  const [sent, setSent] = useState<string[]>([]);
  const [sending, setSending] = useState(false);
  const most = Math.max(...card.bars.map((b) => b.value), 1e-9);
  const { theme, colours, font } = card;
  useEffect(() => wear(font), [font]);
  // Words and drawing share a tile only when the words leave it room.
  const busy = card.rows.length + card.list.length + card.bars.length > 0;
  // A plan's rows are sentences: those read from the left, under each other, and want the whole width.
  const long = theme !== 'score' && card.rows.some(([, b]) => b.length > 34);
  // A poster is its drawing; a postcard's is on the stamp; a receipt, a page and a score are full without one.
  const bare = theme === 'postcard' || theme === 'receipt' || theme === 'page' || theme === 'score';
  const art = !!card.drawing && !bare && !card.bars.length && !(busy && (!alone || theme === 'poster' || theme === 'note'));
  const all = [card.title, card.big, card.text, ...card.rows.flat(), ...card.list.map((i) => i.text)].join(' ');
  const style = {
    backgroundColor: colours.card, color: colours.ink, animationDelay: `${at * 60}ms`,
    ...fontStyle(card.font),
    '--pnx-card': colours.card, '--pnx-ink': colours.ink, '--pnx-accent': colours.accent, '--pnx-on-accent': colours.on,
    '--pnx-on-strip': apart(colours.card, colours.accent) >= 4.5 ? colours.card : colours.on,
  } as CSSProperties;
  // A small line over something larger; a receipt is headed by it, and its total is at the foot.
  const heading = card.big && theme !== 'receipt' ? 'pnx-card-label' : 'pnx-card-title';
  return (
    <section className="pnx-card" data-way={way === 'flat' ? undefined : way} data-theme={theme === 'plain' ? undefined : theme} data-alone={alone || undefined} data-art={art || undefined} data-wide={long || undefined} data-edge={colours.edge || undefined} data-font={font === 'clean' ? undefined : font} data-busy={busy || undefined} data-script={/\p{L}/u.test(all) && !/\p{Script=Latin}/u.test(all) ? 'other' : undefined} aria-label={card.title || card.big || 'Card'} style={style}>
      {way !== 'flat' && <LiquidSkin way={way} colours={colours} small={!alone} seed={1 + ((card.title.length * 7 + card.big.length * 13 + at * 5) % 23) / 2} pour={fresh} />}
      {card.pattern && <span className="pnx-card-pattern" data-pattern={card.pattern} aria-hidden="true" />}
      {art && <Art card={card} at={at} className="pnx-card-art" />}
      {theme === 'postcard' && card.drawing && <Stamp card={card} at={at} />}
      {/* The tile keeps its sides, its picture on the right; the words run as their language does. */}
      <div className="pnx-card-words" dir={wayOf(all)}>
        {card.title && <p className={theme === 'page' ? 'pnx-card-strip' : heading}>{card.title}</p>}
        {card.big && <p className="pnx-card-big" style={{ '--w': Math.max(...card.big.split(/\s+/).map((x) => [...x].length)) } as CSSProperties}>{card.big}</p>}
        {card.text && <p className="pnx-card-text">{card.text}</p>}
        {card.rows.length > 0 && (theme === 'score' ? (
          <dl className="pnx-card-score" style={{ '--n': card.rows.length, '--chars': Math.max(2, ...card.rows.map(([, b]) => b.length)) } as CSSProperties}>
            {card.rows.map(([a, b], i) => <div key={i}><dt>{a}</dt><dd>{b}</dd></div>)}
          </dl>
        ) : (
          <dl className="pnx-card-rows" data-long={long || undefined}>
            {card.rows.map(([a, b], i) => <div key={i}><dt>{a}</dt><dd>{b}</dd></div>)}
          </dl>
        ))}
        {card.list.length > 0 && (
          <ul className="pnx-card-list">
            {card.list.map((it, i) => <li key={i} data-done={it.done}>{it.done !== undefined && <span className="pnx-hidden-words">{it.done ? 'Done: ' : 'To do: '}</span>}{it.text}</li>)}
          </ul>
        )}
        {card.bars.length > 0 && (
          <ul className="pnx-card-bars">
            {card.bars.map((b, i) => <li key={i}><span>{b.label}</span><i aria-hidden="true"><i style={{ width: b.value ? `${Math.max(2, (b.value / most) * 100)}%` : 0 }} /></i><b>{b.shown}</b></li>)}
          </ul>
        )}
        {card.buttons.length > 0 && send && (
          <div className="pnx-card-do">
            {card.buttons.map((b) => (
              <button
                key={b}
                type="button"
                disabled={sending || sent.includes(b)}
                data-sent={sent.includes(b) || undefined}
                onClick={() => {
                  setSending(true);
                  setSent((s) => [...s, b]);
                  const back = () => setSent((s) => s.filter((x) => x !== b));
                  void Promise.resolve(send(b)).then((went) => { if (went === false) back(); }, back).finally(() => setSending(false));
                }}
              >
                {b}
              </button>
            ))}
          </div>
        )}
      </div>
    </section>
  );
});

export function ReplyCards({ source, streaming }: { source: string; streaming: boolean }) {
  // Still being written: those that are whole, and the shape of the next.
  const so = useMemo(() => (streaming ? cardsSoFar(source) : null), [source, streaming]);
  const whole = streaming ? so?.whole ?? '' : source;
  const cards = useMemo(() => (whole ? readCards(whole) : null), [whole]);
  // What was seen being written is poured; a chat that is opened has its cards already.
  const [fresh] = useState(streaming);
  const way = useAppStyle();
  const more = streaming && (!cards || (!!so?.more && cards.length < MAX_CARDS));
  // Written and unreadable: its words are there.
  if (!cards && !more) return <CodeBlock language="json" code={cardsAsText(source)} />;
  const many = (cards?.length ?? 0) + (more ? 1 : 0) > 1;
  return (
    <div className="pnx-cards" data-many={many || undefined}>
      {cards?.map((c, i) => <Tile key={i} card={c} at={streaming ? 0 : i} alone={!many} fresh={fresh} />)}
      {more && <div key="next" className="pnx-card pnx-card-ghost" data-way={way === 'flat' ? undefined : way} data-alone={!many || undefined} role="status" aria-label="Making a card" />}
    </div>
  );
}
