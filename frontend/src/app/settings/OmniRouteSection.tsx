import { useCallback, useEffect, useState } from 'react';
import {
  Button,
  Caption1,
  Card,
  Dropdown,
  Link,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  Option,
  Text,
  ToggleButton,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxCheck, PnxOpen, PnxRefresh } from '@primnox/ui';
import { PnxCopy } from '@primnox/ui';
import { api, type ModelProfiles, type OmniRouteStatus, errorText } from '../../lib/crs';
import { GuideInline } from './GuideInline';
import { Section, StatusDot, useSettingsStyles } from './shared';
import { failed } from '../../lib/notice';

const useStyles = makeStyles({
  card: { gap: tokens.spacingVerticalS },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  push: { marginLeft: 'auto' },
  install: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground3,
  },
  code: { flex: 1, fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200 },
  channels: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS },
  channelPicker: { maxWidth: '360px' },
});

/* A readable line for the routing modes whose behaviour is known. Unlisted
   channels still work; they just have no note. */
const CHANNEL_NOTE: Record<string, string> = {
  auto: 'Balanced. Sticks to the last provider that worked.',
  'auto/coding': 'Weighted toward quality for code.',
  'auto/fast': 'Lowest latency first.',
  'auto/cheap': 'Cheapest per token first.',
  'auto/offline': 'Most quota headroom first.',
  'auto/smart': 'Quality first, with some exploration.',
};

/* OmniRoute — the local gateway Primnox reaches hosted models through.
 *
 * Not installed is a normal state on a fresh machine, so it reads as a
 * command and a reason, not a red error. What is called out is running with
 * nothing behind it: reachable with zero providers looks healthy from a
 * status code, and a turn sent into it fails in a way that reads as Primnox.
 *
 * Channels, not the 1,000-model list: a named model pins the turn to one
 * provider and gives up the fallback that is the reason to run a gateway.
 */
export function OmniRouteSection({ refreshKey, onChanged }: { refreshKey: number; onChanged: () => void }) {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [status, setStatus] = useState<OmniRouteStatus | null>(null);
  const [probing, setProbing] = useState(true);
  /** Primnox's own service didn't answer, which says nothing about whether OmniRoute is here. */
  const [unasked, setUnasked] = useState(false);
  const [active, setActive] = useState('');
  const [hasProfile, setHasProfile] = useState(false);
  const [isActive, setIsActive] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const probe = useCallback(async () => {
    setProbing(true);
    try {
      setStatus(await api.omnirouteStatus());
      setUnasked(false);
    } catch {
      setStatus(null);
      setUnasked(true);
    } finally {
      setProbing(false);
    }
    api
      .models()
      .then((d: ModelProfiles) => {
        const row = d.profiles.find((p) => p.name === (d.primary ?? 'OmniRoute'));
        setHasProfile(!!row);
        setIsActive(!!row?.active);
        setActive(row?.model ?? '');
      })
      .catch(() => undefined);
  }, []);

  useEffect(() => {
    probe();
  }, [probe, refreshKey]);

  const choose = async (channel: string) => {
    setChoosing(true);
    setError(null);
    try {
      await api.useModel('OmniRoute', channel);
      setActive(channel);
      onChanged();
    } catch (e) {
      setError(errorText(e, 'Could not switch channel.'));
    } finally {
      setChoosing(false);
    }
  };

  const running = !!status?.running;
  const channels = status?.channels.length ? status.channels : ['auto'];
  const empty = running && !status?.configured;

  return (
    <Section
      title="OmniRoute"
      lead="Primnox's route to hosted models. It runs on this machine and forwards to whichever provider it picks, so your cloud keys live there rather than here."
      actions={
        <Tooltip content="Check again" relationship="label">
          <Button appearance="subtle" size="small" icon={probing ? <GooSpinner size="extra-tiny" /> : <PnxRefresh />} onClick={probe} />
        </Tooltip>
      }
    >
      <Card className={styles.card}>
        <div className={styles.head}>
          <StatusDot tone={running ? (empty ? 'warn' : 'ok') : 'idle'} />
          <Text weight="semibold">
            {probing && !status ? 'Looking for it…' : unasked ? "Couldn't check. Primnox's background service isn't responding." : !running ? 'Not installed' : empty ? 'Running, but no providers connected' : 'Running'}
          </Text>
          {running && !empty && <Caption1 className={s.sub}>{status!.model_count} models</Caption1>}
          <Caption1 className={mergeClasses(styles.push, s.mono)}>{status?.host ?? ''}</Caption1>
          {running && (
            <Link href={status!.dashboard} target="_blank" rel="noreferrer">
              Dashboard <PnxOpen fontSize={12} />
            </Link>
          )}
        </div>

        {!running && !probing && !unasked && (
          <>
            <Caption1 className={s.lead}>
              OmniRoute fronts hundreds of providers behind one endpoint, so Primnox doesn't carry a provider catalogue of
              its own. Until it's installed, Primnox still works with a local model.
            </Caption1>
            <div className={styles.install}>
              <code className={styles.code}>{status?.install ?? 'npm install -g omniroute && omniroute'}</code>
              <Button
                size="small"
                appearance="subtle"
                icon={copied ? <PnxCheck className="pnx-pop" /> : <PnxCopy />}
                onClick={async () => {
                  // A refused copy was an unhandled rejection, and nothing said it failed.
                  try {
                    await navigator.clipboard.writeText(status?.install ?? 'npm install -g omniroute && omniroute');
                  } catch (e) {
                    failed('Could not copy the command.')(e);
                    return;
                  }
                  setCopied(true);
                  window.setTimeout(() => setCopied(false), 1800);
                }}
              >
                {copied ? 'Copied' : 'Copy'}
              </Button>
            </div>
          </>
        )}

        {empty && (
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              <MessageBarTitle>Nothing to route to</MessageBarTitle>A message sent through it now fails inside the gateway,
              which looks like a Primnox error and isn't one. Connect a provider in its{' '}
              <Link href={status!.dashboard} target="_blank" rel="noreferrer" inline>
                dashboard
              </Link>
              .
            </MessageBarBody>
          </MessageBar>
        )}

        {running && !empty && hasProfile && (
          <>
            <Caption1 className={s.sub}>Routing channel</Caption1>
            {/* A handful reads best as buttons; a gateway offering dozens of
                modes gets a list instead of a wall of toggles. */}
            {channels.length <= 8 ? (
              <div className={styles.channels}>
                {channels.map((c) => (
                  <ToggleButton key={c} size="small" checked={active === c} disabled={choosing} onClick={() => choose(c)}>
                    {c}
                  </ToggleButton>
                ))}
              </div>
            ) : (
              <Dropdown
                className={styles.channelPicker}
                aria-label="Routing channel"
                value={active}
                selectedOptions={[active]}
                disabled={choosing}
                onOptionSelect={(_, d) => d.optionValue && d.optionValue !== active && choose(d.optionValue)}
              >
                {channels.map((c) => (
                  <Option key={c} value={c} text={c}>
                    {c}
                    {CHANNEL_NOTE[c] ? ` — ${CHANNEL_NOTE[c]}` : ''}
                  </Option>
                ))}
              </Dropdown>
            )}
            {CHANNEL_NOTE[active] && <Caption1 className={s.sub}>{CHANNEL_NOTE[active]}</Caption1>}
            {/* Picking a channel sets OmniRoute's model; it only answers once
                OmniRoute is the active provider, so say so instead of letting
                the choice look like it took effect. */}
            {!isActive && <Caption1 className={s.warn}>OmniRoute isn't the active provider, so this applies once you switch to it.</Caption1>}
          </>
        )}
        {running && !empty && !hasProfile && (
          <Caption1 className={s.sub}>Add OmniRoute as a gateway provider below to route turns through it.</Caption1>
        )}
        {error && (
          <MessageBar intent="error">
            <MessageBarBody>{error}</MessageBarBody>
          </MessageBar>
        )}
      </Card>
      <GuideInline slug="choosing-a-provider" label="Gateway or local — which do I want?" />
    </Section>
  );
}
