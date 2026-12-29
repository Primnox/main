/* Home as it will be, small, beside the first screens: the same rail, tiles and message box, laid out at the size of
 * the window and drawn to fit. What is chosen shows in it at once, and at the end it grows until it is the real one
 * (Setup.tsx, `grow`). A picture: nothing in it can be pressed, and it is one image to a screen reader. */
import { useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type Ref, type RefObject } from 'react';
import { makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { FluentRail, PnxAdd20, PnxArrowUp20, PnxCheckCircleFilled, PnxChevronDown, PnxDocument20 } from '@primnox/ui';
import { IS_WEB } from '../../lib/platform';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { firstName } from '../called';
import { greeting } from '../ChatHome';
import { COLOURS, dress, INK } from '../desk/colours';
import { DeskArt } from '../desk/DeskArt';
import { inOrder } from '../desk/first';
import { Motif, type MotifName } from '../desk/Motif';
import { arrange, STARTERS, type Thing } from '../desk/things';
import { Drop } from '../Drop';
import type { Mood } from '../dropMood';
import { seedOf, TileSkin } from '../liquid/Skin';

/** What Primnox does by itself, shown where it would be seen. */
export type Shown = { remembered: boolean; told: boolean; hidden: boolean | null };
/** The narrowest window with the rail beside Home (App.tsx). */
const RAIL_FROM = 900;

const useStyles = makeStyles({
  room: { position: 'absolute', inset: 0 },
  // Laid out at its full size and drawn smaller, so its own rules for narrow and wide decide as they will.
  win: {
    position: 'absolute',
    top: 0,
    left: 0,
    transformOrigin: '0 0',
    display: 'flex',
    overflow: 'hidden',
    pointerEvents: 'none',
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
  },
  copy: { backgroundColor: INK, opacity: 0.28 },
  main: { position: 'relative', flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  asks: { fontSize: 'clamp(28px, 3.5vw, 50px)', lineHeight: 1.12, fontWeight: 700, letterSpacing: '-0.045em', color: '#65656f', maxWidth: 'calc(100% - 130px)' },
  said: { color: tokens.colorNeutralForeground1, fontSize: 'clamp(24px, 2.7vw, 40px)' },
  hidden: { borderRadius: '8px', backgroundColor: 'var(--pnx-main)', color: 'transparent', padding: '0 4px', transitionProperty: 'background-color, color', transitionDuration: tokens.durationSlow },
  shown: { padding: '0 4px', transitionProperty: 'background-color, color', transitionDuration: tokens.durationSlow },
  row: { display: 'flex', alignItems: 'center', gap: '22px', minHeight: '44px', color: tokens.colorNeutralForeground2, fontSize: tokens.fontSizeBase300 },
  model: { marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: '6px', padding: '6px 12px', borderRadius: tokens.borderRadiusCircular, transitionProperty: 'background-color', transitionDuration: tokens.durationSlow },
  lit: { backgroundColor: 'var(--pnx-main)', color: INK, fontWeight: 600 },
  send: { display: 'grid', placeItems: 'center', width: '36px', height: '36px', borderRadius: tokens.borderRadiusCircular, backgroundColor: tokens.colorNeutralBackground4 },
  told: {
    position: 'absolute',
    zIndex: 3,
    top: '16px',
    right: '20px',
    display: 'flex',
    alignItems: 'center',
    gap: '14px',
    padding: '16px 22px',
    borderRadius: '16px',
    backgroundColor: tokens.colorNeutralBackground1,
    boxShadow: tokens.shadow28,
    fontSize: '20px',
    fontWeight: 600,
    transitionProperty: 'opacity, transform',
    transitionDuration: '320ms',
    transitionTimingFunction: 'var(--pnx-ease-out)',
  },
  away: { opacity: 0, transform: 'translateY(-24px)' },
});

const REMEMBERED: Thing & { picture: MotifName } = { key: 'setup-event', kind: 'event', id: 'setup-event', title: 'Mum’s birthday', line: 'You said so in a chat last week', big: 'Saturday', at: 0, picture: 'people' };

/** Tiles that changed places slide to the new ones. */
function useSlide(board: RefObject<HTMLUListElement>, order: string) {
  const was = useRef<Map<string, { x: number; y: number }>>(new Map());
  useLayoutEffect(() => {
    const now = new Map<string, { x: number; y: number }>();
    board.current?.querySelectorAll<HTMLElement>('.pnx-slot').forEach((el) => {
      const at = { x: el.offsetLeft, y: el.offsetTop };
      const key = el.dataset.key ?? '';
      const from = was.current.get(key);
      now.set(key, at);
      if (from && (from.x !== at.x || from.y !== at.y) && !prefersReducedMotion())
        el.animate?.([{ transform: `translate(${from.x - at.x}px, ${from.y - at.y}px)` }, { transform: 'none' }], { duration: 460, easing: 'cubic-bezier(0.77, 0, 0.175, 1)' });
    });
    was.current = now;
  }, [board, order]);
}

export function SmallHome({ winRef, page, root, called, account, first, mood, shows, model, modelLit, copied }: {
  winRef: Ref<HTMLDivElement>;
  /** What the real one will fill: everything under the title bar. */
  page: RefObject<HTMLElement>;
  /** Where the drop looks: it leans towards what is typed in there. */
  root: RefObject<HTMLElement>;
  called: string;
  account: string;
  first: readonly string[];
  mood: Mood;
  /** On the screen about what it does by itself; null on the others. */
  shows: Shown | null;
  model: string | null;
  modelLit: boolean;
  /** On the screen about a backup: there are two of it. */
  copied: boolean;
}) {
  const s = useStyles();
  const room = useRef<HTMLDivElement>(null);
  const board = useRef<HTMLUListElement>(null);
  const [fit, setFit] = useState<{ w: number; h: number; scale: number; x: number; y: number } | null>(null);
  useLayoutEffect(() => {
    const el = room.current;
    if (!el) return undefined;
    const measure = () => {
      const [w, h] = [page.current?.offsetWidth || window.innerWidth, page.current?.offsetHeight || window.innerHeight];
      const [rw, rh] = [el.clientWidth, el.clientHeight];
      if (!rw || !rh) return;
      // On a phone there is a strip of room: the top of Home, large enough to read.
      const wide = w > RAIL_FROM;
      const scale = wide ? Math.min((rw * 0.9) / w, (rh * 0.88) / h) : (rw - 40) / w;
      setFit({ w, h, scale, x: (rw - w * scale) / 2, y: wide ? (rh - h * scale) / 2 : 20 });
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return undefined;
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    if (page.current) ro.observe(page.current);
    return () => ro.disconnect();
  }, [page]);

  const starters = IS_WEB ? STARTERS.filter((x) => x.id !== 'code') : STARTERS;
  const things = useMemo(() => {
    const all = arrange({ chats: [], files: [], code: [], notes: [], events: [] }, () => '', { starters: inOrder(starters, first) });
    // Where Home puts what is next in the calendar.
    if (shows?.remembered) all[Math.min(3, all.length - 1)] = REMEMBERED;
    return all;
  }, [starters.length, first, shows?.remembered]); // eslint-disable-line react-hooks/exhaustive-deps -- STARTERS never changes
  const colours = dress(things.map((t) => t.key), () => false);
  useSlide(board, things.map((t) => t.key).join(' '));

  const name = called || firstName(account);
  const box = fit && { width: `${fit.w}px`, height: `${fit.h}px`, borderRadius: `${20 / fit.scale}px`, transform: `translate(${fit.x}px, ${fit.y}px) scale(${fit.scale})` };
  return (
    <div ref={room} className={s.room} role="img" aria-label="Your Home, as you are setting it up">
      {box && fit && (
        <div aria-hidden="true" {...{ inert: '' }}>
          <div className={mergeClasses(s.win, s.copy)} style={{ ...box, transition: 'transform 620ms var(--pnx-ease-travel)', transform: `translate(${fit.x + (copied ? 22 : 0)}px, ${fit.y + (copied ? 22 : 0)}px) scale(${fit.scale})` }} />
          <div ref={winRef} className={s.win} style={box}>
            {fit.w > RAIL_FROM && (
              <FluentRail collapsed still chatOnly={IS_WEB} activeView="chats" connected accountName={account}
                onNavigate={() => undefined} onNewChat={() => undefined} onSearch={() => undefined} onSettings={() => undefined} onToggleCollapsed={() => undefined} />
            )}
            <div className={mergeClasses('pnx-aurora', s.main)}>
              <div className={mergeClasses(s.told, !shows?.told && s.away)}>
                <PnxCheckCircleFilled fontSize={24} />Your slides are ready
              </div>
              <div className="pnx-desk">
                <header className="pnx-desk-head">
                  <h1>{greeting()}{name ? <>, <span style={{ color: 'var(--colorBrandForeground1)' }}>{name}.</span></> : '.'}</h1>
                  {!shows?.told && <time>{new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })}</time>}
                </header>
                <ul ref={board} className="pnx-board" data-ready="">
                  {things.map((t, i) => (
                    <li key={t.key} data-key={t.key} className="pnx-slot" data-slot={i}>
                      <div className="pnx-tile" data-kind={t.kind} data-big={t.big ? '' : undefined} style={{ backgroundColor: colours[i], color: INK, '--pnx-thing': colours[i] } as CSSProperties}>
                        <TileSkin colour={colours[i]} seed={seedOf(t.key)} />
                        {t === REMEMBERED ? <Motif name={REMEMBERED.picture} className="pnx-tile-art pnx-tile-scene" /> : <DeskArt seed={t.key} drawn={(COLOURS as readonly string[]).indexOf(colours[i])} />}
                        <span className="pnx-tile-title">{t.title}</span>
                        {t.big && <span className="pnx-tile-big">{t.big}</span>}
                        <span className="pnx-tile-line">{t.line}</span>
                      </div>
                    </li>
                  ))}
                </ul>
                {/* The room the real box keeps under it (ChatView.tsx): without it everything was 16 px off at the end. */}
                <div className="pnx-ask-tile" style={{ paddingBottom: '16px' }}>
                  <Drop root={root} mood={mood} />
                  <div className="pnx-composer pnx-askbox" style={{ display: 'flex', flexDirection: 'column' }}>
                    {typeof shows?.hidden === 'boolean' ? (
                      <span className={mergeClasses(s.asks, s.said)}>
                        Write to <Name hide={shows.hidden}>Priya Nair</Name> at <Name hide={shows.hidden}>12 Lake Road</Name>
                      </span>
                    ) : (
                      <span className={s.asks}>Ask anything…</span>
                    )}
                    <span className={s.row}>
                      <PnxAdd20 /><PnxDocument20 />
                      <span className={mergeClasses(s.model, modelLit && s.lit)}>{model ?? 'Model'}<PnxChevronDown fontSize={14} /></span>
                      <span className={s.send}><PnxArrowUp20 /></span>
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function Name({ hide, children }: { hide: boolean; children: string }) {
  const s = useStyles();
  return <span className={hide ? s.hidden : s.shown}>{children}</span>;
}
