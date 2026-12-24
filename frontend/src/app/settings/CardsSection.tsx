import { useCallback, useEffect, useState } from 'react';
import { Caption1, Text, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxCheck } from '@primnox/ui';
import { api, errorText } from '../../lib/crs';
import { CARD_WAYS, readWay, showWay, useCardWay, WAY_KEY, WayContext, type CardWay } from '../cardWay';
import { CouldntLoad } from '../CouldntLoad';
import { ReplyCards } from '../ReplyCards';
import { Section } from './shared';

/* How the cards in a reply look: the person picks what they are made of and how they are coloured, and the model
 * designs each card inside that (context/cards.py, web/cardsPrompt.ts). Each choice is a card as it would come, drawn
 * by what draws them in a chat, so there is nothing to imagine. */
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
const WAY_LABEL: Record<CardWay, string> = { flat: 'Flat', poured: 'Poured', liquid: 'Liquid' };
const WAY_SAYS: Record<CardWay, string> = {
  flat: 'Solid tiles, as on Home.',
  poured: 'The drop pours each answer out.',
  liquid: 'Glossy slabs with light in them.',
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

const useStyles = makeStyles({
  ways: { gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', '@media (max-width: 700px)': { gridTemplateColumns: 'minmax(0, 1fr)' } },
  what: { color: tokens.colorNeutralForeground2, fontWeight: tokens.fontWeightSemibold, marginTop: tokens.spacingVerticalS },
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
  const s = useStyles();
  const [look, setLook] = useState<CardLook | null>(null);
  const [turn, setTurn] = useState(0);
  // Counts the presses: the way that is picked shows how its cards arrive.
  const [poured, setPoured] = useState(0);
  const way = useCardWay();
  const [unread, setUnread] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  const load = useCallback(() => {
    let live = true;
    api.settings()
      .then((r) => { if (live) { setLook(readLook(r.stored?.[KEY])); showWay(readWay(r.stored?.[WAY_KEY])); setUnread(null); } })
      .catch((e) => live && setUnread(errorText(e)));
    return () => { live = false; };
  }, []);
  useEffect(load, [load]);

  /** Shown at once, and put back when it couldn't be kept. */
  const keep = async (key: string, next: string, back: () => void) => {
    setFailed(null);
    try {
      const r = await api.writeSettings({ [key]: next });
      if (r.rejected?.[key]) throw new Error(r.rejected[key]);
    } catch (e) {
      back();
      setFailed(`That wasn\u2019t saved. ${errorText(e, 'Try again.')}`);
    }
  };
  const choose = (next: CardLook) => {
    if (next === 'surprise') setTurn((n) => (look === 'surprise' ? n + 1 : n));
    if (next === look) return;
    const was = look;
    setLook(next);
    void keep(KEY, next, () => setLook(was));
  };
  const chooseWay = (next: CardWay) => {
    setPoured((n) => n + 1);
    if (next === way) return;
    showWay(next);
    void keep(WAY_KEY, next, () => showWay(way));
  };
  const wears = look === null || look === 'off' ? 'calm' : look;

  return (
    <Section title="Cards" lead="When an answer is better seen than read, Primnox designs a card for it. Pick how they look, and it designs inside that. In a chat you can still ask for anything.">
      {unread && <CouldntLoad what="how your cards look" error={unread} retry={load} />}
      {look !== 'off' && (
        <>
          <Caption1 className={s.what} id="pnx-card-way">What they are made of</Caption1>
          <div className={mergeClasses(s.looks, s.ways)} role="radiogroup" aria-labelledby="pnx-card-way">
            {CARD_WAYS.map((w) => (
              <button key={w} type="button" role="radio" aria-checked={way === w} aria-label={`${WAY_LABEL[w]}. ${WAY_SAYS[w]}`} disabled={look === null} className={mergeClasses(s.look, way === w && s.active)} onClick={() => chooseWay(w)}>
                <span aria-hidden="true">
                  <WayContext.Provider value={w}><ReplyCards key={way === w ? poured : -1} source={shown(wears, turn)} streaming={way === w && poured > 0} /></WayContext.Provider>
                </span>
                <span className={s.name}>
                  <Text weight="semibold">{WAY_LABEL[w]}</Text>
                  {way === w && <PnxCheck fontSize={16} className="pnx-pop" />}
                </span>
                <Caption1 className={s.says}>{WAY_SAYS[w]}</Caption1>
              </button>
            ))}
          </div>
          <Caption1 className={s.what} id="pnx-card-look">Their colours</Caption1>
        </>
      )}
      <div className={s.looks} role="radiogroup" aria-label="Their colours">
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
      {failed ? <Caption1 role="alert" className={s.note}>{failed}</Caption1> : <Caption1 className={s.note}>New colours start with your next message, and old cards keep theirs. What they are made of changes everywhere.</Caption1>}
    </Section>
  );
}
