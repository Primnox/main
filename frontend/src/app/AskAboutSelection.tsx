/* Select words in what Primnox wrote or a command answered in a Code session, and ask about them: they go into the box as a
   quote, with room for the question under it. Chat has had this (views/ChatView.tsx, with its marks and notes beside it); in
   Code you copied the words, and typed what they were. */
import { useEffect, useState, type RefObject } from 'react';
import { Button, makeStyles, mergeClasses } from '@fluentui/react-components';
import { PnxQuote } from '@primnox/ui';
import { quoteForReply } from '../lib/quote';

const useStyles = makeStyles({ at: { position: 'fixed', zIndex: 10 } });
type At = { x: number; y: number; below: boolean; text: string };

/* Not your own request, which you can write again, and not a place to type in. */
const NOT_HERE = '[data-jump="prompt"], textarea, input, [contenteditable="true"], .xterm, [data-find-skip]';
const elementOf = (n: Node | null) => (n instanceof Element ? n : n?.parentElement ?? null);

export function AskAboutSelection({ scroller, onQuote }: { scroller: RefObject<HTMLElement>; onQuote: (quote: string) => void }) {
  const s = useStyles();
  const [at, setAt] = useState<At | null>(null);
  useEffect(() => {
    const read = () => {
      const sel = window.getSelection();
      const text = sel?.toString() ?? '';
      if (!sel || sel.isCollapsed || !text.trim() || sel.rangeCount === 0) return setAt(null);
      const from = elementOf(sel.anchorNode);
      const to = elementOf(sel.focusNode);
      const turn = from?.closest('[data-turn]');
      // Within one answer: a selection dragged over two takes the request between them along.
      if (!turn || turn !== to?.closest('[data-turn]') || !scroller.current?.contains(turn) || from?.closest(NOT_HERE) || to.closest(NOT_HERE)) return setAt(null);
      const rect = sel.getRangeAt(0).getBoundingClientRect();
      const below = rect.top < 96; // no room above, under the top bar
      setAt({ x: rect.left + rect.width / 2, y: below ? rect.bottom + 8 : rect.top - 8, below, text });
    };
    // After the browser settles the selection. A press on the pill itself is not a press on the page.
    const onUp = (e: Event) => {
      if (!(e.target as Element | null)?.closest?.('.pnx-quote')) window.setTimeout(read, 0);
    };
    const onChange = () => {
      if (window.getSelection()?.isCollapsed) setAt(null);
    };
    const away = () => setAt(null); // its words have moved
    const box = scroller.current;
    document.addEventListener('mouseup', onUp);
    document.addEventListener('keyup', onUp);
    document.addEventListener('selectionchange', onChange);
    box?.addEventListener('scroll', away, { passive: true });
    return () => {
      document.removeEventListener('mouseup', onUp);
      document.removeEventListener('keyup', onUp);
      document.removeEventListener('selectionchange', onChange);
      box?.removeEventListener('scroll', away);
    };
  }, [scroller]);
  if (!at) return null;
  return (
    <div className={mergeClasses('pnx-quote', s.at)} style={{ left: at.x, top: at.y, transform: `translate(-50%, ${at.below ? '0' : '-100%'})` }}>
      <Button
        size="small"
        shape="circular"
        icon={<PnxQuote />}
        onMouseDown={(e) => e.preventDefault()} // keeps the selection while the press lands
        onClick={() => {
          const quote = quoteForReply(at.text);
          setAt(null);
          window.getSelection()?.removeAllRanges();
          if (quote) onQuote(quote);
        }}
      >
        Ask about this
      </Button>
    </div>
  );
}
