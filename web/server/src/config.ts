/* Env parsing. Fails fast on a missing required value rather than 500-ing at
   request time. */

function req(name: string): string {
  const v = process.env[name];
  if (!v) throw new Error(`missing required env: ${name}`);
  return v;
}

function num(name: string, fallback: number): number {
  const v = process.env[name];
  if (v === undefined) return fallback;
  const n = Number(v);
  if (!Number.isFinite(n)) throw new Error(`env ${name} is not a number: ${v}`);
  return n;
}

// A GitHub App private key pasted into an env var keeps its newlines as "\n".
const pem = (v: string | undefined): string => (v ? v.replace(/\\n/g, '\n') : '');

export const config = {
  port: num('PORT', 8787),
  databaseUrl: req('DATABASE_URL'),
  supabaseJwksUrl: req('SUPABASE_JWKS_URL'),
  supabaseJwtIss: process.env.SUPABASE_JWT_ISS ?? '',
  originGraceSeconds: num('ORIGIN_GRACE_SECONDS', 45),
  rateLimitPerMin: num('RATE_LIMIT_PER_MIN', 120),
  syncDebounceMs: num('SYNC_DEBOUNCE_MS', 5000),
  clientOrigin: process.env.CLIENT_ORIGIN ?? '*',
  githubAppId: process.env.GITHUB_APP_ID ?? '',
  githubAppPrivateKey: pem(process.env.GITHUB_APP_PRIVATE_KEY),
  githubAppClientId: process.env.GITHUB_APP_CLIENT_ID ?? '',
  githubAppClientSecret: process.env.GITHUB_APP_CLIENT_SECRET ?? '',
  // BETA ONLY — plaintext passphrase escrow (see migration 0002). Off unless
  // explicitly set to "1". Remove at GA.
  betaEscrow: process.env.BETA_ESCROW === '1',
  // Beta testers' model keys (tester-keys.ts). The management key only creates
  // and switches off keys; it cannot call models. Unset = feature off.
  openrouterManagementKey: process.env.OPENROUTER_MANAGEMENT_KEY ?? '',
  testerMonthlyLimitUsd: num('TESTER_MONTHLY_LIMIT_USD', 1),
  // OpenRouter's free models, shared by every tester on the operator's account:
  // 20 a minute, and 50 a day (1000 once $10 of credit has ever been bought).
  freeDailyLimit: num('OPENROUTER_FREE_DAILY_LIMIT', 50),
  freeMinuteLimit: num('OPENROUTER_FREE_MINUTE_LIMIT', 20),
  testerKeyReissuesPer30d: num('TESTER_KEY_REISSUES_PER_30D', 2),
  // Rolling windows on top of the monthly cap (tester-limits.ts). 0 turns one off.
  testerFiveHourLimitUsd: num('TESTER_5H_LIMIT_USD', 0.15),
  testerWeekLimitUsd: num('TESTER_WEEK_LIMIT_USD', 0.4),
  testerUsageCheckMs: num('TESTER_USAGE_CHECK_MS', 120_000),
} as const;
