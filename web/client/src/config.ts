/* Public runtime config, read from Vite env at build time. None of this is
   secret — it all ships in the bundle. Secrets (GitHub App private key,
   Supabase service role) live only on Render. */

interface Config {
  supabaseUrl: string;
  supabaseAnonKey: string;
  renderApiBase: string;
  /** BETA ONLY — when set, the passphrase is also escrowed with Primnox so a
      locked-out tester can be recovered. Breaks zero-knowledge for opted-in
      accounts; removed at GA. */
  betaEscrow: boolean;
  /** Where attachments are kept: Supabase Storage, or Cloudflare R2 through
      links the Render service signs (web/deploy/r2.md). */
  files: 'supabase' | 'r2';
}

const env = import.meta.env;

export const config: Config = {
  supabaseUrl: env.VITE_SUPABASE_URL ?? '',
  supabaseAnonKey: env.VITE_SUPABASE_ANON_KEY ?? '',
  renderApiBase: env.VITE_RENDER_API_BASE ?? '',
  betaEscrow: env.VITE_BETA_ESCROW === '1',
  files: env.VITE_FILES === 'r2' ? 'r2' : 'supabase',
};

export const isConfigured = (): boolean =>
  !!config.supabaseUrl && !!config.supabaseAnonKey && !!config.renderApiBase;
