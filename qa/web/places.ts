/* Every place in the desktop app, and how a person gets there. */
import type { Page } from '@playwright/test';

const lib = (tab: string) => async (p: Page) => {
  await p.getByRole('button', { name: 'Library', exact: true }).first().click();
  if (tab !== 'Files') await p.getByRole('tab', { name: tab, exact: true }).click();
};
const settings = (tab: string, sub?: string) => async (p: Page) => {
  await p.keyboard.press('Control+,');
  await p.getByRole('tab', { name: tab, exact: true }).first().click();
  if (sub) await p.getByRole('tab', { name: sub, exact: true }).click();
};
export const PLACES: Record<string, (p: Page) => Promise<unknown>> = {
  files: lib('Files'), skills: lib('Skills'), notes: lib('Notes'), projects: lib('Projects'), calendar: lib('Calendar'), todo: lib('To do'), lessons: lib('Lessons'),
  // From the menu behind your name.
  memory: async (p) => {
    await p.getByRole('button', { name: /^Account/ }).last().click();
    await p.getByRole('menuitem', { name: 'Memory' }).click();
  },
  code: (p) => p.getByRole('button', { name: /^Code/ }).or(p.getByRole('tab', { name: /^Code/ })).or(p.getByRole('radio', { name: /^Code/ })).first().click(),
  ...Object.fromEntries(['Account', 'General', 'Appearance', 'Models', 'Integrations', 'Tools', 'Privacy & Security', 'Advanced', 'About'].map((t) => [`set ${t}`, settings(t)])),
  'set Tuning': settings('Advanced', 'Tuning'), 'set Benchmark': settings('Advanced', 'Benchmark'), 'set Help': settings('About', 'Help'),
};
