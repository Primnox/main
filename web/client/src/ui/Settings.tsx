import { useEffect, useState } from 'react';
import type { PrimnoxClient } from '../client';
import { config } from '../config';
import { beginInstall, disconnectGitHub, githubStatus } from '../github/connect';
import type { SessionStore } from '../auth/session';
import { THEMES, applyTheme, storedTheme, type ThemeName } from '@primnox/ui';
import { ModelProfiles } from './ModelProfiles';

const field =
  'w-full border border-dr-rule-firm bg-[var(--bg)] px-2.5 py-2 font-mono text-[13px] text-on-surface outline-none focus-visible:border-primary';
const panel = 'px-panel mt-4 p-4';
const h3 = 'px-label mb-1';
const note = 'mb-3 font-mono text-[11.5px] text-on-surface-variant';

export function Settings({
  client,
  auth,
  onClose,
}: {
  client: PrimnoxClient;
  auth: SessionStore;
  onClose: () => void;
}) {
  const [gh, setGh] = useState<{ status: string; repoFullName: string | null }>({ status: 'unknown', repoFullName: null });
  const [theme, setTheme] = useState<ThemeName>(() => storedTheme());
  const [oldPass, setOldPass] = useState('');
  const [newPass, setNewPass] = useState('');
  const [confirmPass, setConfirmPass] = useState('');
  const [passMsg, setPassMsg] = useState<string | null>(null);
  const [recoveryPass, setRecoveryPass] = useState('');
  const [newMnemonic, setNewMnemonic] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const ghDeps = { renderApiBase: config.renderApiBase, accessToken: auth.accessToken };
  const email = auth.getSnapshot().session?.email ?? '—';
  const snap = client.getSnapshot();
  const mock = import.meta.env.VITE_MOCK === '1' || !config.supabaseUrl;

  useEffect(() => {
    githubStatus(ghDeps).then(setGh).catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const run = async (fn: () => Promise<unknown>) => {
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

  const regenerateRecovery = () =>
    run(async () => {
      const { mnemonic } = await client.regenerateRecovery(recoveryPass);
      setRecoveryPass('');
      setNewMnemonic(mnemonic);
    });

  const pickTheme = (name: ThemeName) => {
    applyTheme(name);
    setTheme(name);
  };

  const changePassphrase = () =>
    run(async () => {
      setPassMsg(null);
      if (newPass.length < 8) throw new Error('new passphrase must be at least 8 characters');
      if (newPass !== confirmPass) throw new Error('passphrases do not match');
      await client.changePassphrase(oldPass, newPass);
      if (client.betaEscrow) await client.betaEscrowPassphrase(newPass);
      setOldPass('');
      setNewPass('');
      setConfirmPass('');
      setPassMsg('Passphrase changed. The data key was re-wrapped; nothing was re-encrypted.');
    });

  return (
    <div className="mx-auto w-full max-w-[560px] px-5 pb-12 pt-6">
      <div className="flex items-baseline justify-between">
        <h2 className="px-eyebrow">[ Settings ]</h2>
        <button className="px-btn-ghost" onClick={onClose}>
          Close
        </button>
      </div>

      {/* ── Account ─────────────────────────────────────────── */}
      <section className={panel}>
        <h3 className={h3}>Account</h3>
        <p className={note}>
          Identity only — Supabase Auth. Your passphrase and data never reach this server.
        </p>
        <dl className="space-y-1.5 font-mono text-[11.5px] text-on-surface-variant">
          <div className="flex justify-between gap-3">
            <dt>Signed in as</dt>
            <dd className="truncate text-on-surface">{email}</dd>
          </div>
          <div className="flex justify-between gap-3">
            <dt>Connection</dt>
            <dd className={snap.online ? 'text-success' : 'text-primary'}>
              {snap.online ? 'online' : 'offline'}
            </dd>
          </div>
        </dl>
        <button className="px-btn-ghost mt-3" onClick={() => void auth.signOut()}>
          Sign out
        </button>
      </section>

      {/* ── Providers ───────────────────────────────────────── */}
      <ModelProfiles client={client} />

      {/* ── GitHub ──────────────────────────────────────────── */}
      <section className={panel}>
        <h3 className={h3}>GitHub</h3>
        <p className={note}>
          A least-privilege App on one repo holds your encrypted archive. Render keeps the token; it
          only ever writes ciphertext.
        </p>
        {gh.status === 'connected' ? (
          <>
            <p className="font-mono text-[11px] text-on-surface-variant">
              connected · <span className="text-success">{gh.repoFullName}</span>
            </p>
            <button
              className="px-btn-ghost mt-3"
              onClick={async () => {
                await disconnectGitHub(ghDeps);
                setGh({ status: 'disconnected', repoFullName: null });
              }}
            >
              Disconnect
            </button>
          </>
        ) : (
          <button
            className="px-btn"
            disabled={!config.githubClientId}
            onClick={() => beginInstall(config.githubClientId)}
          >
            Connect GitHub
          </button>
        )}
      </section>

      {/* ── Appearance ──────────────────────────────────────── */}
      <section className={panel}>
        <h3 className={h3}>Appearance</h3>
        <p className={note}>
          One world, four substrates. The light pair is an accessibility accommodation, not a second
          identity.
        </p>
        <div className="grid grid-cols-2 gap-2">
          {THEMES.map((t) => (
            <button
              key={t.name}
              onClick={() => pickTheme(t.name)}
              aria-pressed={theme === t.name}
              className={`px-interactive flex items-center gap-2 border px-3 py-2 text-left font-mono text-[12px]
                ${theme === t.name ? 'border-primary text-on-surface' : 'border-dr-rule text-on-surface-variant hover:border-dr-rule-firm'}`}
            >
              <span
                aria-hidden="true"
                className="h-4 w-4 shrink-0 border border-dr-rule-firm"
                style={{ background: t.swatch.bg }}
              />
              {t.label}
            </button>
          ))}
        </div>
      </section>

      {/* ── Security ────────────────────────────────────────── */}
      <section className={panel}>
        <h3 className={h3}>Security</h3>
        <p className={note}>
          Changing the passphrase re-wraps the data key under a new one. It does not re-encrypt your
          data, and there is still no reset.
        </p>
        <label className="px-label mb-1 block" htmlFor="cur-pass">Current passphrase</label>
        <input id="cur-pass" className={field} type="password" value={oldPass} onChange={(e) => setOldPass(e.target.value)} autoComplete="current-password" />
        <label className="px-label mb-1 mt-3 block" htmlFor="new-pass">New passphrase</label>
        <input id="new-pass" className={field} type="password" value={newPass} onChange={(e) => setNewPass(e.target.value)} autoComplete="new-password" />
        <label className="px-label mb-1 mt-3 block" htmlFor="confirm-pass">Confirm new passphrase</label>
        <input id="confirm-pass" className={field} type="password" value={confirmPass} onChange={(e) => setConfirmPass(e.target.value)} autoComplete="new-password" />
        <div className="mt-4 flex gap-2">
          <button className="px-btn" disabled={busy || !oldPass || !newPass} onClick={changePassphrase}>
            Change passphrase
          </button>
          <button className="px-btn-ghost" onClick={() => client.lock()}>
            Lock vault
          </button>
        </div>
        {passMsg && <p className="mt-3 font-mono text-[11px] text-success">{passMsg}</p>}

        <div className="mt-5 border-t border-dr-rule pt-4">
          <p className="mb-1 font-mono text-[11.5px]">
            Recovery phrase ·{' '}
            <span className={client.hasRecovery() ? 'text-success' : 'text-primary'}>
              {client.hasRecovery() ? 'set' : 'not set'}
            </span>
          </p>
          <p className={note}>
            Regenerating issues a new 24-word phrase and invalidates the old one. Keep the new one —
            it is shown once.
          </p>
          {newMnemonic ? (
            <>
              <div className="border border-primary/70 p-3 font-mono text-[13px] leading-[1.9] tracking-[0.03em] text-on-surface">
                {newMnemonic}
              </div>
              <button className="px-btn-ghost mt-3" onClick={() => setNewMnemonic(null)}>
                I have written it down
              </button>
            </>
          ) : (
            <>
              <label className="px-label mb-1 block" htmlFor="regen-pass">Current passphrase</label>
              <input
                id="regen-pass"
                className={field}
                type="password"
                value={recoveryPass}
                onChange={(e) => setRecoveryPass(e.target.value)}
                autoComplete="current-password"
              />
              <button
                className="px-btn-ghost mt-3"
                disabled={busy || !recoveryPass}
                onClick={regenerateRecovery}
              >
                Regenerate recovery phrase
              </button>
            </>
          )}
        </div>
      </section>

      {/* ── About ───────────────────────────────────────────── */}
      <section className={panel}>
        <h3 className={h3}>About</h3>
        <p className={note}>
          Primnox, Render, Supabase and GitHub cannot read your stored data. Your chosen model
          provider receives the plaintext context needed to answer each message.
        </p>
        <dl className="space-y-1.5 font-mono text-[11px] text-on-surface-variant">
          <div className="flex justify-between gap-3">
            <dt>Build</dt>
            <dd className="text-on-surface">CRS/1.0-W · Phase 1{mock ? ' · mock' : ''}</dd>
          </div>
          <div className="flex justify-between gap-3">
            <dt>Device</dt>
            <dd className="truncate">{snap.deviceId || '—'}</dd>
          </div>
        </dl>
      </section>

      {error && <div className="mt-4 border border-primary/60 p-2 font-mono text-[11.5px] text-primary">{error}</div>}
    </div>
  );
}
