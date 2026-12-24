import { useCallback, useEffect, useState } from 'react';
import { Caption1, Text, makeStyles, mergeClasses } from '@fluentui/react-components';
import { PnxCheck } from '@primnox/ui';
import { api, errorText } from '../../lib/crs';
import { APP_STYLES, readStyle, showStyle, STYLE_KEY, StyleContext, useAppStyle, type AppStyle } from '../appStyle';
import { CouldntLoad } from '../CouldntLoad';
import { ReplyCards } from '../ReplyCards';
import { useLookStyles } from './CardsSection';
import { Section } from './shared';

/* What the whole app is made of (app/appStyle.ts). Each is shown as an answer in it; the one that is picked arrives as
 * its answers do, and again when it is pressed again. The rest of the app has changed behind it by then. */
const LABEL: Record<AppStyle, string> = { flat: 'Flat', poured: 'Poured', liquid: 'Liquid' };
const SAYS: Record<AppStyle, string> = {
  flat: 'Solid tiles and line drawings.',
  poured: 'The drop does the work, and pours answers out.',
  liquid: 'Glossy, with light moving in it.',
};
const DINNER = JSON.stringify({ title: 'Dinner at Ritz', big: '₹1,800', drawing: 'food', palette: 'teal' });

const useStyles = makeStyles({
  three: { gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', '@media (max-width: 700px)': { gridTemplateColumns: 'minmax(0, 1fr)' } },
});

export function StyleSection() {
  const s = useLookStyles();
  const own = useStyles();
  const style = useAppStyle();
  const [read, setRead] = useState(false);
  const [presses, setPresses] = useState(0);
  const [unread, setUnread] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const load = useCallback(() => {
    let live = true;
    api.settings()
      .then((r) => { if (live) { showStyle(readStyle(r.stored?.[STYLE_KEY])); setRead(true); setUnread(null); } })
      .catch((e) => live && setUnread(errorText(e)));
    return () => { live = false; };
  }, []);
  useEffect(load, [load]);

  const choose = async (next: AppStyle) => {
    setPresses((n) => n + 1);
    if (next === style) return;
    showStyle(next);
    setFailed(null);
    try {
      const r = await api.writeSettings({ [STYLE_KEY]: next });
      if (r.rejected?.[STYLE_KEY]) throw new Error(r.rejected[STYLE_KEY]);
    } catch (e) {
      showStyle(style);
      setFailed(`That wasn\u2019t saved. ${errorText(e, 'Try again.')}`);
    }
  };

  return (
    <Section title="Style" lead="What Primnox is made of, everywhere: your tiles on Home, the cards it designs for you, and what you see while it thinks.">
      {unread && <CouldntLoad what="your style" error={unread} retry={load} />}
      <div className={mergeClasses(s.looks, own.three)} role="radiogroup" aria-label="Style">
        {APP_STYLES.map((w) => (
          <button key={w} type="button" role="radio" aria-checked={style === w} aria-label={`${LABEL[w]}. ${SAYS[w]}`} disabled={!read} className={mergeClasses(s.look, style === w && s.active)} onClick={() => void choose(w)}>
            <span aria-hidden="true">
              <StyleContext.Provider value={w}><ReplyCards key={style === w ? presses : -1} source={DINNER} streaming={style === w && presses > 0} /></StyleContext.Provider>
            </span>
            <span className={s.name}>
              <Text weight="semibold">{LABEL[w]}</Text>
              {style === w && <PnxCheck fontSize={16} className="pnx-pop" />}
            </span>
            <Caption1 className={s.says}>{SAYS[w]}</Caption1>
          </button>
        ))}
      </div>
      {failed && <Caption1 role="alert" className={s.note}>{failed}</Caption1>}
    </Section>
  );
}
