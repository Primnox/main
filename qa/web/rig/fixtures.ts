import { test as base, expect, type BrowserContext, type Page } from '@playwright/test';

const RIG = 'http://localhost:5480';
const ctl = async <T = Record<string, never>>(path: string, body: unknown): Promise<T> => {
  const r = await fetch(`${RIG}/ctl/${path}`, { method: 'POST', body: JSON.stringify(body) });
  if (!r.ok) throw new Error(`ctl ${path} ${r.status}`);
  return (await r.json()) as T;
};

export type RigState = {
  id: string;
  completions: { model: string; messages: { role: string; content: unknown }[]; provider?: unknown; at: number; aborted: boolean }[];
  hits: Record<string, number>;
  head: number;
  files: number;
  telemetry: Record<string, unknown>[];
  vault: unknown;
  rows: { id: string; kind: string; conversation_id: string | null; seq: number; deleted: boolean; bytes: number }[];
  bodies: string;
};

/** One synthetic person on the rig. Every test gets their own. */
export class Person {
  readonly password = 'correct horse';
  constructor(readonly email: string) {}
  set(set: Record<string, unknown> = {}) {
    return ctl('user', { email: this.email, password: this.password, set });
  }
  fault(name: string, fault: { status?: number; delayMs?: number; drop?: boolean; times?: number } | null) {
    return ctl('fault', { email: this.email, name, fault });
  }
  state() {
    return ctl<RigState>('state', { email: this.email });
  }
  kick() {
    return ctl('kick', { email: this.email });
  }
}

/** Calls to OpenRouter go to the rig's model, unbuffered (route.fulfill can't stream). */
export async function wire(ctx: BrowserContext) {
  await ctx.addInitScript(() => {
    // Somebody who has been through the first screens (frontend/src/app/setup): they stand over the app until then.
    try {
      localStorage.setItem('primnox.setupDone', '1');
    } catch {
      /* a page with no storage of its own */
    }
    const real = window.fetch.bind(window);
    window.fetch = (input: RequestInfo | URL, init?: RequestInit) =>
      typeof input === 'string' && input.startsWith('https://openrouter.ai/') ? real(input.replace('https://openrouter.ai', `${location.origin}/or`), init) : real(input, init);
  });
  // Nothing may leave this machine.
  await ctx.route(/^https?:\/\/(?!localhost)/, (r) => r.abort());
}

/** The sign-in page's email box: also how a test knows it is on that page. */
export const emailBox = (p: Page) => p.getByRole('textbox', { name: 'Email', exact: true });
/** Email and password are on one form (frontend/src/web/WebSignIn.tsx). Kept here so a change to it is one edit. */
export async function signInForm(p: Page, email: string, password: string) {
  await emailBox(p).fill(email);
  await p.getByLabel('Password', { exact: true }).fill(password);
  await p.keyboard.press('Enter');
}

export class App {
  readonly errors: string[] = [];
  constructor(readonly page: Page, readonly who: Person) {
    page.on('pageerror', (e) => this.errors.push(`pageerror: ${e.message}`));
    page.on('console', (m) => m.type() === 'error' && this.errors.push(`console: ${m.text()}`));
  }
  get composer() {
    return this.page.getByRole('textbox', { name: 'Message', exact: true }).last();
  }
  async signIn() {
    const p = this.page;
    await p.goto('/');
    // The mouse starts in the top left corner, where resting it opens the sidebar's preview over the buttons.
    await p.mouse.move(700, 300);
    await signInForm(p, this.who.email, this.who.password);
    await this.ready();
  }
  get asks() {
    // A chat's first message is its cover (desk/Cover.tsx); the rest are lines of their own.
    return this.page.locator('.pnx-you, .pnx-cover');
  }
  get replies() {
    return this.page.locator('[data-reply]');
  }
  get error() {
    return this.page.locator('[data-jump="error"]');
  }
  get stop() {
    return this.page.getByRole('button', { name: 'Stop', exact: true });
  }
  async send(text: string) {
    await this.composer.fill(text);
    await this.composer.press('Enter');
  }
  /** Send, and wait until its reply has finished or failed. */
  async ask(text: string) {
    const n = await this.asks.count();
    await this.send(text);
    await expect(this.asks).toHaveCount(n + 1);
    await this.settled();
  }
  async settled(timeout = 30_000) {
    await expect(this.page.getByRole('button', { name: /Ask again for a new reply|^Retry$/ }).last()).toBeVisible({ timeout });
    await expect(this.stop).toHaveCount(0);
  }
  async newChat() {
    await this.page.getByRole('button', { name: 'New chat', exact: true }).first().click();
    await expect(this.asks).toHaveCount(0);
  }
  chatRow(title: string | RegExp) {
    return this.page.getByRole('gridcell', { name: title }).first();
  }
  /** The desk folds the sidebar away; the chats are in it. */
  async chatsShown() {
    await this.page.waitForTimeout(300);
    const fold = this.page.getByRole('button', { name: 'Show sidebar' }).first();
    if (await fold.isVisible()) return fold.click();
    if (!(await this.page.getByRole('button', { name: 'Collapse sidebar' }).first().isVisible())) await this.page.keyboard.press('Control+b');
  }
  async openChat(title: string | RegExp) {
    if (!(await this.chatRow(title).isVisible())) await this.chatsShown();
    await this.chatRow(title).click();
  }
  async menu(title: string) {
    // A row that was just renamed is away for a moment. Taken for a folded sidebar, Ctrl+B folded the one that was open.
    const there = await this.chatRow(title).waitFor({ timeout: 2000 }).then(() => true, () => false);
    if (!there) await this.chatsShown();
    const row = this.page.getByRole('row', { name: title }).first();
    await row.hover();
    await row.getByRole('button', { name: /^Options for/ }).click();
  }
  async settings(tab?: string) {
    await this.page.getByRole('button', { name: /, connected$|account menu/ }).last().click();
    await this.page.getByRole('menuitem', { name: 'Settings' }).click();
    if (tab) await this.page.getByRole('tab', { name: tab, exact: true }).click();
  }
  /** Everything written so far has reached the server. */
  async saved() {
    let last = -1;
    await expect
      .poll(async () => {
        const h = (await this.who.state()).head;
        const same = h === last && h > 0;
        last = h;
        return same;
      }, { intervals: [400], timeout: 15_000 })
      .toBe(true);
  }
  async ready() {
    await expect(this.composer).toBeVisible({ timeout: 25_000 });
  }
}

export const test = base.extend<{ person: Person; app: App; open: (p?: Person, ctx?: BrowserContext) => Promise<App> }>({
  context: async ({ context }, use) => {
    await wire(context);
    await use(context);
  },
  person: async ({}, use, info) => {
    const p = new Person(`t${info.workerIndex}.${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}@rig.test`);
    await p.set();
    await use(p);
  },
  open: async ({ context, person }, use) => {
    await use(async (p = person, ctx = context) => {
      const app = new App(await ctx.newPage(), p);
      return app;
    });
  },
  app: async ({ open }, use) => {
    const app = await open();
    await app.signIn();
    await use(app);
  },
});
/** Makes the rig's model answer exactly this. */
export const bot = (reply: string) => `[[b64:${Buffer.from(reply).toString('base64')}]]`;
/** Finding severity, read by report.mjs. */
export const sev = (level: 'S0' | 'S1' | 'S2' | 'S3') => ({ annotation: { type: 'severity', description: level } });
export { expect };
