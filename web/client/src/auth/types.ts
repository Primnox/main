/* Identity (CRS/1.0-W §D5, §3.4). Supabase Auth answers "who is this user?";
   it is not on the data path. The rest of the client depends on this small
   interface, not on supabase-js directly, so it stays mockable and testable. */

export type AuthStatus = 'loading' | 'authenticated' | 'unauthenticated' | 'expired';

export interface Session {
  userId: string;
  /** the sign-in identity, shown in the sidebar; absent for some OAuth flows */
  email?: string;
  accessToken: string;
  /** epoch seconds */
  expiresAt: number;
}

export interface AuthClient {
  getSession(): Promise<Session | null>;
  onChange(cb: (s: Session | null) => void): () => void;
  signInWithPassword(email: string, password: string): Promise<Session>;
  /** create an email/password account. Resolves with a session when the
      project auto-confirms; throws asking to check email otherwise. */
  signUpWithPassword(email: string, password: string): Promise<Session>;
  /** redirects the browser; resolves only if the redirect could not start */
  signInWithOAuth(provider: 'github', redirectTo: string): Promise<void>;
  /** Email a link to choose a new password. Resolves the same whether or not
      the account exists; the link signs the person in to `redirectTo`. */
  requestPasswordReset(email: string, redirectTo: string): Promise<void>;
  /** Email a link that signs the person in (and makes the account if new): an invitation. */
  sendSignInLink(email: string, redirectTo: string): Promise<void>;
  /** Set the signed-in person's password (after a reset link). */
  updatePassword(password: string): Promise<void>;
  signOut(): Promise<void>;
}
