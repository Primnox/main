/* Before the vault is open, the in-page backend answers only sign-in. The
 * desktop's own sign-in screen (app/account/SignInScreen.tsx) posts to these
 * routes; they go to Supabase Auth through web/client's SessionStore. */
import type { SessionStore } from '../../../web/client/src/auth/session';
import { EventBus } from './bus';
import { HttpError } from './backend';

export const SIGNED_OUT = {
  state: 'signed_out',
  user: null,
  credentials_saved: true,
  pending: null,
  github: { connected: false, login: null, avatar_url: null, reauth_needed: false, credentials_saved: false, device: null },
  backup: { state: 'off', repo_full_name: null, repo_url: null, install_url: null, last_pushed_at: null, last_error: null },
  beta: { checkin: false, stats: false, escrow: false, escrow_withdraw_pending: false, escrow_pushed_at: null, escrow_error: null, escrow_warning: '' },
  revoke_url: '',
} as const;

/** Supabase's sign-in errors, as sentences that say what to do. */
export function signInError(e: unknown): string {
  const m = e instanceof Error ? e.message : String(e);
  if (/invalid login credentials/i.test(m)) return 'That email and password don’t match an account. Check them, or create an account.';
  if (/email not confirmed/i.test(m)) return 'Confirm your email first: open the link we sent you, then sign in here.';
  if (/already registered|already been registered/i.test(m)) return 'There’s already an account with that email. Sign in instead.';
  if (/rate limit|too many/i.test(m)) return 'Too many tries in a short time. Wait a minute, then try again.';
  if (/failed to fetch|network|load failed/i.test(m))
    return 'Primnox couldn’t reach the sign-in service. Check your connection, then try again.';
  if (/password/i.test(m) && /least|short|weak/i.test(m)) return 'Choose a longer password: at least 8 characters.';
  return m.endsWith('.') ? m : 'Signing in didn’t work. Try again.';
}

export class AccountRoutes {
  readonly bus = new EventBus();
  constructor(private auth: SessionStore) {}

  async handle(method: string, url: URL, body: any): Promise<{ status: number; json: unknown }> {
    const email = String(body?.email ?? '').trim();
    const password = String(body?.password ?? '');
    try {
      if (method === 'GET' && url.pathname === '/account') return { status: 200, json: SIGNED_OUT };
      if (method === 'POST' && url.pathname === '/account/signin/password') {
        await this.auth.signInWithPassword(email, password);
        return { status: 200, json: { ...SIGNED_OUT, state: 'signed_in', user: { name: null, email, avatar_url: null, provider: 'email' } } };
      }
      if (method === 'POST' && url.pathname === '/account/signup/password') {
        try {
          await this.auth.signUpWithPassword(email, password);
        } catch (e) {
          // Projects that confirm by email make an account without a session.
          if (/check your email/i.test(e instanceof Error ? e.message : '')) {
            return { status: 200, json: { ...SIGNED_OUT, notice: `Account created. Open the link we sent to ${email}, then sign in here.` } };
          }
          throw e;
        }
        return { status: 200, json: { ...SIGNED_OUT, state: 'signed_in', user: { name: null, email, avatar_url: null, provider: 'email' } } };
      }
    } catch (e) {
      if (e instanceof HttpError) return { status: e.status, json: { detail: e.detail } };
      // 401, not 400: the interface shows a 400's text only when it has a code.
      return { status: 401, json: { detail: signInError(e) } };
    }
    return { status: 503, json: { detail: 'Sign in to Primnox first.' } };
  }
}
