/* A long message of yours, folded to its first ten lines. A pasted page stood in the chat whole, and the answer to it
   was three screens further down; you know what you pasted, and came for the answer. */
import { useRef } from 'react';
import { Body1, Button, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxChevronDown16, PnxChevronUp16, type HiddenSpan } from '@primnox/ui';
import { HiddenWords } from './HiddenWords';
import { useFold } from './useFold';

/** How many lines of it are shown. */
export const LINES = 10;

const useStyles = makeStyles({
  folded: {
    maxHeight: `calc(${LINES} * 26px * var(--pnx-text, 1))`,
    overflow: 'hidden',
    maskImage: 'linear-gradient(to bottom, #000 72%, transparent)',
    WebkitMaskImage: 'linear-gradient(to bottom, #000 72%, transparent)',
  },
  more: { marginTop: tokens.spacingVerticalXS, marginLeft: '-8px' },
});

export function LongMessage({ text, hidden, className }: { text: string; hidden?: readonly HiddenSpan[]; className?: string }) {
  const s = useStyles();
  const box = useRef<HTMLDivElement>(null);
  const fold = useFold(box, text, (el) => LINES * (parseFloat(getComputedStyle(el.firstElementChild ?? el).lineHeight) || 26));
  return (
    <>
      <div ref={box} className={fold.folded ? s.folded : undefined}>
        <Body1 className={mergeClasses('pnx-you-words', className)} dir="auto">
          <HiddenWords text={text} hidden={hidden} />
        </Body1>
      </div>
      {fold.folds && (
        <Button appearance="subtle" size="small" className={s.more} icon={fold.folded ? <PnxChevronDown16 /> : <PnxChevronUp16 />} aria-expanded={!fold.folded} onClick={fold.toggle}>
          {fold.folded ? 'Show all' : 'Show less'}
        </Button>
      )}
    </>
  );
}
