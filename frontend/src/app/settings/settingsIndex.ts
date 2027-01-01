/* Every setting a person might look for, and the tab it lives on (tracker 4.11,
 * 11.3). Settings render one tab at a time, so their words can't be searched
 * on the page; this list is what the search reads instead.
 *
 * `label` is the heading or row title exactly as the tab shows it: landing on
 * a result scrolls to that text and rings it. tests/settings-search.test.ts
 * checks every label still appears in its tab's source, so renaming a setting
 * without renaming it here fails a test instead of leaving a dead result.
 * `words` are the other things someone might type for it.
 */
import { IS_WEB } from '../../lib/platform';
import type { SettingsTab } from '../views/SettingsView';

export type SettingEntry = { tab: SettingsTab; label: string; words?: string };

export const SETTINGS_INDEX: SettingEntry[] = [
  // Account
  { tab: 'Account', label: 'Primnox account', words: 'sign in sign out login email profile' },
  { tab: 'Account', label: 'AI credits', words: 'beta credit free ask request primnox pays money tokens' },
  { tab: 'Account', label: 'Beta', words: 'beta tester check in replies ai credits how they went' },
  { tab: 'Account', label: 'Signed-in devices', words: 'devices sessions sign out log out logged in phone browser computer everywhere else security' },
  { tab: 'Account', label: 'Chats on the web too', words: 'sync synchronise synchronize same chats memory facts primnox web browser phone cloud upload both places devices passphrase' },
  { tab: 'Account', label: 'Delete account', words: 'remove close erase my data everything gdpr start over' },
  { tab: 'Account', label: 'Remote control', words: 'use this pc from primnox web browser phone away remotely connect' },
  { tab: 'Account', label: 'Your PCs', words: 'remote control use my pc computer desktop laptop code connect' },
  // General
  { tab: 'General', label: 'Your name', words: 'call me nickname greeting who am i' },
  { tab: 'General', label: 'First steps', words: 'introduction intro welcome onboarding setup set up wizard tour start again customise personalise' },
  { tab: 'General', label: 'Service', words: 'backend engine running status port' },
  { tab: 'General', label: 'Current model', words: 'answering with provider' },
  { tab: 'General', label: 'Code sandbox', words: 'python node shell docker sandbox' },
  { tab: 'General', label: 'Memory search models', words: 'download embeddings meaning remember encoder' },
  { tab: 'General', label: 'Python libraries', words: 'pdf word excel chart charts video pandas pillow matplotlib install packages libraries pip' },
  { tab: 'General', label: 'Database', words: 'schema storage' },
  // Appearance
  { tab: 'Appearance', label: 'Appearance', words: 'theme dark mode light mode system' },
  { tab: 'Appearance', label: 'Style', words: 'look aesthetic flat poured drop liquid glossy 3d glass tiles cards theme skin' },
  { tab: 'Appearance', label: 'Colour', words: 'color accent palette' },
  { tab: 'Appearance', label: 'Background', words: 'backdrop black charcoal tinted dark surface day light time evening dusk warm' },
  { tab: 'Appearance', label: 'Density', words: 'compact spacious spacing padding' },
  { tab: 'Appearance', label: 'Text size', words: 'font size bigger larger smaller zoom letters accessibility' },
  { tab: 'Appearance', label: 'Cards', words: 'reply card tile look style calm loud bright neon surprise varied none off pattern palette fonts design' },
  { tab: 'Appearance', label: 'Easier reading', words: 'dyslexia dyslexic font legible letters spacing accessibility' },
  { tab: 'Appearance', label: 'Response font', words: 'serif typeface georgia replies reading' },
  { tab: 'Appearance', label: 'Motion', words: 'reduce motion animation vestibular accessibility' },
  { tab: 'General', label: 'Instructions for every chat', words: 'custom instructions preferences tone style how to answer personal prompt about me' },
  { tab: 'General', label: 'Name chats automatically', words: 'title rename auto name conversation label heading' },
  { tab: 'General', label: 'Your commands', words: 'slash command shortcut prompt template saved snippets reuse' },
  { tab: 'General', label: 'Fix broken pages', words: 'artifact error auto fix repair automatically crash blank' },
  { tab: 'General', label: 'Notifications', words: 'notify alert reply ready finished banner sound' },
  { tab: 'General', label: 'Keep running when closed', words: 'background tray close window quit exit minimize icon clock' },
  { tab: 'General', label: 'Open with Windows', words: 'startup start autostart login sign in boot launch' },
  { tab: 'General', label: 'Calendar reminders', words: 'remind alarm alert event notify before meeting appointment sound pop up' },
  { tab: 'General', label: 'Break reminders', words: 'wellbeing rest time focus screen' },
  { tab: 'General', label: 'Quiet hours', words: 'wellbeing night sleep schedule do not disturb' },
  // Models
  { tab: 'Models', label: 'Your AI subscriptions', words: 'codex chatgpt plus pro antigravity google gemini claude code plan api key subscription sign in' },
  { tab: 'Models', label: 'Your providers', words: 'api key ollama openai anthropic local model add provider profile' },
  { tab: 'Models', label: 'Compare', words: 'capabilities vision tools context' },
  { tab: 'Models', label: 'Routing', words: 'which model fallback route' },
  // Tuning
  { tab: 'Tuning', label: 'Tuning', words: 'context window memory knowledge graph streaming skills limits tunables' },
  // Integrations
  { tab: 'Integrations', label: 'Integrations', words: 'connect github web search key connectors' },
  { tab: 'Integrations', label: 'Let Primnox search and read the web', words: 'web search internet browse' },
  // Tools
  { tab: 'Tools', label: 'Tools', words: 'functions what the model can call' },
  // Privacy & Security
  { tab: 'Privacy & Security', label: 'Privacy Mirror', words: 'scrub redact personal data pii' },
  { tab: 'Privacy & Security', label: 'Detection model', words: 'pii detector' },
  { tab: 'Privacy & Security', label: 'Count incognito replies', words: 'usage numbers statistics telemetry private anonymous' },
  { tab: 'Privacy & Security', label: 'Files that chats make', words: 'pdf word excel powerpoint make files primnox computer amazon aws lambda browser where' },
  { tab: 'Privacy & Security', label: 'Shared chats', words: 'share link public stop sharing revoke send' },
  { tab: 'Privacy & Security', label: 'Export your chats', words: 'export download save backup markdown history data' },
  { tab: 'Privacy & Security', label: 'Encrypted database', words: 'encryption password vault lock your 12 recovery words phrase seed lost' },
  { tab: 'Privacy & Security', label: 'What leaves this device', words: 'cloud data sent online' },
  // Advanced
  { tab: 'Advanced', label: 'Permissions', words: 'approve ask before acting auto approve' },
  { tab: 'Advanced', label: 'Model behaviour', words: 'thinking reasoning' },
  { tab: 'Advanced', label: 'Extended thinking', words: 'reasoning think longer' },
  { tab: 'Advanced', label: 'Keep old versions of regenerated files', words: 'file versions history' },
  { tab: 'Advanced', label: 'Diagnostics', words: 'debug logs trace' },
  { tab: 'Advanced', label: 'Record a trace for every turn', words: 'trace debug' },
  { tab: 'Advanced', label: 'Use the echo provider', words: 'test fake offline' },
  // Benchmark
  { tab: 'Benchmark', label: 'New run', words: 'benchmark evaluate test models' },
  { tab: 'Benchmark', label: 'Past benchmark runs', words: 'results history' },
  // Help, About
  { tab: 'Help', label: 'Help', words: 'guide how to support docs' },
  { tab: 'About', label: 'Check for updates automatically', words: 'update version upgrade auto update' },
  { tab: 'About', label: 'Primnox', words: 'about version credits icons' },
];

/* What the web build leaves out of Settings, so a search there never lands on nothing. */
const DESKTOP_ONLY = new Set([
  'Beta', 'Service', 'Current model', 'Code sandbox', 'Python libraries', 'Memory search models', 'Database', 'Compare', 'Routing',
  'Privacy Mirror', 'Detection model', 'Encrypted database', 'What leaves this device', 'Check for updates automatically', 'Stronger model for hard questions',
  'Remote control', 'Chats on the web too', 'Calendar reminders', 'Your AI subscriptions',
  'Keep running when closed', 'Open with Windows',
]);
/* And what only the web build has: a PC lists the browsers' way in under its own name. */
const WEB_ONLY = new Set(['Your PCs', 'Files that chats make']);
const DESKTOP_TABS = new Set<SettingsTab>(['Integrations', 'Tuning', 'Benchmark', 'Tools', 'Advanced', 'Help']);
export const WEB_SETTINGS = SETTINGS_INDEX.filter((e) => !DESKTOP_ONLY.has(e.label) && !DESKTOP_TABS.has(e.tab));
export const DESKTOP_SETTINGS = SETTINGS_INDEX.filter((e) => !WEB_ONLY.has(e.label));

const norm = (s: string) => s.toLowerCase().replace(/&/g, 'and').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

/** Settings matching every word of the query, best first: a label that starts
 *  with the query, then a label containing it, then the tab's name or the
 *  extra words. An empty query matches nothing (the search is not a menu). */
export function searchSettings(query: string, index = IS_WEB ? WEB_SETTINGS : DESKTOP_SETTINGS, limit = 8): SettingEntry[] {
  const q = norm(query);
  if (!q) return [];
  const parts = q.split(' ');
  const scored: { e: SettingEntry; score: number; i: number }[] = [];
  index.forEach((e, i) => {
    const label = norm(e.label);
    const hay = `${label} ${norm(e.tab)} ${norm(e.words ?? '')}`;
    if (!parts.every((p) => hay.includes(p))) return;
    const score = label.startsWith(q) ? 0 : label.includes(q) ? 1 : parts.every((p) => label.includes(p)) ? 2 : 3;
    scored.push({ e, score, i });
  });
  return scored.sort((a, b) => a.score - b.score || a.i - b.i).slice(0, limit).map((s) => s.e);
}

/** Find the shown text of a setting on the page and ring it (the landed mark
 *  the transcript jumps use). Tabs that load their sections take a moment to
 *  draw them, so it looks again for up to `waitMs` before giving up quietly. */
export function landOnSetting(root: HTMLElement | null, label: string, waitMs = 2000): () => void {
  let stopped = false;
  const started = Date.now();
  const find = (): HTMLElement | null => {
    if (!root) return null;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const want = norm(label);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (norm(n.textContent ?? '') === want) {
        const el = n.parentElement;
        return (el?.closest('section') as HTMLElement | null) ?? el;
      }
    }
    return null;
  };
  const tick = () => {
    if (stopped) return;
    const el = find();
    if (el) {
      const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
      el.scrollIntoView?.({ block: 'center', behavior: still ? 'auto' : 'smooth' });
      el.classList.remove('pnx-landed');
      void el.offsetWidth; // restart the ring if it is landed on twice
      el.classList.add('pnx-landed');
      window.setTimeout(() => el.classList.remove('pnx-landed'), 1600);
      return;
    }
    if (Date.now() - started < waitMs) window.setTimeout(tick, 120);
  };
  window.setTimeout(tick, 0);
  return () => {
    stopped = true;
  };
}
