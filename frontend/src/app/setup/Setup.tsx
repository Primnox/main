/* The first screens: who you are, what it is for, how it looks, what it does by itself, what answers, and a copy.
 *
 * Until 2026-12-29 a new person went from the sign-in to a question about models, to one about GitHub, to an empty Home,
 * and nobody was told that Primnox remembers, hides names or can look any other way. Here their own Home stands beside
 * the questions and changes with every answer (SmallHome.tsx), so the questions explain themselves; at the end it grows
 * until it is the real one. Every screen has an answer already, and all of it can be skipped.
 *
 * Nothing is asked that has been settled: no model where one answers, no backup where there is one. */
import { useCallback, useEffect, useRef, useState, type ReactNode, type RefObject } from 'react';
import { Body1, Button, Caption1, Field, Input, Link, Switch, Tooltip, makeStyles, mergeClasses, tokens, typographyStyles } from '@fluentui/react-components';
import { BACKDROPS, FluentTitleBar, getPalette, PALETTES, PnxBook20, PnxCalendar20, PnxCheck, PnxCode20, PnxDesktop, PnxLightbulb20, PnxMoon, PnxSlides20, PnxSun, pressedAt, primnoxTheme, useBackdrop, usePalette, useThemeMode, type ThemeMode } from '@primnox/ui';
import { API, api, errorText, type ModelProfiles, type PartState } from '../../lib/crs';
import { isComposing } from '../../lib/keys';
import { prefersReducedMotion } from '../../lib/motionPrefs';
import { IS_WEB } from '../../lib/platform';
import { BackupSetup } from '../account/BackupSetup';
import { ChooseModel } from '../account/ChooseModel';
import { useAccount } from '../account/context';
import { APP_STYLES, pickStyle, StyleContext, useAppStyle, type AppStyle } from '../appStyle';
import { firstName, keepCalled, NAME_MAX, showCalled, useCalled } from '../called';
import { COLOURS } from '../desk/colours';
import { DeskArt } from '../desk/DeskArt';
import { setDeskFirst, useDeskFirst } from '../desk/first';
import { happened, homeMood, type Mood } from '../dropMood';
import { wokeUp } from '../HomeDrop';
import { TileSkin } from '../liquid/Skin';
import { readNotifyWhenReady, setNotifyWhenReady } from '../notifyPref';
import { keepAt, readAt, setupDone, setupIsUp } from './state';
import { SmallHome } from './SmallHome';

type Step = 'you' | 'look' | 'itself' | 'model' | 'backup';
const GROW_MS = 760;
/** The real Home is looked for this long before the small one gives way to whatever is there. */
const HOME_WITHIN_MS = 3000;

const useStyles = makeStyles({
  over: { position: 'fixed', inset: 0, zIndex: 900, display: 'flex', flexDirection: 'column', backgroundColor: tokens.colorNeutralBackground3, color: tokens.colorNeutralForeground1, transitionProperty: 'opacity', transitionDuration: '260ms' },
  gone: { opacity: 0, pointerEvents: 'none' },
  page: { position: 'relative', flex: 1, minHeight: 0, overflowY: 'auto', display: 'flex', padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXXL}`, '@media (max-width: 900px)': { padding: tokens.spacingHorizontalL } },
  /* As the sign-in stands (account/SignInScreen.tsx): the large tile, and what is asked beside it. */
  two: {
    margin: 'auto',
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 372px)',
    alignItems: 'stretch',
    gap: 'clamp(32px, 5vw, 80px)',
    width: 'min(1240px, 100%)',
    '@media (max-width: 900px)': { gridTemplateColumns: 'minmax(0, 420px)', justifyContent: 'center', gridTemplateRows: 'auto 1fr', gap: tokens.spacingVerticalXL, margin: '0 auto' },
  },
  stage: {
    position: 'relative',
    zIndex: 1,
    height: 'min(620px, calc(100dvh - 128px))',
    minHeight: '420px',
    borderRadius: '24px',
    overflow: 'hidden',
    transitionProperty: 'background-color',
    transitionDuration: '600ms',
    '@media (max-width: 900px)': { height: '204px', minHeight: 0 },
    '@media (max-width: 900px) and (max-height: 620px)': { display: 'none' },
  },
  free: { overflow: 'visible !important' },
  /* As tall as the tile whatever is asked, so the heading and the button stay where they are from one to the next. */
  side: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, minWidth: 0, transitionProperty: 'opacity', transitionDuration: '180ms' },
  out: { opacity: 0 },
  head: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  title: { ...typographyStyles.title2, margin: 0, outline: 'none', textWrap: 'balance' },
  lead: { color: tokens.colorNeutralForeground2 },
  body: { flex: 1, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, minHeight: 0 },
  foot: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  next: { width: '100%' },
  under: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', minHeight: '32px' },
  dots: { display: 'flex', gap: '6px', '& i': { display: 'block', width: '8px', height: '8px', borderRadius: tokens.borderRadiusCircular, backgroundColor: tokens.colorNeutralStroke1, transitionProperty: 'width, background-color', transitionDuration: tokens.durationSlow }, '& i[data-on]': { width: '24px', backgroundColor: tokens.colorNeutralForeground1 } },
  fine: { color: tokens.colorNeutralForeground3 },
  group: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, border: 0, margin: 0, padding: 0, minWidth: 0 },
  legend: { padding: 0, marginBottom: tokens.spacingVerticalS, fontWeight: tokens.fontWeightSemibold },
  // What it is for: a row each, as wide as the panel.
  use: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    minHeight: '46px',
    padding: `0 ${tokens.spacingHorizontalM}`,
    border: 0,
    borderRadius: '12px',
    backgroundColor: tokens.colorNeutralBackground1,
    color: tokens.colorNeutralForeground1,
    font: 'inherit',
    textAlign: 'left',
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '2px' },
  },
  picked: { backgroundColor: tokens.colorNeutralForeground1, color: tokens.colorNeutralBackground3, ':hover': { backgroundColor: tokens.colorNeutralForeground1 } },
  useWords: { display: 'flex', alignItems: 'baseline', gap: tokens.spacingHorizontalS, flex: 1, minWidth: 0 },
  useLine: { fontSize: tokens.fontSizeBase200, opacity: 0.72, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' },
  place: { fontVariantNumeric: 'tabular-nums', fontWeight: tokens.fontWeightSemibold },
  three: { display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: tokens.spacingHorizontalS },
  opt: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: '6px',
    padding: '8px',
    border: 0,
    borderRadius: '16px',
    backgroundColor: 'transparent',
    color: tokens.colorNeutralForeground1,
    font: 'inherit',
    fontSize: tokens.fontSizeBase200,
    textAlign: 'center',
    textWrap: 'balance',
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '2px' },
  },
  on: { backgroundColor: tokens.colorNeutralBackground1, fontWeight: tokens.fontWeightSemibold, boxShadow: `inset 0 0 0 2px ${tokens.colorNeutralForeground1}`, ':hover': { backgroundColor: tokens.colorNeutralBackground1 } },
  mode: { flexDirection: 'row', justifyContent: 'center', minHeight: '40px' },
  sample: { position: 'relative', isolation: 'isolate', overflow: 'hidden', width: '100%', height: '64px', borderRadius: '12px', color: '#0c0c14' },
  sampleArt: { position: 'absolute', inset: '-10% -8% 0 auto', width: '78%', height: '110%' },
  four: { display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: '4px' },
  ground: { display: 'flex', width: '100%', height: '30px', borderRadius: '8px', padding: '6px', boxSizing: 'border-box', '& i': { flex: 1, borderRadius: '4px' } },
  colours: { display: 'grid', gridTemplateColumns: 'repeat(9, minmax(0, 1fr))' },
  colour: {
    display: 'grid',
    placeItems: 'center',
    height: '40px',
    padding: 0,
    border: 0,
    background: 'none',
    cursor: 'pointer',
    borderRadius: '12px',
    '& i': { display: 'grid', placeItems: 'center', width: '26px', height: '26px', borderRadius: tokens.borderRadiusCircular, color: '#0c0c14', transitionProperty: 'width, height', transitionDuration: tokens.durationNormal },
    '&[aria-pressed="true"] i': { width: '34px', height: '34px' },
    ':focus-visible': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '-2px' },
  },
  rows: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  row: { display: 'flex', alignItems: 'flex-start', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalS} ${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}`, borderRadius: '16px', backgroundColor: tokens.colorNeutralBackground1 },
  rowWords: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '2px', paddingTop: '4px' },
  rowName: { fontWeight: tokens.fontWeightSemibold },
  wrong: { color: tokens.colorPaletteRedForeground1 },
  answers: { padding: tokens.spacingHorizontalXL, borderRadius: '16px', backgroundColor: tokens.colorNeutralBackground1, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
});

/** What Home begins with (desk/things.ts, STARTERS), in words for somebody who hasn't seen it. */
const USES = [
  { id: 'plan', name: 'Planning', line: 'A trip, a week, a budget', icon: <PnxLightbulb20 /> },
  { id: 'make', name: 'Making files', line: 'Slides, sheets, documents', icon: <PnxSlides20 /> },
  { id: 'learn', name: 'Learning', line: 'Lessons that draw themselves', icon: <PnxBook20 /> },
  { id: 'code', name: 'Coding', line: 'In your own folders', icon: <PnxCode20 /> },
  { id: 'day', name: 'Keeping track', line: 'Events and reminders', icon: <PnxCalendar20 /> },
];
const MODES: { mode: ThemeMode; label: string; icon: ReactNode }[] = [
  { mode: 'system', label: 'System', icon: <PnxDesktop fontSize={18} /> },
  { mode: 'light', label: 'Light', icon: <PnxSun fontSize={18} /> },
  { mode: 'dark', label: 'Dark', icon: <PnxMoon fontSize={18} /> },
];
const STYLES: Record<AppStyle, string> = { flat: 'Flat', poured: 'Poured', liquid: 'Liquid' };

/** What answers now, by name, or null when nothing does. */
async function answering(): Promise<string | null> {
  if (IS_WEB) {
    const [m, c] = await Promise.all([
      api.models() as Promise<ModelProfiles>,
      fetch(`${API}/web/beta-credit`).then((r) => (r.ok ? r.json() : null), () => null) as Promise<{ has?: boolean } | null>,
    ]);
    const p = m.profiles.find((x) => x.name === m.active);
    return p?.model ? p.model : c?.has ? 'AI credits' : null;
  }
  const h = (await api.health()) as { model?: { model?: string; base_url?: string } };
  return h.model?.base_url === 'local://echo' ? null : h.model?.model ?? 'Model';
}
/** "google/gemini-3-flash" is a place to find it; what it is called comes last. */
const short = (model: string) => model.split('/').pop() || model;

export function Setup({ first, onLeave, onDone }: {
  /** By itself, for somebody new. Asked for again in Settings, it can simply be closed. */
  first: boolean;
  /** Home may come up underneath. */
  onLeave: () => void;
  onDone: () => void;
}) {
  const s = useStyles();
  const { account } = useAccount();
  const own = account.user?.name || account.user?.email?.split('@')[0] || '';
  const called = useCalled();
  const uses = useDeskFirst();
  const { palette } = usePalette();

  const [model, setModel] = useState<string | null>(null);
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [step, setStep] = useState<Step>('you');
  const [leaving, setLeaving] = useState<'no' | 'growing' | 'gone'>('no');
  const [typing, setTyping] = useState(false);
  const itself = useItself();

  const page = useRef<HTMLDivElement>(null);
  const win = useRef<HTMLDivElement>(null);
  const title = useRef<HTMLHeadingElement>(null);
  /* A name that was only offered is kept when it is agreed to, and not when somebody skips it. */
  const agreed = useRef(false);

  /* Settled at the start: a step that vanished because it had just been answered would move everything after it. */
  useEffect(() => {
    let live = true;
    void answering().catch(() => 'Model').then((m) => {
      if (!live) return;
      setModel(m);
      const all: Step[] = ['you', 'look', 'itself', ...(m === null ? ['model' as const] : []), ...(!IS_WEB && account.backup.state === 'off' ? ['backup' as const] : [])];
      setSteps(all);
      const at = readAt() as Step | null;
      if (first && at && all.includes(at)) setStep(at);
    });
    return () => { live = false; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const order = steps ?? ['you'];
  const at = order.indexOf(step);
  const go = (to: Step) => {
    setStep(to);
    if (first) keepAt(to);
    requestAnimationFrame(() => title.current?.focus());
  };

  const finish = useCallback(async () => {
    setupDone();
    onLeave();
    const el = win.current;
    const room = el?.offsetParent;
    // Asked for in Settings, what is underneath is Settings, and nothing there to grow into.
    if (first && el && room && page.current && window.innerWidth > 900 && !prefersReducedMotion() && el.animate) {
      setLeaving('growing');
      happened('proud', GROW_MS + 900);
      const [r, p] = [room.getBoundingClientRect(), page.current.getBoundingClientRect()];
      await el.animate([{}, { transform: `translate(${p.left - r.left}px, ${p.top - r.top}px) scale(1)`, borderRadius: '0px' }], { duration: GROW_MS, easing: 'cubic-bezier(0.32, 0.72, 0, 1)', fill: 'forwards' }).finished.catch(() => undefined);
      for (const until = performance.now() + HOME_WITHIN_MS; performance.now() < until && !document.querySelector('[data-pnx-app] .pnx-board[data-ready]');) await new Promise((ok) => setTimeout(ok, 60));
      setLeaving('gone');
      await new Promise((ok) => setTimeout(ok, 260));
    }
    onDone();
  }, [first, onLeave, onDone]);
  const on = () => {
    if (step === 'you') agreed.current = true;
    if (at + 1 < order.length) go(order[at + 1]);
    else void finish();
  };

  useEffect(() => {
    if (first) return undefined;
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && !e.defaultPrevented && void finish();
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [first, finish]);

  useEffect(setupIsUp, []);
  // The drop is here already: on Home it would be born a second time, as this one fades.
  useEffect(wokeUp, []);
  // Back to the button it was asked for with.
  useEffect(() => {
    const from = document.activeElement;
    return () => { if (!first && from instanceof HTMLElement) requestAnimationFrame(() => from.focus()); };
  }, [first]);

  const mood: Mood = typing ? 'listening' : homeMood();
  const last = at === order.length - 1;
  const p = getPalette(palette);

  const frame = (heading: string, lead: string, body: ReactNode, next: ReactNode) => (
    <>
      <div className={s.head}>
        <h1 ref={title} tabIndex={-1} className={s.title}>{heading}</h1>
        <Body1 className={s.lead}>{lead}</Body1>
      </div>
      <div key={step} className={mergeClasses('pnx-flow', s.body)}>{body}</div>
      <div className={s.foot}>
        {next}
        <div className={s.under}>
          <Button appearance="subtle" disabled={at <= 0} onClick={() => go(order[at - 1])}>Back</Button>
          <span className={s.dots} role="img" aria-label={`Step ${at + 1} of ${order.length}`}>{order.map((x) => <i key={x} data-on={x === step ? '' : undefined} />)}</span>
        </div>
        <Caption1 className={s.fine}>
          {!last && <><Link as="button" inline onClick={() => void finish()}>{first ? 'Skip the rest' : 'Close'}</Link>. </>}All of this is in Settings too.
        </Caption1>
      </div>
    </>
  );
  const Continue = <Button appearance="primary" size="large" className={s.next} onClick={on}>{last ? 'Open Primnox' : 'Continue'}</Button>;

  return (
    <div className={mergeClasses(s.over, leaving === 'gone' && s.gone)} role="dialog" aria-modal="true" aria-label="Setting up Primnox">
      <FluentTitleBar />
      <div ref={page} className={mergeClasses(s.page, leaving !== 'no' && s.free)}>
        <div className={s.two}>
          <section className={mergeClasses(s.stage, leaving !== 'no' && s.free)} style={{ backgroundColor: p.main }}>
            <SmallHome
              winRef={win} page={page} root={page} called={called} account={own} first={uses} mood={mood}
              shows={step === 'itself' && leaving === 'no' ? { remembered: itself.memory, told: itself.tell, hidden: IS_WEB ? null : itself.mirror } : null}
              model={model && short(model)} modelLit={step === 'model' && leaving === 'no'} copied={step === 'backup' && leaving === 'no'}
            />
          </section>
          <section className={mergeClasses(s.side, leaving !== 'no' && s.out)}>
            {step === 'you' && frame('Hello. What should Primnox call you?', first ? 'This is your Home. It changes as you answer.' : 'Your Home changes as you answer.', <You own={own} agreed={agreed} onTyping={setTyping} onNext={on} />, Continue)}
            {step === 'look' && frame('Choose how it looks', 'Text size, spacing and fonts are in Settings › Appearance.', <Look />, Continue)}
            {step === 'itself' && frame('What it does by itself', 'Nobody has to ask for these. Switch off what you don’t want.', <Itself of={itself} />, Continue)}
            {step === 'model' && frame('What should answer you?', 'Primnox works with the model you choose. You can add more at any time.',
              model ? (
                <div className={s.answers} role="status">
                  <span className={s.rowName}>{short(model)} answers you now</span>
                  <Caption1 className={s.fine}>Change it under the message box, whenever you like.</Caption1>
                </div>
              ) : <ChooseModel list onDone={() => void answering().catch(() => 'Model').then((m) => setModel(m ?? 'Model'))} />,
              model ? Continue : <Button size="large" className={s.next} onClick={on}>Choose later</Button>)}
            {step === 'backup' && frame('Keep a copy', 'If this computer is lost or breaks, your chats go with it.',
              <BackupSetup variant="setup" onClose={() => void finish()} />, null)}
          </section>
        </div>
      </div>
    </div>
  );
}

function You({ own, agreed, onTyping, onNext }: { own: string; agreed: RefObject<boolean>; onTyping: (now: boolean) => void; onNext: () => void }) {
  const s = useStyles();
  const called = useCalled();
  const uses = useDeskFirst();
  const [text, setText] = useState(() => called || firstName(own) || '');
  const [wrong, setWrong] = useState<string | null>(null);
  const kept = useRef(called);
  const said = useRef(text);
  const touched = useRef(false);
  const quiet = useRef(0);
  const keep = () => {
    if (said.current.trim() === kept.current) return;
    kept.current = said.current.trim();
    keepCalled(said.current).then(() => setWrong(null), (e) => setWrong(`Your name wasn’t saved. ${errorText(e, 'Try again.')}`));
  };
  // Left by Continue or by skipping: what was typed is kept either way.
  useEffect(() => () => { window.clearTimeout(quiet.current); if (touched.current || agreed.current) keep(); onTyping(false); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const press = (id: string) => setDeskFirst(uses.includes(id) ? uses.filter((x) => x !== id) : [...uses, id]);
  return (
    <>
      <Field label="Your name" validationMessage={wrong ?? undefined} validationState={wrong ? 'error' : 'none'}>
        <Input
          size="large" value={text} maxLength={NAME_MAX} autoComplete="given-name" autoFocus
          onChange={(_, d) => {
            setText(d.value);
            said.current = d.value;
            touched.current = true;
            showCalled(d.value);
            onTyping(true);
            window.clearTimeout(quiet.current);
            quiet.current = window.setTimeout(() => onTyping(false), 1200);
          }}
          onBlur={() => touched.current && keep()}
          onKeyDown={(e) => e.key === 'Enter' && !isComposing(e) && onNext()}
        />
      </Field>
      <fieldset className={s.group}>
        <legend className={s.legend}>What will you use it for?</legend>
        {USES.filter((u) => !IS_WEB || u.id !== 'code').map((u) => {
          const place = uses.indexOf(u.id);
          return (
            <button key={u.id} type="button" className={mergeClasses(s.use, place >= 0 && s.picked)} aria-pressed={place >= 0} onClick={() => press(u.id)}>
              {u.icon}
              <span className={s.useWords}><span className={s.rowName}>{u.name}</span><span className={s.useLine}>{u.line}</span></span>
              {place >= 0 && <span className={s.place} aria-hidden="true">{place + 1}</span>}
            </button>
          );
        })}
      </fieldset>
    </>
  );
}

function Look() {
  const s = useStyles();
  const { mode, setMode, effectiveMode } = useThemeMode();
  const { backdrop, setBackdrop } = useBackdrop();
  const { palette, setPalette } = usePalette();
  const style = useAppStyle();
  const [wrong, setWrong] = useState<string | null>(null);
  return (
    <>
      <div className={s.group} role="group" aria-label="Light or dark">
        <div className={s.three}>
          {MODES.map((m) => (
            <button key={m.mode} type="button" aria-pressed={mode === m.mode} className={mergeClasses(s.opt, s.mode, mode === m.mode && s.on)} onClick={(e) => setMode(m.mode, pressedAt(e))}>
              {m.icon}{m.label}
            </button>
          ))}
        </div>
      </div>
      <fieldset className={s.group}>
        <legend className={s.legend}>Style</legend>
        <div className={s.three}>
          {APP_STYLES.map((w, i) => (
            <button key={w} type="button" aria-pressed={style === w} className={mergeClasses(s.opt, style === w && s.on)}
              onClick={() => { setWrong(null); pickStyle(w).catch((e) => setWrong(`That wasn’t saved. ${errorText(e, 'Try again.')}`)); }}>
              <span className={s.sample} style={{ backgroundColor: COLOURS[[0, 3, 1][i]] }} aria-hidden="true">
                <StyleContext.Provider value={w}><TileSkin colour={COLOURS[[0, 3, 1][i]]} seed={i * 7 + 3} /></StyleContext.Provider>
                <DeskArt seed={w} drawn={[1, 4, 0][i]} className={s.sampleArt} />
              </span>
              {STYLES[w]}
            </button>
          ))}
        </div>
        {wrong && <Caption1 role="alert" className={s.wrong}>{wrong}</Caption1>}
      </fieldset>
      <fieldset className={s.group}>
        <legend className={s.legend}>Colour</legend>
        <div className={s.colours}>
          {PALETTES.map((c) => (
            <Tooltip key={c.name} content={c.label} relationship="label">
              <button type="button" className={s.colour} aria-pressed={palette === c.name} onClick={(e) => setPalette(c.name, pressedAt(e))}>
                <i style={{ background: `radial-gradient(circle at 35% 30%, ${c.light}, ${c.main} 55%, ${c.deep})` }}>{palette === c.name && <PnxCheck fontSize={16} className="pnx-pop" />}</i>
              </button>
            </Tooltip>
          ))}
        </div>
      </fieldset>
      {/* What the dark theme stands on. Light has only its white. */}
      {effectiveMode === 'dark' && (
        <fieldset className={s.group}>
          <legend className={s.legend}>Background</legend>
          <div className={s.four}>
            {BACKDROPS.map((b) => {
              const t = primnoxTheme(palette, 'dark', b.name);
              return (
                <button key={b.name} type="button" aria-pressed={backdrop === b.name} className={mergeClasses(s.opt, backdrop === b.name && s.on)} onClick={(e) => setBackdrop(b.name, pressedAt(e))}>
                  <span className={s.ground} style={{ backgroundColor: t.colorNeutralBackground3, boxShadow: `inset 0 0 0 1px ${t.colorNeutralStroke1}` }} aria-hidden="true"><i style={{ backgroundColor: t.colorNeutralBackground1 }} /></span>
                  {b.label}
                </button>
              );
            })}
          </div>
        </fieldset>
      )}
    </>
  );
}

/** What Primnox does without being asked, as it is set now. On until it is known otherwise: that is how each one starts. */
function useItself() {
  const [memory, setMemory] = useState(true);
  const [mirror, setMirror] = useState(true);
  const [tell, setTell] = useState(readNotifyWhenReady);
  const [names, setNames] = useState<PartState['status'] | null>(null);
  const [wrong, setWrong] = useState<string | null>(null);
  useEffect(() => {
    api.tunables().then((d) => setMemory(Number(d.tunables.find((t) => t.key === 'memory.paused')?.value ?? 0) !== 1), () => undefined);
    if (IS_WEB) return; // nothing is swapped out there before it is sent
    api.settings().then((r) => setMirror((r.stored?.['privacy.mirror_enabled'] ?? 'on') !== 'off'), () => undefined);
    api.parts().then((all) => setNames(all.mirror.status), () => undefined);
  }, []);
  const change = (show: (v: boolean) => void, keep: (v: boolean) => Promise<unknown>) => (v: boolean) => {
    show(v);
    setWrong(null);
    keep(v).catch((e) => {
      show(!v);
      setWrong(`That wasn’t saved. ${errorText(e, 'Try again.')}`);
    });
  };
  return {
    memory, mirror, tell, names, wrong,
    setMemory: change(setMemory, (v) => api.setTunables({ 'memory.paused': v ? 0 : 1 })),
    setMirror: change(setMirror, async (v) => {
      const r = await api.writeSettings({ 'privacy.mirror_enabled': v ? 'on' : 'off' });
      if (r.rejected?.['privacy.mirror_enabled']) throw new Error(r.rejected['privacy.mirror_enabled']);
    }),
    setTell: (v: boolean) => { setTell(v); setNotifyWhenReady(v); },
  };
}

function Itself({ of }: { of: ReturnType<typeof useItself> }) {
  const s = useStyles();
  const rows = [
    { name: 'Remembers what you tell it', line: 'Say it once: people, plans, how you like things. You can see all of it, and delete any of it, in Memory.', on: of.memory, set: of.setMemory },
    ...(IS_WEB ? [] : [{
      name: 'Hides names from cloud models',
      line: of.names === 'declined'
        ? 'You left out the part that finds names and addresses, so only emails, cards and keys are hidden. Settings › Privacy & Security adds it.'
        : 'Names, addresses, cards and keys are covered before a message leaves this PC, and put back in the answer.',
      on: of.mirror, set: of.setMirror,
    }]),
    { name: 'Tells you when it’s done', line: 'A notification when an answer is ready and you are doing something else.', on: of.tell, set: of.setTell },
  ];
  return (
    <div className={s.rows}>
      {rows.map((r, i) => (
        <div key={r.name} className={s.row}>
          <div className={s.rowWords}>
            <span className={s.rowName} id={`setup-itself-${i}`}>{r.name}</span>
            <Caption1 className={s.fine} id={`setup-itself-${i}-says`}>{r.line}</Caption1>
          </div>
          <Switch checked={r.on} aria-labelledby={`setup-itself-${i}`} aria-describedby={`setup-itself-${i}-says`} onChange={(_, d) => r.set(d.checked)} />
        </div>
      ))}
      {of.wrong && <Caption1 role="alert" className={s.wrong}>{of.wrong}</Caption1>}
    </div>
  );
}
