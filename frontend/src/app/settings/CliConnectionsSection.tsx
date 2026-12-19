import { useCallback, useEffect, useRef, useState } from 'react';
import { Badge, Button, Caption1, Card, Dropdown, MessageBar, MessageBarBody, Option, Text, makeStyles, tokens } from '@fluentui/react-components';
import { PnxCheck, PnxCheckCircleFilled, PnxCopy, PnxRefresh } from '@primnox/ui';
import { GooSpinner } from '@primnox/ui';
import { api, errorText, type SubscriptionCli } from '../../lib/crs';
import { Section, StatusDot, type Tone } from './shared';
import { IS_REMOTE } from '../../lib/platform';

const useStyles = makeStyles({
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
    gap: tokens.spacingHorizontalM,
  },
  card: { gap: tokens.spacingVerticalS },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  push: { marginLeft: 'auto' },
  command: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXS,
    padding: `${tokens.spacingVerticalXXS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground3,
  },
  code: {
    flex: 1,
    minWidth: 0,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    overflowWrap: 'anywhere',
  },
});

const TONE: Record<SubscriptionCli['state'], Tone> = {
  not_installed: 'idle',
  needs_sign_in: 'warn',
  ready: 'ok',
  in_use: 'ok',
  problem: 'bad',
};

function stateLine(c: SubscriptionCli): string {
  switch (c.state) {
    case 'not_installed':
      return 'Not installed on this computer.';
    case 'needs_sign_in':
      return `Installed, but not signed in to ${c.vendor}.`;
    case 'ready':
      return c.sign_in_unverified
        ? 'Installed. Primnox will find out on the first message whether you are signed in.'
        : `Signed in${c.plan ? `, ${c.plan} plan` : ''}.`;
    case 'in_use':
      return `Connected and in use${c.plan ? `, ${c.plan} plan` : ''}.`;
    case 'problem':
      return c.problem?.message ?? 'Something went wrong.';
  }
}

function CopyCommand({ command }: { command: string }) {
  const s = useStyles();
  const [copied, setCopied] = useState(false);
  return (
    <div className={s.command}>
      <span className={s.code}>{command}</span>
      <Button
        size="small"
        appearance="subtle"
        icon={copied ? <PnxCheck /> : <PnxCopy />}
        aria-label={`Copy ${command}`}
        onClick={() => {
          void navigator.clipboard?.writeText(command);
          setCopied(true);
          window.setTimeout(() => setCopied(false), 1500);
        }}
      />
    </div>
  );
}

export function CliConnectionsSection({ refreshKey }: { refreshKey: number }) {
  const s = useStyles();
  const [clis, setClis] = useState<SubscriptionCli[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [signingIn, setSigningIn] = useState<string | null>(null);
  const [failure, setFailure] = useState<{ id: string; message: string } | null>(null);
  const poll = useRef<number | null>(null);

  const load = useCallback(async () => {
    setChecking(true);
    try {
      const res = await api.subscriptionClis();
      setClis(res?.clis ?? []);
      setError(null);
    } catch (e) {
      setClis([]);
      setError(errorText(e));
    } finally {
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  const stopPolling = useCallback(() => {
    if (poll.current !== null) window.clearInterval(poll.current);
    poll.current = null;
    setSigningIn(null);
  }, []);
  useEffect(() => stopPolling, [stopPolling]);

  /* The login runs in its own terminal window, so Primnox asks every 3 s
     whether it has finished, for up to 5 minutes. Closing the window early
     just leaves the card as it was. */
  const watchSignIn = useCallback(
    (id: string) => {
      stopPolling();
      setSigningIn(id);
      const until = Date.now() + 5 * 60_000;
      poll.current = window.setInterval(async () => {
        try {
          const res = await api.subscriptionClis();
          const now = res?.clis?.find((c) => c.id === id);
          if (res?.clis) setClis(res.clis);
          if ((now && now.state !== 'needs_sign_in') || Date.now() > until) stopPolling();
        } catch {
          /* the next tick tries again */
        }
      }, 3000);
    },
    [stopPolling],
  );

  const act = useCallback(
    async (id: string, action: 'sign-in' | 'install' | 'use' | 'disconnect') => {
      setBusy(`${id}:${action}`);
      setFailure(null);
      try {
        const res = await api.subscriptionCliAction(id, action);
        if (res?.clis) setClis(res.clis);
        if (action === 'sign-in') watchSignIn(id);
        if (action === 'install') window.setTimeout(() => void load(), 15000);
      } catch (e) {
        setFailure({ id, message: errorText(e) });
        void load();
      } finally {
        setBusy(null);
      }
    },
    [load, watchSignIn],
  );

  return (
    <Section
      title="Your AI subscriptions"
      lead="Use the Claude, ChatGPT or Google subscription you already pay for. Primnox asks each one's own app whether you are signed in. It never sees or keeps your login."
      actions={
        <Button
          appearance="subtle"
          icon={checking ? <GooSpinner size="extra-tiny" /> : <PnxRefresh />}
          disabled={checking}
          onClick={() => void load()}
        >
          Check again
        </Button>
      }
    >
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {clis === null && <GooSpinner size="small" />}
      <div className={s.grid}>
        {(clis ?? []).map((c) => (
          <Card key={c.id} className={s.card}>
            <div className={s.head}>
              <StatusDot tone={TONE[c.state]} />
              <Text weight="semibold">{c.name}</Text>
              {c.version && <Badge appearance="outline" size="small">{c.version}</Badge>}
            </div>
            <Caption1>{stateLine(c)}</Caption1>
            {c.state === 'not_installed' && (
              <>
                <CopyCommand command={c.install_command} />
                {IS_REMOTE ? (
                  <Caption1>Installing opens a terminal on the PC, so do that there.</Caption1>
                ) : (
                  <Button
                    appearance="primary"
                    disabled={busy !== null}
                    icon={busy === `${c.id}:install` ? <GooSpinner size="extra-tiny" /> : undefined}
                    onClick={() => void act(c.id, 'install')}
                  >
                    Install in a terminal
                  </Button>
                )}
              </>
            )}
            {c.state === 'needs_sign_in' && (
              <>
                {IS_REMOTE ? (
                  <Caption1>Signing in opens a window on the PC, so do that there.</Caption1>
                ) : signingIn === c.id ? (
                  <Caption1>
                    <GooSpinner size="extra-tiny" /> Finish signing in in the window that opened.
                  </Caption1>
                ) : (
                  <Button appearance="primary" disabled={busy !== null} onClick={() => void act(c.id, 'sign-in')}>
                    Sign in
                  </Button>
                )}
              </>
            )}
            {c.state === 'ready' && (
              <Button
                appearance="primary"
                disabled={busy !== null}
                icon={busy === `${c.id}:use` ? <GooSpinner size="extra-tiny" /> : undefined}
                onClick={() => void act(c.id, 'use')}
              >
                {busy === `${c.id}:use` ? 'Testing, this takes a few seconds…' : 'Use'}
              </Button>
            )}
            {c.state === 'in_use' && (c.models?.length ?? 0) > 1 && (
              <Dropdown
                aria-label={`${c.name} model`}
                value={c.model ?? ''}
                selectedOptions={c.model ? [c.model] : []}
                onOptionSelect={async (_e, d) => {
                  if (!d.optionValue) return;
                  setFailure(null);
                  try {
                    await api.useModel(c.profile, d.optionValue);
                    await load();
                  } catch (e) {
                    setFailure({ id: c.id, message: errorText(e) });
                  }
                }}
              >
                {(c.models ?? []).map((m) => (
                  <Option key={m} value={m}>
                    {m === 'default' ? 'default (the CLI chooses)' : m}
                  </Option>
                ))}
              </Dropdown>
            )}
            {c.state === 'in_use' && (
              <Button
                appearance="subtle"
                icon={<PnxCheckCircleFilled />}
                disabled={busy !== null}
                onClick={() => void act(c.id, 'disconnect')}
              >
                Disconnect
              </Button>
            )}
            {failure?.id === c.id && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{failure.message}</MessageBarBody>
              </MessageBar>
            )}
            <Caption1>{`Uses your own ${c.vendor} subscription. Its limits apply.`}</Caption1>
          </Card>
        ))}
      </div>
    </Section>
  );
}
