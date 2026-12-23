/* Settings › Account › Signed-in devices: every phone, browser and PC signed in to this account, and
 * signing any of them out. For everyone, in the desktop app and in Primnox Web alike: both ask
 * /web/devices (the PC's backend, account/admin_proxy.py; the web engine, web/devices.ts), which asks
 * Primnox's server (web/server/src/devices.ts). A device signed out here stops working within a minute. */

import { useCallback, useEffect, useState } from 'react';
import { Badge, Button, Caption1, MessageBar, MessageBarBody, Text, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxDesktop, PnxGlobe, PnxPhone } from '@primnox/ui';
import { API, errorText } from '../../lib/crs';
import type { Device } from '../../web/devices';
import { CouldntLoad } from '../CouldntLoad';
import { Section, useSettingsStyles } from './shared';

const useStyles = makeStyles({
  list: {
    display: 'flex',
    flexDirection: 'column',
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    overflow: 'hidden',
  },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}`,
    minHeight: '56px',
  },
  divided: { borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}` },
  icon: {
    flexShrink: 0,
    display: 'grid',
    placeItems: 'center',
    width: '36px',
    height: '36px',
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground2,
  },
  text: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '2px' },
  nameLine: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, minWidth: 0 },
  sub: { color: tokens.colorNeutralForeground3 },
  foot: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalM, marginTop: tokens.spacingVerticalM },
});

/** "just now", "5 min ago", "3 h ago", "2 days ago", then a date. */
export function ago(iso: string | null, now = Date.now()): string {
  if (!iso) return 'a while ago';
  const ms = now - new Date(iso).getTime();
  if (ms < 60_000) return 'just now';
  if (ms < 3_600_000) return `${Math.round(ms / 60_000)} min ago`;
  if (ms < 86_400_000) return `${Math.round(ms / 3_600_000)} h ago`;
  if (ms < 7 * 86_400_000) {
    const d = Math.round(ms / 86_400_000);
    return d === 1 ? 'yesterday' : `${d} days ago`;
  }
  return new Date(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
}

const onPhone = (d: Device) => /Android|iPhone|iPad/.test(d.name);

async function ask<T>(method: string, path: string): Promise<T> {
  const r = await fetch(`${API}${path}`, { method });
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    const said = typeof j?.detail === 'string' ? j.detail : j?.detail?.message;
    throw new Error(said || 'That didn’t work. Try again.');
  }
  return j as T;
}

export function DevicesSection() {
  const s = useSettingsStyles();
  const styles = useStyles();
  const [devices, setDevices] = useState<Device[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirmAll, setConfirmAll] = useState(false);
  const [note, setNote] = useState<string | null>(null);

  const load = useCallback(() => {
    ask<{ devices: Device[] }>('GET', '/web/devices').then(
      (r) => {
        setDevices(r.devices);
        setError(null);
      },
      (e: unknown) => setError(errorText(e)),
    );
  }, []);
  useEffect(load, [load]);

  const signOut = (d: Device) => {
    setBusy(d.id);
    setNote(null);
    ask('DELETE', `/web/devices/${encodeURIComponent(d.id)}`)
      .then(() => {
        setDevices((list) => list?.filter((x) => x.id !== d.id) ?? null);
        setNote(`${d.name} is signed out. It stops working within a minute and asks to sign in again.`);
      }, (e: unknown) => setError(errorText(e)))
      .finally(() => setBusy(null));
  };

  const signOutOthers = () => {
    setBusy('others');
    setNote(null);
    ask<{ signed_out: number }>('POST', '/web/devices/sign-out-others')
      .then((r) => {
        setDevices((list) => list?.filter((x) => x.this_device) ?? null);
        setNote(r.signed_out === 1 ? 'One other device is signed out.' : `${r.signed_out} other devices are signed out.`);
      }, (e: unknown) => setError(errorText(e)))
      .finally(() => {
        setBusy(null);
        setConfirmAll(false);
      });
  };

  const others = devices?.filter((d) => !d.this_device).length ?? 0;

  return (
    <Section title="Signed-in devices" lead="Every phone, browser and computer signed in to this account. Sign out any you don’t use or don’t recognise.">
      {error && !devices && <CouldntLoad what="your devices" error={error} retry={load} />}
      {error && devices && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {note && (
        <MessageBar intent="success" layout="multiline">
          <MessageBarBody>{note}</MessageBarBody>
        </MessageBar>
      )}
      {!devices && !error && <Caption1 className={s.lead}>Loading…</Caption1>}
      {devices && (
        <div className={styles.list} role="list" aria-label="Signed-in devices">
          {devices.map((d, i) => (
            <div key={d.id} role="listitem" className={mergeClasses(styles.row, i > 0 && styles.divided)}>
              <span className={styles.icon} aria-hidden="true">
                {d.kind === 'desktop' ? <PnxDesktop /> : onPhone(d) ? <PnxPhone /> : <PnxGlobe />}
              </span>
              <div className={styles.text}>
                <div className={styles.nameLine}>
                  <Text weight="semibold" truncate wrap={false} title={d.name}>
                    {d.name}
                  </Text>
                  {d.this_device && (
                    <Badge appearance="tint" color="brand" size="small">
                      This device
                    </Badge>
                  )}
                </div>
                <Caption1 className={styles.sub}>
                  {d.this_device ? 'In use now' : `Last used ${ago(d.last_used_at)}`} · signed in {ago(d.signed_in_at)}
                </Caption1>
              </div>
              {!d.this_device && (
                <Button size="small" disabled={busy !== null} onClick={() => signOut(d)} aria-label={`Sign out ${d.name}`}>
                  {busy === d.id ? 'Signing out…' : 'Sign out'}
                </Button>
              )}
            </div>
          ))}
        </div>
      )}
      {others > 0 && (
        <div className={styles.foot}>
          {confirmAll ? (
            <>
              <Caption1>
                Sign out {others === 1 ? 'the other device' : `all ${others} other devices`}? This one stays signed in.
              </Caption1>
              <Button appearance="primary" size="small" disabled={busy !== null} onClick={signOutOthers}>
                {busy === 'others' ? 'Signing out…' : 'Sign them out'}
              </Button>
              <Button size="small" disabled={busy !== null} onClick={() => setConfirmAll(false)}>
                Keep them
              </Button>
            </>
          ) : (
            <Button size="small" disabled={busy !== null} onClick={() => setConfirmAll(true)}>
              Sign out everywhere else
            </Button>
          )}
        </div>
      )}
    </Section>
  );
}
