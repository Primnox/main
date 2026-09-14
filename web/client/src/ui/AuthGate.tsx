import { useState } from 'react';
import type { SessionStore } from '../auth/session';

const field =
  'w-full border border-dr-rule-firm bg-[var(--bg)] px-2.5 py-2 font-mono text-[13px] text-on-surface outline-none focus-visible:border-primary';

export function AuthGate({ auth }: { auth: SessionStore }) {
  const [mode, setMode] = useState<'signin' | 'signup'>('signin');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = () =>
    mode === 'signup'
      ? auth.signUpWithPassword(email, password)
      : auth.signInWithPassword(email, password);

  const run = (fn: () => Promise<unknown>) => async () => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto mt-24 w-full max-w-[420px] px-5">
      <h2 className="px-eyebrow mb-1">[ {mode === 'signup' ? 'Create account' : 'Sign in'} ]</h2>
      <p className="mb-5 font-mono text-[12px] text-on-surface-variant">
        Identity only. Your passphrase and data never reach this server.
      </p>

      <label className="px-label mb-1 block" htmlFor="email">
        Email
      </label>
      <input id="email" className={field} type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" />

      <label className="px-label mb-1 mt-4 block" htmlFor="pw">
        Password
      </label>
      <input
        id="pw"
        className={field}
        type="password"
        value={password}
        onChange={(e) => setPassword(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && void run(submit)()}
        autoComplete={mode === 'signup' ? 'new-password' : 'current-password'}
      />

      <div className="mt-5 flex gap-2">
        <button className="px-btn" disabled={busy || !email || !password} onClick={run(submit)}>
          {busy ? 'Working…' : mode === 'signup' ? 'Create account' : 'Sign in'}
        </button>
        <button
          className="px-btn-ghost"
          disabled={busy}
          onClick={run(() => auth.signInWithGitHub(window.location.origin + window.location.pathname))}
        >
          Continue with GitHub
        </button>
      </div>

      <button
        className="mt-4 font-mono text-[11.5px] text-on-surface-variant underline hover:text-on-surface"
        onClick={() => {
          setMode(mode === 'signup' ? 'signin' : 'signup');
          setError(null);
        }}
      >
        {mode === 'signup' ? 'Have an account? Sign in' : 'New here? Create an account'}
      </button>

      {error && <div className="mt-4 border border-primary/60 p-2 font-mono text-[11.5px] text-primary">{error}</div>}
    </div>
  );
}
