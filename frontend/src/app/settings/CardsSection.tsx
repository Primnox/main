import { useCallback, useEffect, useRef, useState } from 'react';
import { Caption1, Text, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxCheck } from '@primnox/ui';
import { api, errorText } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { ReplyCards } from '../ReplyCards';
import { Section } from './shared';

/* How the cards in a reply are coloured: the person picks, and the model designs each card inside that
 * (context/cards.py, web/cardsPrompt.ts). Each choice is a card as it would come, drawn by what draws them in a chat,
 * so there is nothing to imagine. What they are made of is the whole app's (StyleSection.tsx). */
const KEY = 'chat.cards';
export const CARD_LOOKS = ['calm', 'loud', 'surprise', 'off'] as const;
export type CardLook = (typeof CARD_LOOKS)[number];
export const readLook = (v: unknown): CardLook => ((CARD_LOOKS as readonly unknown[]).includes(v) ? (v as CardLook) : 'calm');

const LABEL: Record<CardLook, string> = { calm: 'Calm', loud: 'Loud', surprise: 'Surprise me', off: 'No cards' };
const SAYS: Record<CardLook, string> = {
  calm: 'Soft colours, like the rest of Primnox.',
  loud: 'Bright colours, big fonts and patterns.',
  surprise: 'Primnox makes up a new look every time.',
  off: 'Just words.',
};
/** The same dinner in each. Pressing Surprise me again shows another. */
const DINNER = { title: 'Dinner at Ritz', big: '₹1,800', drawing: 'food' };
const SURPRISES = [
  { palette: ['#1F1B5C', '#FFE9C7', '#FF7A59'], font: 'storybook', pattern: 'stars' },
  { palette: ['#C8F04B', '#1D2B0A', '#1D2B0A'], font: 'sporty', pattern: 'stripes' },
  { palette: ['#6A1138', '#FFD9E6', '#FFB23E'], font: 'elegant', pattern: 'confetti' },
  { palette: ['#0E3B43', '#D7FFF1', '#FF9FB2'], font: 'playful', pattern: 'waves' },
];
const shown = (look: CardLook, turn: number) => JSON.stringify({
  ...DINNER,
  ...(look === 'calm' ? { palette: 'teal' } : look === 'loud' ? { palette: 'mango', font: 'festive', pattern: 'rays' } : SURPRISES[turn % SURPRISES.length]),
});

export const useLookStyles = makeStyles({
  looks: { display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: tokens.spacingHorizontalM },
  look: {
    display: 'flex', flexDirection: 'column', gap: '2px', padding: '10px 10px 14px', textAlign: 'start', cursor: 'pointer', color: 'inherit', font: 'inherit',
    borderRadius: '24px', border: `2px solid transparent`, backgroundColor: tokens.colorNeutralBackground2,
    ':hover': { backgroundColor: tokens.colorNeutralBackground2Hover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '2px' },
    '& .pnx-cards': { margin: '0 0 10px' },
    '& .pnx-card:not([data-way])': { borderRadius: '16px', minHeight: '168px', padding: '18px 20px' },
    '& .pnx-card[data-way]': { minHeight: '120px' },
    // Alone and this narrow, a chat lays the drawing faint behind the words; here there are few, and it has the corner.
    '& .pnx-card .pnx-card-art': { opacity: 1, width: '52%', height: '52%' },
  },
  active: { border: `2px solid ${tokens.colorBrandStroke1}` },
  words: { boxSizing: 'border-box', minHeight: '168px', margin: '0 0 10px', padding: '18px 20px', borderRadius: '16px', backgroundColor: tokens.colorNeutralBackground1, lineHeight: '24px' },
  name: { display: 'flex', alignItems: 'center', gap: '6px', padding: '0 8px', minHeight: '22px' },
  says: { padding: '0 8px', color: tokens.colorNeutralForeground3 },
  note: { color: tokens.colorNeutralForeground3 },
});

export function CardsSection() {
  const s = useLookStyles();
  const [look, setLook] = useState<CardLook | null>(null);
  const [turn, setTurn] = useState(0);
  const [unread, setUnread] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  const load = useCallback(() => {
    let live = true;
    api.settings()
      .then((r) => { if (live) { setLook(readLook(r.stored?.[KEY])); setUnread(null); } })
      .catch((e) => live && setUnread(errorText(e)));
    return () => { live = false; };
  }, []);
  useEffect(load, [load]);

  /* Shown at once, and put back when it couldn't be kept. One write at a time and only the last press after it, as with
     the style (appStyle.ts): pressed quickly, the three could land in any order. */
  const line = useRef<{ wanted: CardLook | null; busy: boolean }>({ wanted: null, busy: false });
  const keep = async (next: CardLook, was: CardLook | null) => {
    setFailed(null);
    line.current.wanted = next;
    if (line.current.busy) return;
    line.current.busy = true;
    let kept = was;
    while (line.current.wanted) {
      const now: CardLook = line.current.wanted;
      line.current.wanted = null;
      try {
        const r = await api.writeSettings({ [KEY]: now });
        if (r.rejected?.[KEY]) throw new Error(r.rejected[KEY]);
        kept = now;
      } catch (e) {
        if (line.current.wanted) continue; // Pressed again since: that one decides.
        setLook(kept);
        setFailed(`That wasn\u2019t saved. ${errorText(e, 'Try again.')}`);
      }
    }
    line.current.busy = false;
  };
  const choose = (next: CardLook) => {
    if (next === 'surprise') setTurn((n) => (look === 'surprise' ? n + 1 : n));
    if (next === look) return;
    setLook(next);
    void keep(next, look);
  };

  return (
    <Section title="Cards" lead="When an answer is better seen than read, Primnox designs a card for it. Pick their colours, and it designs inside that. In a chat you can still ask for anything.">
      {unread && <CouldntLoad what="how your cards look" error={unread} retry={load} />}
      <div className={s.looks} role="radiogroup" aria-label="Cards">
        {CARD_LOOKS.map((l) => (
          <button key={l} type="button" role="radio" aria-checked={look === l} aria-label={`${LABEL[l]}. ${SAYS[l]}`} disabled={look === null} className={mergeClasses(s.look, look === l && s.active)} onClick={() => choose(l)}>
            <span aria-hidden="true">
              {l === 'off' ? <span className={s.words} style={{ display: 'block' }}>Dinner at Ritz came to ₹1,800.</span> : <ReplyCards key={l === 'surprise' ? turn : 0} source={shown(l, turn)} streaming={false} />}
            </span>
            <span className={s.name}>
              <Text weight="semibold">{LABEL[l]}</Text>
              {look === l && <PnxCheck fontSize={16} className="pnx-pop" />}
            </span>
            <Caption1 className={s.says}>{SAYS[l]}</Caption1>
          </button>
        ))}
      </div>
      {failed ? <Caption1 role="alert" className={s.note}>{failed}</Caption1> : <Caption1 className={s.note}>From your next message. Cards already in your chats stay as they are.</Caption1>}
    </Section>
  );
}
