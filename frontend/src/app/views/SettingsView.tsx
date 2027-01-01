import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Field,
  Select,
  Link,
  SearchBox,
  Tab,
  TabList,
  Text,
  Title1,
  Title2,
  Title3,
  makeStyles,
  mergeClasses,
  tokens,
  Switch,
} from '@fluentui/react-components';
import { DENSITIES, useDensity, type Density } from '../density';
import { TEXT_SCALE, TEXT_SIZES, useTextSize, type TextSize } from '../textSize';
import { EASY_FONTS, readEasyFont, readEasyReading, setEasyFont, setEasyReading, type EasyFont } from '../easyReading';
import { NotificationsSection } from '../settings/NotificationsSection';
import { BackgroundSection } from '../settings/BackgroundSection';
import { InstallSection } from '../../web/InstallSection';
import { CommandsSection } from '../settings/CommandsSection';
import { CardsSection } from '../settings/CardsSection';
import { ColourDrops } from '../settings/ColourDrops';
import { StyleSection } from '../settings/StyleSection';
import { FirstStepsSection } from '../settings/FirstStepsSection';
import { InstructionsSection } from '../settings/InstructionsSection';
import { NamesSection } from '../settings/NamesSection';
import { PagesSection } from '../settings/PagesSection';
import { WellbeingSection } from '../settings/WellbeingSection';
import { LibrariesSection } from '../settings/LibrariesSection';
import { PartRow } from '../settings/PartRow';
import { readReduceMotion, readSerifReplies, setReduceMotion, setSerifReplies } from '../displayPrefs';
import { BACKDROPS, getPalette, GooSpinner, PALETTES, PnxCheck, PnxCheckCircleFilled, PnxChevronDown, PnxChevronRight, PnxDesktop, PnxDismissCircleFilled, PnxMoon, PnxSun, pressedAt, wasMoved, primnoxTheme, ReadyChip, type Backdrop, type ThemeMode, useBackdrop, usePalette, useThemeMode } from '@primnox/ui';
import { Drop } from '../Drop';
import { useDressed } from '../liquid/Painted';
import { API, api, errorText, type SettingsDescription, type ToolSpec } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { IS_WEB } from '../../lib/platform';
import { AccountTab } from '../settings/AccountTab';
import { AdvancedTab } from '../settings/AdvancedTab';
import { BenchmarkTab } from '../settings/BenchmarkTab';
import { CompareSection } from '../settings/CompareSection';
import { HelpTab } from '../settings/HelpTab';
import { useUpdates } from '../updates/UpdateContext';
import { UpdatesSection } from '../updates/UpdatesSection';
import { IntegrationsTab } from '../settings/IntegrationsTab';
import { MissionControl } from '../settings/MissionControl';
import { CliConnectionsSection } from '../settings/CliConnectionsSection';
import { SETS_UP_CREDITS } from '../account/credits';
import { BetaCreditSection } from '../../web/BetaCreditSection';
import { PrivacyTab } from '../settings/PrivacyTab';
import { ProvidersSection } from '../settings/ProvidersSection';
import { modelChanged } from '../../lib/modelLabel';
import { RoutingSection } from '../settings/RoutingSection';
import { TuningTab } from '../settings/TuningTab';
import { Section, useSettingsStyles } from '../settings/shared';
import { landOnSetting, searchSettings, type SettingEntry } from '../settings/settingsIndex';
import { useElementWidth } from '../useWidth';
import { usePageIn } from '../../lib/morph';
import { SkillsSection } from '../settings/SkillsSection';
import { AREA_ORDER, toolInfo, toolRank } from '../settings/toolInfo';
import { isComposing } from '../../lib/keys';

/* Every tab reads or writes something the backend actually has.
 *
 * Billing stays removed: there is no plan or usage meter anywhere in the
 * backend. Integrations came back once there was something real behind them —
 * a "Connected" row nothing connects is privacy theatre.
 */
export const SETTINGS_TABS = ['Account', 'General', 'Appearance', 'Models', 'Tuning', 'Integrations', 'Tools', 'Privacy & Security', 'Advanced', 'Benchmark', 'Help', 'About'] as const;
export type SettingsTab = (typeof SETTINGS_TABS)[number];

/* Nine places in the list, not twelve: the rarely-opened pages sit under the
   one they belong with, behind a small row of tabs at its top. */
const FOLDED: Partial<Record<SettingsTab, SettingsTab>> = { Tuning: 'Advanced', Benchmark: 'Advanced', Help: 'About' };
/* Nothing behind these on the web (web/backend.ts): no tools or skills to list, no
   approvals or traces to set, and the guides ship with the desktop app. Tools read
   "0 of 0" and Advanced saved switches nothing looked at. */
const NOT_ON_WEB = new Set<SettingsTab>(['Integrations', 'Tuning', 'Benchmark', 'Tools', 'Advanced', 'Help']);
const here = (t: SettingsTab) => !IS_WEB || !NOT_ON_WEB.has(t);
const NAV_TABS = SETTINGS_TABS.filter((t) => !FOLDED[t] && here(t));
const GROUPS: Partial<Record<SettingsTab, SettingsTab[]>> = {
  Advanced: (['Advanced', 'Tuning', 'Benchmark'] as SettingsTab[]).filter(here),
  About: (['About', 'Help'] as SettingsTab[]).filter(here),
};

type Health = {
  ok: boolean;
  crs: string;
  model?: { provider: string; model: string; local: boolean; base_url: string };
  sandbox?: string;
  sandbox_warming?: boolean;
  node?: boolean;
};

const TEXT_LABEL: Record<TextSize, string> = { small: 'Small', standard: 'Standard', large: 'Large', larger: 'Larger' };
const DENSITY_LABEL: Record<Density, string> = { compact: 'Compact', comfortable: 'Comfortable', spacious: 'Spacious' };
const DENSITY_GAP: Record<Density, string> = { compact: '3px', comfortable: '6px', spacious: '9px' };

const THEME_OPTIONS: { mode: ThemeMode; label: string; icon: React.ReactElement }[] = [
  { mode: 'system', label: 'System', icon: <PnxDesktop fontSize={28} /> },
  { mode: 'light', label: 'Light', icon: <PnxSun fontSize={28} /> },
  { mode: 'dark', label: 'Dark', icon: <PnxMoon fontSize={28} /> },
];

const DANGER_COLOR: Record<string, 'success' | 'warning' | 'danger' | 'informative'> = {
  low: 'success',
  medium: 'warning',
  high: 'danger',
};

const useStyles = makeStyles({
  /* Helper text under each setting is Caption1 (12px); 13px keeps it readable
     without competing with the labels above it. */
  root: { display: 'flex', height: '100%', '& .fui-Caption1': { fontSize: '13px', lineHeight: '18px' } },
  /* The title starts on the same line as the page's own (both 32px down), and on
     the same edge as the tab names under it. */
  nav: {
    width: '232px',
    flex: 'none',
    boxSizing: 'border-box',
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalM} ${tokens.spacingVerticalM}`,
    borderRight: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  navTitle: { display: 'block', margin: 0, paddingLeft: tokens.spacingHorizontalMNudge },
  tabs: { marginTop: tokens.spacingVerticalM },
  body: { flex: 1, minWidth: 0, overflowY: 'auto' },
  // A reading width, as in Claude's and Linear's settings: an action stays near
  // the words it belongs to instead of at the window's far edge.
  inner: {
    maxWidth: '760px',
    margin: '0 auto',
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXXL}`,
    /* One heading rhythm for every tab: title, its line, then a clear gap. The
       titles sat 2px above their line, with a stray <br> doing the rest. */
    '& > .fui-Title2': { display: 'block', marginBottom: tokens.spacingVerticalXS },
    '& > .fui-Title2 + .fui-Caption1': { marginBottom: tokens.spacingVerticalXXL },
    '& > br': { display: 'none' },
  },
  /* Narrow: the tab list runs across the top and scrolls sideways. Beside a
     220px vertical list the page had ~85px left, one word to a line. */
  rootNarrow: { flexDirection: 'column' },
  navNarrow: {
    width: 'auto',
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS} 0`,
    borderRight: 'none',
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    overflowX: 'auto',
    scrollbarWidth: 'none',
  },
  /* The scrollbar is hidden, so a faded edge says more tabs are that way:
     at 480px the row ended at Integrations with nothing to show it went on. */
  fadeEnd: { maskImage: 'linear-gradient(to right, #000 calc(100% - 40px), transparent)' },
  fadeStart: { maskImage: 'linear-gradient(to left, #000 calc(100% - 40px), transparent)' },
  fadeBoth: { maskImage: 'linear-gradient(to right, transparent, #000 40px, #000 calc(100% - 40px), transparent)' },
  tabsNarrow: { marginTop: 0, flexWrap: 'nowrap', width: 'max-content' },
  innerNarrow: { padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalL}` },
  themeCards: { display: 'flex', gap: tokens.spacingHorizontalM, marginBottom: tokens.spacingVerticalXXXL },
  /* In the corner, not under the label: there it made the chosen card's row
     taller, so every other card had an empty band at its foot. */
  cardCheck: { position: 'absolute', top: '8px', right: '8px', color: tokens.colorBrandForeground1 },
  themeCard: {
    position: 'relative',
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalL,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThick} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
    cursor: 'pointer',
    color: tokens.colorNeutralForeground2,
    ':hover': { border: `${tokens.strokeWidthThick} solid ${tokens.colorNeutralStroke1Hover}` },
  },
  themeCardActive: {
    border: `${tokens.strokeWidthThick} solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorNeutralForeground1,
  },
  /* Equal columns: wrapped cards that grew left the last row wider than the others. At most
     five, so nine colours are 5 and 4, or 3 by 3 on a phone. */
  paletteCards: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(max(96px, 17%), 1fr))', gap: tokens.spacingHorizontalM, marginTop: tokens.spacingVerticalS },
  paletteCard: { minWidth: 0 },
  colourCards: { '@media (max-width: 900px)': { gridTemplateColumns: 'repeat(3, minmax(0, 1fr))' } },
  textCards: { gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', '@media (max-width: 600px)': { gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' } },
  /* Three bars at the density's own spacing, so the card shows the choice. */
  textPreview: { display: 'flex', alignItems: 'center', height: '32px', lineHeight: 1 },
  densityPreview: { display: 'flex', flexDirection: 'column', width: '56px', height: '32px', justifyContent: 'center', transitionProperty: 'gap', transitionDuration: '240ms' },
  /* A small picture of the dark theme on this background: the canvas, the
     sidebar and a card with the accent on it. */
  backdropPreview: {
    display: 'flex',
    gap: '4px',
    width: '64px',
    height: '40px',
    padding: '4px',
    borderRadius: tokens.borderRadiusMedium,
    border: '1px solid',
    boxSizing: 'border-box',
    flexShrink: 0,
    '& > span': { borderRadius: '3px' },
    '& > span:first-child': { width: '14px' },
    '& > span:last-child': { flex: 1, display: 'flex', alignItems: 'flex-end', padding: '3px' },
    '& i': { width: '10px', height: '4px', borderRadius: '2px' },
  },
  densityLine: { height: '4px', borderRadius: '2px', backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 55%, transparent)' },
  /* The palette as the deck's theme dots draw it: light, main and deep in one
     drop, so each one reads as the colour it will turn the app. */
  swatch: {
    width: '32px',
    height: '32px',
    borderRadius: '50%',
    boxShadow: `inset 0 0 0 1px ${tokens.colorNeutralStrokeAlpha}`,
  },
  toolGroup: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, marginTop: tokens.spacingVerticalL },
  toolHead: { fontSize: tokens.fontSizeBase300, color: tokens.colorNeutralForeground2 },
  toolList: {
    display: 'flex',
    flexDirection: 'column',
    borderRadius: tokens.borderRadiusXLarge,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    backgroundColor: tokens.colorNeutralBackground2,
    overflow: 'hidden',
  },
  toolRow: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}`,
    ':not(:first-child)': { borderTop: '1px solid var(--pnx-edge, rgba(255,255,255,.07))' },
  },
  toolName: { color: tokens.colorNeutralForeground4 },
  toolBadges: { display: 'flex', gap: tokens.spacingHorizontalXS, flex: 'none' },
  toolDescription: {
    color: tokens.colorNeutralForeground3,
    display: '-webkit-box',
    WebkitLineClamp: 2,
    WebkitBoxOrient: 'vertical',
    overflow: 'hidden',
  },
  toolbar: { display: 'flex', gap: tokens.spacingHorizontalM, alignItems: 'center', margin: `${tokens.spacingVerticalM} 0` },
  /* About is the one page that is just the brand: the mark draws itself in,
     centred, with the name and version under it. */
  detailsToggle: { alignSelf: 'flex-start', marginTop: tokens.spacingVerticalL, marginLeft: '-8px' },
  subTabs: { marginLeft: '-10px', marginBottom: tokens.spacingVerticalM },
  about: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    alignItems: 'center',
    textAlign: 'center',
    padding: `${tokens.spacingVerticalXXXL} 0`,
  },
  aboutMark: { marginBottom: tokens.spacingVerticalM, color: tokens.colorNeutralForeground1 },
  credit: { color: tokens.colorNeutralForeground3, marginTop: tokens.spacingVerticalL },
  find: { position: 'relative', marginTop: tokens.spacingVerticalM, marginBottom: tokens.spacingVerticalXS },
  findNarrow: { margin: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalL} 0`, flex: 'none' },
  findBox: { width: '100%', maxWidth: '100%' },
  /* Floats over the tab list rather than pushing it down, so the list
     doesn't jump while you type; lifted in the palette's tint. */
  findList: {
    position: 'absolute',
    zIndex: 3,
    top: 'calc(100% + 4px)',
    left: 0,
    minWidth: '100%',
    width: 'max-content',
    maxWidth: '320px',
    display: 'flex',
    flexDirection: 'column',
    padding: '4px',
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground1,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
    boxShadow: `${tokens.shadow16}, 0 0 0 1px color-mix(in srgb, var(--pnx-main, #8e95e1) 22%, transparent)`,
  },
  findRow: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'flex-start !important', // touch.css centres every listbox row
    justifyContent: 'center',
    gap: '1px',
    padding: '6px 10px',
    borderRadius: tokens.borderRadiusMedium,
    textAlign: 'left',
    backgroundColor: 'transparent',
    border: 'none',
    cursor: 'pointer',
    color: tokens.colorNeutralForeground1,
  },
  findRowActive: { backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 16%, transparent)' },
  findTab: { color: tokens.colorNeutralForeground3 },
  findNone: { color: tokens.colorNeutralForeground3, padding: '6px 10px' },
  updates: { alignSelf: 'stretch', marginTop: tokens.spacingVerticalXL },
});

/** Darker than the middle: what was done to it is then "lighter". */
const hexIsDark = (hex: string) => [1, 3, 5].reduce((n, i, k) => n + parseInt(hex.slice(i, i + 2), 16) * [0.3, 0.59, 0.11][k], 0) < 150;

export function SettingsView({
  initialTab = 'General',
  landOn = null,
}: {
  initialTab?: SettingsTab;
  /** A setting picked in search: open its tab and ring it (tracker 4.11). */
  landOn?: { tab: SettingsTab; label: string; n: number } | null;
}) {
  const styles = useStyles();
  const s = useSettingsStyles();
  const { currentVersion } = useUpdates();
  const [tab, setTab] = useState<SettingsTab>(initialTab);
  const { mode, setMode, effectiveMode } = useThemeMode();
  const { palette, setPalette, own, setOwn } = usePalette();
  const picking = useRef(0);
  // Dragged through many: one a frame is all that can be seen.
  const pickOwn = (hex: string) => {
    cancelAnimationFrame(picking.current);
    picking.current = requestAnimationFrame(() => setOwn(hex));
  };
  const dressed = useDressed();
  const { backdrop, setBackdrop } = useBackdrop();
  const [density, setDensity] = useDensity();
  const [textSize, setTextSize] = useTextSize();
  const [easyReading, setEasyReadingShown] = useState(readEasyReading);
  const [easyFont, setEasyFontShown] = useState<EasyFont>(readEasyFont);
  const [serifReplies, setSerifRepliesShown] = useState(readSerifReplies);
  const [reduceMotion, setReduceMotionShown] = useState(readReduceMotion);
  const rootRef = useRef<HTMLDivElement>(null);
  const narrow = useElementWidth(rootRef) < 720;
  const navRef = useRef<HTMLDivElement>(null);
  const [more, setMore] = useState({ before: false, after: false });
  const measureMore = useCallback(() => {
    const el = navRef.current;
    if (!el) return;
    // Past the first tab's own edge, not only its margin: 8px along, nothing was hidden and Account was smudged.
    const before = el.scrollLeft > (el.querySelector<HTMLElement>('[data-tab]')?.offsetLeft ?? 0) + 1;
    const after = el.scrollLeft + el.clientWidth < el.scrollWidth - 1;
    setMore((m) => (m.before === before && m.after === after ? m : { before, after }));
  }, []);
  useEffect(() => {
    if (!narrow) return;
    measureMore();
    window.addEventListener('resize', measureMore);
    return () => window.removeEventListener('resize', measureMore);
  }, [narrow, measureMore]);
  // The chosen tab scrolls into view, so one opened from elsewhere (Models
  // from the composer) is not left off the edge.
  useEffect(() => {
    if (!narrow) return;
    const nav = navRef.current;
    // By value: Fluent moves aria-selected a render after the state changes.
    const chosen = nav?.querySelector<HTMLElement>(`[data-tab="${FOLDED[tab] ?? tab}"]`);
    if (!nav || !chosen) return;
    // Scrolled by hand: scrollIntoView left it at the edge here, under the fade.
    const left = chosen.offsetLeft - (nav.clientWidth - chosen.offsetWidth) / 2;
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    nav.scrollTo?.({ left: Math.max(0, left), behavior: still ? 'auto' : 'smooth' });
  }, [narrow, tab]);

  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [described, setDescribed] = useState<SettingsDescription | null>(null);
  const [tools, setTools] = useState<ToolSpec[] | null>(null);
  const [toolsUnread, setToolsUnread] = useState<string | null>(null);
  const [toolQuery, setToolQuery] = useState('');
  const [modelDetails, setModelDetails] = useState(false);
  /* Bumped when a model change in one section could make another stale — the
     route map, the compare table and the profile list all read the same
     providers and only ever need to know "go and look again". */
  const [modelsVersion, setModelsVersion] = useState(0);

  useEffect(() => setTab(initialTab), [initialTab]);

  /* Find a setting (tracker 11.3): every tab's settings, from one box. */
  const bodyRef = useRef<HTMLDivElement>(null);
  const [find, setFind] = useState('');
  const [findActive, setFindActive] = useState(0);
  const found = useMemo(() => searchSettings(find), [find]);
  useEffect(() => setFindActive(0), [find]);
  const [landing, setLanding] = useState<{ label: string; n: number } | null>(null);
  const goTo = (e: SettingEntry) => {
    setTab(e.tab);
    setLanding((l) => ({ label: e.label, n: (l?.n ?? 0) + 1 }));
    setFind('');
  };
  useEffect(() => {
    if (!landOn) return;
    setTab(landOn.tab);
    setLanding((l) => ({ label: landOn.label, n: (l?.n ?? 0) + 1 }));
  }, [landOn]);
  const loadTools = () => {
    api
      .tools()
      .then((d) => { setTools([...(d.tools ?? [])].sort((a, b) => a.name.localeCompare(b.name))); setToolsUnread(null); })
      .catch((e) => setToolsUnread(errorText(e)));
  };
  // After the tab has drawn (it is keyed, so this runs once it is in place).
  useEffect(() => {
    if (!landing) return;
    return landOnSetting(bodyRef.current, landing.label);
  }, [landing]);

  useEffect(() => {
    if ((tab === 'General' || tab === 'About') && !health) {
      api
        .health()
        .then((h) => {
          setHealth(h);
          setHealthError(false);
        })
        .catch(() => setHealthError(true));
      api.describeSettings().then(setDescribed).catch(() => setDescribed(null));
    }
    if (tab === 'Tools' && tools === null) loadTools();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  const shownTools = useMemo(() => {
    const q = toolQuery.trim().toLowerCase();
    return (tools ?? []).filter((t) => {
      if (!q) return true;
      const i = toolInfo(t.name, t.description, t.group);
      return [t.name, t.description, i.label, i.about, i.area].some((x) => x.toLowerCase().includes(q));
    });
  }, [tools, toolQuery]);
  const toolGroups = useMemo(() => {
    const by = new Map<string, typeof shownTools>();
    for (const t of shownTools) {
      const a = toolInfo(t.name, t.description, t.group).area;
      by.set(a, [...(by.get(a) ?? []), t]);
    }
    return AREA_ORDER.filter((a) => by.has(a)).map(
      (a) => [a, [...by.get(a)!].sort((x, y) => toolRank(x.name) - toolRank(y.name) || x.name.localeCompare(y.name))] as const,
    );
  }, [shownTools]);

  const bump = () => {
    setModelsVersion((v) => v + 1);
    modelChanged();             // the menu under the message is still there behind this
  };
  const pageIn = usePageIn(tab);

  const findUI = (
    <div className={mergeClasses(styles.find, narrow && styles.findNarrow)}>
      <SearchBox
        size="medium"
        value={find}
        onChange={(_, d) => setFind(d.value)}
        onKeyDown={(e) => {
          if (!found.length) return;
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
            e.preventDefault();
            const step = e.key === 'ArrowDown' ? 1 : -1;
            setFindActive((i) => (i + step + found.length) % found.length);
          } else if (e.key === 'Enter' && !isComposing(e)) {
            e.preventDefault();
            goTo(found[Math.min(findActive, found.length - 1)]);
          }
        }}
        placeholder="Find a setting"
        aria-label="Find a setting"
        className={styles.findBox}
      />
      {find.trim() && (
        <div className={mergeClasses('pnx-flow', styles.findList)} role="listbox" aria-label="Settings found">
          {found.length === 0 && <Caption1 className={styles.findNone}>No setting matches “{find.trim()}”.</Caption1>}
          {found.map((e, i) => (
            <button
              key={`${e.tab}:${e.label}`}
              type="button"
              role="option"
              aria-selected={i === findActive}
              className={mergeClasses(styles.findRow, i === findActive && styles.findRowActive)}
              onMouseEnter={() => setFindActive(i)}
              onClick={() => goTo(e)}
            >
              <Text size={300}>{e.label}</Text>
              {e.label !== e.tab && <Caption1 className={styles.findTab}>{e.tab}</Caption1>}
            </button>
          ))}
        </div>
      )}
    </div>
  );

  return (
    <div ref={rootRef} className={mergeClasses(styles.root, narrow && styles.rootNarrow)}>
      {/* Narrow, the tabs scroll sideways; the box gets its own row so it
          is never scrolled away or its results clipped. */}
      {narrow && findUI}
      <div
        ref={navRef}
        onScroll={narrow ? measureMore : undefined}
        className={mergeClasses(
          styles.nav,
          narrow && styles.navNarrow,
          narrow && (more.before && more.after ? styles.fadeBoth : more.after ? styles.fadeEnd : more.before ? styles.fadeStart : undefined),
        )}
      >
        {!narrow && <Title3 as="h1" className={styles.navTitle}>Settings</Title3>}
        {!narrow && findUI}
        <TabList
          vertical={!narrow}
          size={narrow ? 'small' : 'medium'}
          selectedValue={FOLDED[tab] ?? tab}
          onTabSelect={(_, data) => setTab(data.value as SettingsTab)}
          className={mergeClasses(styles.tabs, narrow && styles.tabsNarrow)}
        >
          {NAV_TABS.map((t) => (
            <Tab key={t} value={t} data-tab={t}>
              {t}
            </Tab>
          ))}
        </TabList>
      </div>

      <div ref={bodyRef} className={styles.body}>
        {/* Each tab arrives with the screen lift, keyed so a switch replays it. */}
        <div key={tab} className={mergeClasses(pageIn, 'pnx-settings', styles.inner, narrow && styles.innerNarrow)}>
          {(GROUPS[FOLDED[tab] ?? tab]?.length ?? 0) > 1 && (
            <TabList size="small" selectedValue={tab} onTabSelect={(_, d) => setTab(d.value as SettingsTab)} className={styles.subTabs}>
              {GROUPS[FOLDED[tab] ?? tab]!.map((t) => (
                <Tab key={t} value={t}>
                  {t}
                </Tab>
              ))}
            </TabList>
          )}
          {tab === 'Account' && <AccountTab />}
          {tab === 'General' && (
            <>
              <Title2>General</Title2>
              <Caption1 className={s.lead}>
                {IS_WEB ? 'Your instructions, commands and notifications.' : 'Your instructions, and the Primnox service running on this device.'}
              </Caption1>
              <br />
              <FirstStepsSection />
              <InstructionsSection />
              <CommandsSection />
              <NamesSection />
              <PagesSection />
              <NotificationsSection />
              <BackgroundSection />
              <WellbeingSection />
              {/* The service, its model and its database are this computer's: on the
                  web the address was a made-up one and "Current model" was blank. */}
              {!IS_WEB && (
              <>
              <div className={s.row}>
                <div className={s.rowText}>
                  <Text weight="semibold">Service</Text>
                  <Caption1 className={s.sub}>{API}</Caption1>
                </div>
                {health ? (
                  <span className={mergeClasses(s.status, s.ok)}>
                    <PnxCheckCircleFilled fontSize={14} /> Running · {health.crs}
                  </span>
                ) : healthError ? (
                  <span className={mergeClasses(s.status, s.bad)}>
                    <PnxDismissCircleFilled fontSize={14} /> Not reachable
                  </span>
                ) : (
                  <GooSpinner size="tiny" />
                )}
              </div>
              {health?.model && (
                <div className={s.row}>
                  <div className={s.rowText}>
                    <Text weight="semibold">Current model</Text>
                    <Caption1 className={s.sub}>{health.model.base_url}</Caption1>
                  </div>
                  <Text className={s.mono}>
                    {health.model.model}
                    {health.model.local ? ' · on this device' : ''}
                  </Text>
                </div>
              )}
              {(health?.sandbox || health?.sandbox_warming) && (
                <div className={s.row}>
                  <div className={s.rowText}>
                    <Text weight="semibold">Code sandbox</Text>
                    <Caption1 className={s.sub}>Where Python, Node and shell tools run.</Caption1>
                  </div>
                  <Text className={s.mono}>
                    {health.sandbox_warming ? <ReadyChip kind="sandbox" label="Preparing the sandbox…" /> : health.sandbox}
                    {health.node === false ? ' · Node unavailable' : ''}
                  </Text>
                </div>
              )}
              {health?.sandbox && <LibrariesSection />}
              {!IS_WEB && <PartRow part="memory" />}
              {/* Only with the status in hand: a reply without it (an older or
                  restarting backend) blanked the whole app here. */}
              {described?.status && (
                <>
                  <div className={s.row}>
                    <div className={s.rowText}>
                      <Text weight="semibold">Database</Text>
                      <Caption1 className={s.sub}>Conversations, memory and file records.</Caption1>
                    </div>
                    <Text className={s.mono}>
                      {described.status.database} · schema v{described.status.schema_version}
                    </Text>
                  </div>
                </>
              )}
              <br />
              </>
              )}
            </>
          )}

          {tab === 'Appearance' && (
            <>
              <Title2>Appearance</Title2>
              <Caption1 className={s.lead}>Choose how Primnox looks. System follows your OS setting.</Caption1>
              <div className={styles.themeCards}>
                {THEME_OPTIONS.map((opt) => (
                  <button
                    key={opt.mode}
                    type="button"
                    className={mergeClasses('pnx-sheen', styles.themeCard, mode === opt.mode && styles.themeCardActive)}
                    onClick={(e) => setMode(opt.mode, pressedAt(e))}
                    aria-pressed={mode === opt.mode}
                  >
                    {opt.icon}
                    <Text weight="semibold">{opt.label}</Text>
                    {mode === opt.mode && <PnxCheck fontSize={16} className={mergeClasses('pnx-pop', styles.cardCheck)} />}
                  </button>
                ))}
              </div>
              <StyleSection />
              {/* A section like every other tab's: the page-title size this heading
                  had made Colour read as a second page inside Appearance. */}
              <Section
                title="Colour"
                lead="The accent colour, in the light and dark themes."
              >
              {dressed ? <ColourDrops onOwn={pickOwn} /> : (
              <div className={mergeClasses(styles.paletteCards, styles.colourCards)}>
                {PALETTES.map((p) => (
                  <button
                    key={p.name}
                    type="button"
                    className={mergeClasses('pnx-sheen', styles.themeCard, styles.paletteCard, palette === p.name && styles.themeCardActive)}
                    onClick={(e) => setPalette(p.name, pressedAt(e))}
                    aria-pressed={palette === p.name}
                  >
                    <span
                      aria-hidden="true"
                      className={styles.swatch}
                      style={{ background: `radial-gradient(circle at 35% 30%, ${p.light}, ${p.main} 55%, ${p.deep})` }}
                    />
                    <Text weight="semibold">{p.label}</Text>
                    {palette === p.name && <PnxCheck fontSize={16} className={mergeClasses('pnx-pop', styles.cardCheck)} />}
                  </button>
                ))}
                {/* The tenth is any colour. The system's own picker, laid over the card. */}
                <label className={mergeClasses('pnx-sheen', 'pnx-own-colour', styles.themeCard, styles.paletteCard, palette === 'own' && styles.themeCardActive)}>
                  <span aria-hidden="true" className={styles.swatch} style={{ background: palette === 'own' ? own : 'conic-gradient(from 90deg, #e07faf, #e0a85c, #6cc183, #3fb8ae, #5ea2eb, #b08af0, #e07faf)' }} />
                  <Text weight="semibold">Your own</Text>
                  <input
                    type="color"
                    aria-label="Your own colour"
                    value={own.toLowerCase()}
                    // Chosen before: a press goes back to it, and the picker opens to change it.
                    onClick={() => palette !== 'own' && setPalette('own')}
                    onChange={(e) => pickOwn(e.target.value)}
                  />
                  {palette === 'own' && <PnxCheck fontSize={16} className={mergeClasses('pnx-pop', styles.cardCheck)} />}
                </label>
              </div>
              )}
              {palette === 'own' && wasMoved(own) && (
                <Caption1 className={s.sub} role="status">Made slightly {hexIsDark(own) ? 'lighter' : 'softer'} than you picked, so text in it can be read.</Caption1>
              )}
              </Section>
              <Section
                title="Background"
                lead={
                  effectiveMode === 'light'
                    ? 'The background of the dark theme. Switch to Dark to see it.'
                    : 'The background of the dark theme. Tinted adds a little of the accent colour. Time of day is black at night, cool in the morning and warm in the evening.'
                }
              >
                <div className={styles.paletteCards} role="radiogroup" aria-label="Background">
                  {BACKDROPS.map((b) => {
                    const t = primnoxTheme(palette, 'dark', b.name as Backdrop);
                    return (
                      <button
                        key={b.name}
                        type="button"
                        role="radio"
                        aria-checked={backdrop === b.name}
                        className={mergeClasses('pnx-sheen', styles.themeCard, styles.paletteCard, backdrop === b.name && styles.themeCardActive)}
                        onClick={(e) => setBackdrop(b.name, pressedAt(e))}
                      >
                        <span
                          aria-hidden="true"
                          className={styles.backdropPreview}
                          style={{ backgroundColor: t.colorNeutralBackground3, borderColor: t.colorNeutralStroke1 }}
                        >
                          <span style={{ backgroundColor: t.colorNeutralBackground2 }} />
                          <span style={{ backgroundColor: t.colorNeutralBackground1 }}>
                            <i style={{ backgroundColor: getPalette(palette).main }} />
                          </span>
                        </span>
                        <Text weight="semibold">{b.label}</Text>
                        {backdrop === b.name && <PnxCheck fontSize={16} className={mergeClasses('pnx-pop', styles.cardCheck)} />}
                      </button>
                    );
                  })}
                </div>
              </Section>
              <Section
                title="Density"
                lead="The space between items. Text stays the same size."
              >
                <div className={styles.paletteCards} role="radiogroup" aria-label="Density">
                  {DENSITIES.map((d) => (
                    <button
                      key={d}
                      type="button"
                      role="radio"
                      aria-checked={density === d}
                      className={mergeClasses('pnx-sheen', styles.themeCard, styles.paletteCard, density === d && styles.themeCardActive)}
                      onClick={() => setDensity(d)}
                    >
                      <span aria-hidden="true" className={styles.densityPreview} style={{ gap: DENSITY_GAP[d] }}>
                        {[0, 1, 2].map((i) => (
                          <span key={i} className={styles.densityLine} style={{ width: `${88 - i * 18}%` }} />
                        ))}
                      </span>
                      <Text weight="semibold">{DENSITY_LABEL[d]}</Text>
                      {density === d && <PnxCheck fontSize={16} className={mergeClasses('pnx-pop', styles.cardCheck)} />}
                    </button>
                  ))}
                </div>
              </Section>
              <Section title="Text size" lead="The size of text in chats. Buttons and menus stay the same.">
                <div className={mergeClasses(styles.paletteCards, styles.textCards)} role="radiogroup" aria-label="Text size">
                  {TEXT_SIZES.map((size) => (
                    <button
                      key={size}
                      type="button"
                      role="radio"
                      aria-checked={textSize === size}
                      className={mergeClasses('pnx-sheen', styles.themeCard, styles.paletteCard, textSize === size && styles.themeCardActive)}
                      onClick={() => setTextSize(size)}
                    >
                      <span aria-hidden="true" className={styles.textPreview} style={{ fontSize: `${Math.round(22 * TEXT_SCALE[size])}px` }}>Aa</span>
                      <Text weight="semibold">{TEXT_LABEL[size]}</Text>
                      {textSize === size && <PnxCheck fontSize={16} className={mergeClasses('pnx-pop', styles.cardCheck)} />}
                    </button>
                  ))}
                </div>
              </Section>
              <CardsSection />
              <Section
                title="Easier reading"
                lead="A wider font with more space between letters and words."
                control={<Switch
                  checked={easyReading}
                  aria-label="Use the easy-to-read font"
                  onChange={(_, d) => {
                    setEasyReading(d.checked);
                    setEasyReadingShown(d.checked);
                  }}
                />}
              >
                {easyReading && (
                  <Field label="Typeface" hint="Downloaded once, when you choose it">
                    <Select
                      value={easyFont}
                      onChange={(_, d) => {
                        setEasyFontShown(d.value as EasyFont);
                        setEasyFont(d.value as EasyFont);
                      }}
                    >
                      {EASY_FONTS.map((f) => (
                        <option key={f.id} value={f.id}>{f.label}</option>
                      ))}
                    </Select>
                  </Field>
                )}
              </Section>
              <Section
                title="Response font"
                lead="Set replies in a serif typeface. Code stays in its own font."
                control={<Switch
                  checked={serifReplies}
                  aria-label="Use a serif font for replies"
                  onChange={(_, d) => {
                    setSerifReplies(d.checked);
                    setSerifRepliesShown(d.checked);
                  }}
                />}
              />
              <Section title="Motion" lead="Primnox already follows your system's reduce-motion setting. This turns it on here too."
                control={<Switch
                  checked={reduceMotion}
                  aria-label="Reduce motion"
                  onChange={(_, d) => {
                    setReduceMotion(d.checked);
                    setReduceMotionShown(d.checked);
                  }}
                />}
              />
            </>
          )}

          {tab === 'Models' && (
            <>
              <Title2>Models</Title2>
              <Caption1 className={s.lead}>
                Which model answers, whether each one works, and where a turn goes when one doesn't. Changes apply to every
                conversation.
              </Caption1>
              <br />
              {/* What you set up comes first. The measured numbers (Mission
                  control) are a look under the hood: there on request, not
                  the first thing on the page. */}
              {/* Subscriptions and routing run on this machine: the web
                  build has only the providers you add yourself. */}
              {/* First, as it needs neither a key nor a plan. It was in Account alone, where nobody choosing a
                  model looks: no PC had ever used them (2026-12-28). */}
              {SETS_UP_CREDITS && <BetaCreditSection onUsed={bump} />}
              {!IS_WEB && <CliConnectionsSection refreshKey={modelsVersion} />}
              <ProvidersSection refreshKey={modelsVersion} onChanged={bump} />
              {!IS_WEB && <RoutingSection refreshKey={modelsVersion} />}
              {!IS_WEB && <CompareSection refreshKey={modelsVersion} />}
              {!IS_WEB && <Button
                appearance="subtle"
                icon={modelDetails ? <PnxChevronDown /> : <PnxChevronRight />}
                aria-expanded={modelDetails}
                onClick={() => setModelDetails((v) => !v)}
                className={styles.detailsToggle}
              >
                {modelDetails ? 'Hide details' : 'Details'}
              </Button>}
              {modelDetails && <MissionControl refreshKey={modelsVersion} onMeasured={bump} />}
            </>
          )}

          {tab === 'Tuning' && <TuningTab />}
          {tab === 'Integrations' && <IntegrationsTab />}

          {tab === 'Tools' && (
            <>
              <Title2>Tools</Title2>
              <Caption1 className={s.lead}>Everything the model can call on this device, and how much each one can change.</Caption1>
              <SkillsSection />
              <div className={styles.toolbar}>
                <SearchBox input={{ 'aria-label': 'Search tools' }} placeholder="Search tools" value={toolQuery} onChange={(_, d) => setToolQuery(d.value)} />
                {tools && (
                  <Caption1 className={s.sub}>
                    {shownTools.length} of {tools.length}
                  </Caption1>
                )}
              </div>
              {toolsUnread && <CouldntLoad what="the tools" error={toolsUnread} retry={loadTools} />}
              {tools === null && !toolsUnread && <GooSpinner size="small" />}
              {tools && shownTools.length === 0 && <Caption1 className={s.sub}>No tool matches “{toolQuery.trim()}”.</Caption1>}
              <div className="pnx-stagger">
                {toolGroups.map(([area, list]) => (
                  <section key={area} className={styles.toolGroup} aria-label={area}>
                    <Text weight="semibold" className={styles.toolHead}>
                      {area}
                    </Text>
                    <div className={styles.toolList}>
                      {list.map((t) => {
                        const info = toolInfo(t.name, t.description, t.group);
                        const risk = t.risk ?? t.danger;
                        return (
                          <div key={t.name} className={styles.toolRow} title={t.description}>
                            <div className={s.cardMain}>
                              <div className={s.titleLine}>
                                <Text weight="semibold">{info.label}</Text>
                                <Caption1 className={mergeClasses(s.mono, styles.toolName)}>{t.name}</Caption1>
                              </div>
                              <Caption1 className={styles.toolDescription}>{info.about}</Caption1>
                              {t.risk_note && <Caption1 className={styles.toolDescription}>{t.risk_note}</Caption1>}
                            </div>
                            <span className={styles.toolBadges}>
                              {t.group && t.group !== 'builtin' && !t.available && (
                                <Badge appearance="tint" size="small" color="informative">
                                  Not connected
                                </Badge>
                              )}
                              {risk && risk !== 'low' && (
                                <Badge appearance="outline" size="small" color={DANGER_COLOR[risk] ?? 'informative'}>
                                  {risk.charAt(0).toUpperCase() + risk.slice(1)} risk
                                </Badge>
                              )}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </section>
                ))}
              </div>
            </>
          )}

          {tab === 'Privacy & Security' && <PrivacyTab />}
          {tab === 'Advanced' && <AdvancedTab />}
          {tab === 'Benchmark' && <BenchmarkTab />}
          {tab === 'Help' && <HelpTab />}

          {tab === 'About' && (
            <div className={styles.about}>
              <div className={styles.aboutMark}>
                <Drop />
              </div>
              <Title1>Primnox</Title1>
              <Caption1 className={s.sub}>
                {IS_WEB ? (
                  'Primnox Web, in beta'
                ) : (
                  <>
                    Version {currentVersion ?? '2.0.0-alpha'}{health ? ` · ${health.crs}` : ''}
                    {described ? ` · schema v${described.status.schema_version}` : ''}
                  </>
                )}
              </Caption1>
              {/* Required by Icons8's free tier for the vendored service icons:
                  see public/integrations/README.md. */}
              <Text size={200} className={styles.credit}>
                Icons by{' '}
                <Link href="https://icons8.com" target="_blank" rel="noreferrer">
                  Icons8
                </Link>
              </Text>
              <div className={styles.updates}>
                <UpdatesSection />
              </div>
            </div>
          )}
          {tab === 'About' && IS_WEB && <InstallSection />}
        </div>
      </div>
    </div>
  );
}
