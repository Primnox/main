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

// A key or certificate pasted into an env var keeps its newlines as "\n".
const pem = (v: string | undefined): string => (v ? v.replace(/\\n/g, '\n') : '');

export const config = {
  port: num('PORT', 8787),
  databaseUrl: req('DATABASE_URL'),
  // The authority that signs the database's certificate, as PEM. Unset: Supabase's own, for a Supabase address (db.ts).
  databaseCaCert: pem(process.env.DATABASE_CA_CERT),
  supabaseJwksUrl: req('SUPABASE_JWKS_URL'),
  supabaseJwtIss: process.env.SUPABASE_JWT_ISS ?? '',
  originGraceSeconds: num('ORIGIN_GRACE_SECONDS', 45),
  // Per signed-in account (rate-limit.ts). A streaming reply saves about once a
  // second and a person may have several tabs open, so this leaves room for real
  // use and stops a flood. 0 turns it off.
  rateLimitPerMin: num('RATE_LIMIT_PER_MIN', 600),
  // What one account may keep in the shared database (room.ts). 0 turns it off.
  accountRoomMb: num('ACCOUNT_ROOM_MB', 50),
  // And in files, once they are in R2 (r2.ts). Supabase's bucket has its own limit, in migration 0013.
  accountFilesMb: num('ACCOUNT_FILES_MB', 1000),
  syncDebounceMs: num('SYNC_DEBOUNCE_MS', 5000),
  clientOrigin: process.env.CLIENT_ORIGIN ?? '*',
  // Where pages served from here (the docs, docs.ts) send people back to.
  webUrl: process.env.WEB_URL || (process.env.CLIENT_ORIGIN && process.env.CLIENT_ORIGIN !== '*' ? process.env.CLIENT_ORIGIN : 'https://tester.primnox.tech'),
  // Signs the docs' tickets and cookies. Unset: a new one at each start, which only
  // means people open the docs again from Primnox Web after a deploy.
  docsSecret: process.env.DOCS_SECRET ?? '',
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
  testerKeyReissuesPer30d: num('TESTER_KEY_REISSUES_PER_30D', 2),
  // Rolling windows on top of the monthly cap (tester-limits.ts). 0 turns one off.
  testerFiveHourLimitUsd: num('TESTER_5H_LIMIT_USD', 0.15),
  testerWeekLimitUsd: num('TESTER_WEEK_LIMIT_USD', 0.4),
  testerUsageCheckMs: num('TESTER_USAGE_CHECK_MS', 120_000),
} as const;
