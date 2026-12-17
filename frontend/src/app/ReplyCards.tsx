/* Draws the cards a reply brings (cards.ts). Tiles off the desk: solid colour, ink, one drawing. */
import { createContext, useContext, useMemo, useState } from 'react';
import { CodeBlock } from './CodeBlock';
import { cardsAsText, readCards, type Card } from './cards';
import { INK } from './desk/colours';
import { DeskArt } from './desk/DeskArt';
import { Scene } from './desk/Scene';

/** Sends what a card's button says as your next message. Absent where nothing can be sent. */
export const SayContext = createContext<((text: string) => void | Promise<unknown>) | null>(null);

function Tile({ card, at, alone }: { card: Card; at: number; alone: boolean }) {
  const send = useContext(SayContext);
  const [sent, setSent] = useState<string | null>(null);
  const most = Math.max(...card.bars.map((b) => b.value), 1e-9);
  // Words and drawing share a tile only when the words leave it room.
  const busy = card.rows.length + card.list.length + card.bars.length > 0;
  // A plan's rows are sentences: those read from the left, under each other, and want the whole width.
  const long = card.rows.some(([, b]) => b.length > 34);
  const art = card.drawing && !card.bars.length && !(busy && !alone);
  return (
    <section className="pnx-card" data-alone={alone || undefined} data-art={art || undefined} data-wide={long || undefined} aria-label={card.title || card.big || 'Card'} style={{ backgroundColor: card.colour, color: INK, animationDelay: `${at * 60}ms` }}>
      {art && (card.drawing === 'lines' ? <DeskArt className="pnx-card-art" seed={card.title + card.big} drawn={at} /> : <Scene name={card.drawing!} className="pnx-card-art" />)}
      <div className="pnx-card-words">
        {card.title && <p className={card.big ? 'pnx-card-label' : 'pnx-card-title'}>{card.title}</p>}
        {card.big && <p className="pnx-card-big">{card.big}</p>}
        {card.text && <p className="pnx-card-text">{card.text}</p>}
        {card.rows.length > 0 && (
          <dl className="pnx-card-rows" data-long={long || undefined}>
            {card.rows.map(([a, b], i) => <div key={i}><dt>{a}</dt><dd>{b}</dd></div>)}
          </dl>
        )}
        {card.list.length > 0 && (
          <ul className="pnx-card-list">
            {card.list.map((it, i) => <li key={i} data-done={it.done}>{it.done !== undefined && <span className="pnx-hidden-words">{it.done ? 'Done: ' : 'To do: '}</span>}{it.text}</li>)}
          </ul>
        )}
        {card.bars.length > 0 && (
          <ul className="pnx-card-bars">
            {card.bars.map((b, i) => <li key={i}><span>{b.label}</span><i aria-hidden="true"><i style={{ width: `${Math.max(2, (b.value / most) * 100)}%` }} /></i><b>{b.shown}</b></li>)}
          </ul>
        )}
        {card.buttons.length > 0 && send && (
          <div className="pnx-card-do">
            {card.buttons.map((b) => (
              <button
                key={b}
                type="button"
                disabled={sent !== null}
                data-sent={sent === b || undefined}
                onClick={() => {
                  setSent(b);
                  void Promise.resolve(send(b)).catch(() => setSent(null));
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
}

export function ReplyCards({ source, streaming }: { source: string; streaming: boolean }) {
  const cards = useMemo(() => readCards(source), [source]);
  if (!cards) {
    // Still being written, its shape is there; written and unreadable, its words are.
    return streaming ? <div className="pnx-cards" role="status" aria-label="Making a card"><div className="pnx-card pnx-card-ghost" /></div> : <CodeBlock language="json" code={cardsAsText(source)} />;
  }
  return (
    <div className="pnx-cards" data-many={cards.length > 1 || undefined}>
      {cards.map((c, i) => <Tile key={i} card={c} at={i} alone={cards.length === 1} />)}
    </div>
  );
}
