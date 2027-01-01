import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SETTINGS_INDEX, WEB_SETTINGS, landOnSetting, searchSettings } from '../src/app/settings/settingsIndex';
import { SETTINGS_TABS } from '../src/app/views/SettingsView';

/* Tracker 4.11 / 11.3: settings found from Ctrl+K and from Settings' own box. */

// Where each tab's words are written.
const FILES: Record<string, string[]> = {
  Account: ['settings/AccountTab.tsx', 'settings/RemoteControlSection.tsx', 'settings/WebSyncSection.tsx', 'settings/DevicesSection.tsx', '../web/remote/YourPcsSection.tsx', '../web/BetaCreditSection.tsx', '../web/DeleteAccountSection.tsx'],
  General: ['views/SettingsView.tsx', 'settings/WellbeingSection.tsx', 'settings/NotificationsSection.tsx', 'settings/BackgroundSection.tsx', 'settings/NamesSection.tsx', 'settings/PagesSection.tsx', 'settings/InstructionsSection.tsx', 'settings/FirstStepsSection.tsx', 'settings/CommandsSection.tsx', 'settings/LibrariesSection.tsx', 'settings/PartRow.tsx'],
  Appearance: ['views/SettingsView.tsx', 'settings/CardsSection.tsx', 'settings/StyleSection.tsx'],
  Models: ['settings/CliConnectionsSection.tsx', 'settings/ProvidersSection.tsx', 'settings/CompareSection.tsx', 'settings/RoutingSection.tsx'],
  Tuning: ['settings/TuningTab.tsx'],
  Integrations: ['settings/IntegrationsTab.tsx'],
  Tools: ['views/SettingsView.tsx'],
  'Privacy & Security': ['settings/PrivacyTab.tsx', 'settings/SharedChatsSection.tsx', '../web/WhereFiles.tsx', 'settings/PartRow.tsx', 'settings/RoutingSection.tsx'],
  Advanced: ['settings/AdvancedTab.tsx'],
  Benchmark: ['settings/BenchmarkTab.tsx'],
  Help: ['settings/HelpTab.tsx'],
  About: ['views/SettingsView.tsx', 'updates/UpdatesSection.tsx'],
};
const src = (f: string) => readFileSync(resolve(__dirname, '../src/app', f), 'utf8');

describe('the settings index', () => {
  it('every label is still written in its tab, so no result lands on nothing', () => {
    const missing = SETTINGS_INDEX.filter((e) => !FILES[e.tab].some((f) => src(f).includes(e.label)));
    expect(missing).toEqual([]);
  });
  it('every tab has at least one entry and no entry names a tab that does not exist', () => {
    for (const t of SETTINGS_TABS) expect(SETTINGS_INDEX.some((e) => e.tab === t)).toBe(true);
    for (const e of SETTINGS_INDEX) expect(SETTINGS_TABS).toContain(e.tab);
  });
  it('the web offers nothing that needs a PC’s own Python', () => {
    expect(searchSettings('subscriptions', WEB_SETTINGS)).toEqual([]);   // Codex, Antigravity and Claude Code run on a PC
    expect(searchSettings('python', WEB_SETTINGS)).toEqual([]);     // the rest: qa/web UI-004, in the app itself
  });
  it('no two entries are the same setting', () => {
    const keys = SETTINGS_INDEX.map((e) => `${e.tab}:${e.label}`);
    expect(new Set(keys).size).toBe(keys.length);
  });
});

describe('searchSettings', () => {
  const labels = (q: string) => searchSettings(q).map((e) => e.label);
  it('finds by label, case and extra spaces ignored', () => {
    expect(labels('  DENSITY ')).toContain('Density');
  });
  it('finds by the other words people type', () => {
    expect(labels('dark mode')[0]).toBe('Appearance');
    expect(labels('api key')).toContain('Your providers');
    expect(labels('color')).toContain('Colour');
  });
  it('every word must match, in any order', () => {
    expect(labels('words recovery')).toEqual(['Encrypted database']);
    expect(labels('words zebra')).toEqual([]);
  });
  it('a label that starts with the query comes before one that only mentions it', () => {
    const r = labels('database');
    expect(r[0]).toBe('Database');
    expect(r).toContain('Encrypted database');
  });
  it('& and "and" are the same', () => {
    expect(searchSettings('privacy and security').length).toBeGreaterThan(0);
    expect(searchSettings('privacy & security').length).toBeGreaterThan(0);
  });
  it('empty, spaces or only punctuation finds nothing rather than everything', () => {
    expect(searchSettings('')).toEqual([]);
    expect(searchSettings('   ')).toEqual([]);
    expect(searchSettings('?!')).toEqual([]);
  });
  it('keeps to the limit', () => {
    expect(searchSettings('e', undefined, 3)).toHaveLength(3);
  });
  it('regex characters are just text', () => {
    expect(() => searchSettings('(.*[')).not.toThrow();
  });
});

describe('landOnSetting', () => {
  afterEach(() => {
    vi.useRealTimers();
    document.body.innerHTML = '';
  });
  it('rings the section holding the label', () => {
    vi.useFakeTimers();
    document.body.innerHTML = '<div id="r"><section id="s"><h3>Density</h3></section></div>';
    landOnSetting(document.getElementById('r'), 'Density');
    vi.advanceTimersByTime(1);
    expect(document.getElementById('s')!.classList.contains('pnx-landed')).toBe(true);
    vi.advanceTimersByTime(1700);
    expect(document.getElementById('s')!.classList.contains('pnx-landed')).toBe(false);
  });
  it('waits for a tab that draws its sections late', () => {
    vi.useFakeTimers();
    document.body.innerHTML = '<div id="r"></div>';
    landOnSetting(document.getElementById('r'), 'Routing');
    vi.advanceTimersByTime(500);
    document.getElementById('r')!.innerHTML = '<section id="s"><span>Routing</span></section>';
    vi.advanceTimersByTime(200);
    expect(document.getElementById('s')!.classList.contains('pnx-landed')).toBe(true);
  });
  it('a label that never appears is given up on quietly', () => {
    vi.useFakeTimers();
    document.body.innerHTML = '<div id="r"><p>Other</p></div>';
    landOnSetting(document.getElementById('r'), 'Nope', 300);
    vi.advanceTimersByTime(2000);
    expect(document.querySelector('.pnx-landed')).toBeNull();
  });
  it('a text that only contains the label is not it', () => {
    vi.useFakeTimers();
    document.body.innerHTML = '<div id="r"><p id="a">Model behaviour</p><p id="b">Model</p></div>';
    landOnSetting(document.getElementById('r'), 'Model');
    vi.advanceTimersByTime(1);
    expect(document.getElementById('b')!.classList.contains('pnx-landed')).toBe(true);
    expect(document.getElementById('a')!.classList.contains('pnx-landed')).toBe(false);
  });
  it('stopping before it lands (tab switched again) rings nothing', () => {
    vi.useFakeTimers();
    document.body.innerHTML = '<div id="r"><p id="a">Density</p></div>';
    const stop = landOnSetting(document.getElementById('r'), 'Density');
    stop();
    vi.advanceTimersByTime(10);
    expect(document.querySelector('.pnx-landed')).toBeNull();
  });
  it('no root is not a crash', () => {
    vi.useFakeTimers();
    expect(() => {
      landOnSetting(null, 'Density', 100);
      vi.advanceTimersByTime(500);
    }).not.toThrow();
  });
});
