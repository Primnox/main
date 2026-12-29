import { expect, it, vi } from 'vitest';

/* usageFor against a stand-in for the database and OpenRouter: how long an admin waits for a saved limit. */

vi.mock('./config.js', () => ({ config: { openrouterManagementKey: 'test', testerFiveHourLimitUsd: 0.15, testerWeekLimitUsd: 0.4, testerMonthlyLimitUsd: 1 } }));

const spent: Record<string, number> = { hw: 0.02, hd: 0.05 };
const saved: Record<string, number> = { kw: 0, kd: 0 };
vi.mock('./db.js', () => ({
  pool: {
    query: async (sql: string, args: unknown[]) => {
      if (/FROM tester_model_keys k/.test(sql))
        return { rows: ['w', 'd'].map((x) => ({ id: `k${x}`, user_id: 'u1', key_hash: `h${x}`, limit_usd: '1', usage_usd: '0', month_usd: null, checked_at: null, paused_until: null, paused_window: null, paused: false, five_hour_usd: null, week_usd: null, role_month_usd: null })) };
      if (/SELECT sum\(usage_usd\)/.test(sql)) return { rows: [{ s: String(Object.entries(saved).filter(([id]) => id !== args[1]).reduce((n, [, v]) => n + v, 0)) }] };
      if (/UPDATE tester_model_keys/.test(sql)) saved[args[0] as string] = args[1] as number;
      if (/FROM tester_usage_samples/.test(sql)) return { rows: [{ at: new Date(Date.now() - 1000), usage_usd: '0' }] };
      return { rows: [] };
    },
  },
}));

let underWay = 0;
let atOnce = 0;
vi.mock('./tester-keys.js', () => ({
  openRouterKeys: () => ({
    usage: async (hash: string) => {
      atOnce = Math.max(atOnce, ++underWay);
      await new Promise((r) => setTimeout(r, 5));
      underWay--;
      return { usd: spent[hash]!, monthUsd: spent[hash]! };
    },
    setDisabled: async () => undefined,
  }),
}));

it('asks about the web’s key and the PC’s together, and counts both', async () => {
  const { usageFor } = await import('./tester-limits-db.js');
  const u = await usageFor('u1', 0);
  expect(atOnce).toBe(2);
  expect(u!.fiveHour.usedUsd).toBeCloseTo(0.07);
});
