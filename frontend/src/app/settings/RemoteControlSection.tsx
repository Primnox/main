/* Settings › Account › Remote control, on the PC: let Primnox Web use this PC.
 *
 * On, the PC keeps a connection to Primnox Web's server, and a browser signed
 * in to the same account can open it (backend remote/). There is nothing to
 * pair: the account decides who, this switch decides whether. Seen from a
 * browser that is using the PC, the section only says so: the switch is the
 * one thing a remote browser may never touch (remote/policy.py). */
import { useEffect, useState } from 'react';
import { Button, Caption1, Input, MessageBar, MessageBarBody, Switch, Text, makeStyles, tokens } from '@fluentui/react-components';
import { api, friendlyError, type RemoteControl } from '../../lib/crs';
import { IS_REMOTE } from '../../lib/platform';
import { Section, StatusDot, useSettingsStyles, type Tone } from './shared';

const useStyles = makeStyles({
  rows: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, marginTop: tokens.spacingVerticalM },
  status: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  name: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  nameInput: { minWidth: '220px', maxWidth: '320px', flexGrow: 1 },
});

/** What the connection is doing, in words, and the dot beside it. */
export function describe(r: RemoteControl): { tone: Tone; text: string } {
  const c = r.connection;
  if (!r.enabled) return { tone: 'idle', text: 'Off. Primnox Web can’t see this PC.' };
  if (c.state === 'online') {
    const n = c.browsers_connected;
    return {
      tone: 'ok',
      text: n
        ? `On. ${n === 1 ? 'One browser is' : `${n} browsers are`} using this PC now.`
        : 'On. Open Primnox Web, signed in to this account, to use this PC.',
    };
  }
  if (c.state === 'signed_out') return { tone: 'bad', text: c.error ?? 'Sign in to your Primnox account on this PC to use it from Primnox Web.' };
  return { tone: 'warn', text: c.error ?? 'Connecting to Primnox Web…' };
}

export function RemoteControlSection() {
  const s = useSettingsStyles();
  const styles = useStyles();
  const [r, setR] = useState<RemoteControl | null>(null);
  const [name, setName] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (IS_REMOTE) return;
    let live = true;
    const load = () =>
      api
        .remoteControl()
        .then((v) => {
          if (!live) return;
          setR(v);
          setName((was) => was || v.name);
        })
        .catch(() => undefined);
    void load();
    // The connection changes on its own (Wi-Fi, sleep, a browser joining), so it is read again while open.
    const timer = setInterval(load, 4000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, []);

  if (IS_REMOTE) {
    return (
      <Section title="Remote control" lead="You’re using this PC from Primnox Web. Its account, backup, encryption and remote control itself can only be changed on the PC." />
    );
  }
  if (!r) return null;

  const act = (p: Promise<RemoteControl>) => {
    setBusy(true);
    setError(null);
    p.then((v) => {
      setR(v);
      setName(v.name);
    })
      .catch((e) => setError(friendlyError(e)))
      .finally(() => setBusy(false));
  };

  const said = describe(r);
  return (
    <Section
      title="Remote control"
      lead="Use this PC from Primnox Web, in any browser signed in to this same account: its chats, Code sessions and models, all running here. What goes between them is encrypted end to end."
      control={
        <Switch
          checked={r.enabled}
          disabled={busy || (!r.enabled && !r.signed_in)}
          onChange={(_, d) => act(api.setRemoteControl(d.checked))}
          aria-label="Use this PC from Primnox Web"
        />
      }
    >
      <div className={styles.rows}>
        {!r.signed_in && !r.enabled && (
          <Caption1 className={s.sub}>Sign in to your Primnox account above first: Primnox Web finds this PC through it.</Caption1>
        )}
        {(r.enabled || r.signed_in) && (
          <div className={styles.status} role="status">
            <StatusDot tone={said.tone} />
            <Text>{said.text}</Text>
            {r.enabled && r.connection.browsers_connected > 0 && (
              <Button size="small" disabled={busy} onClick={() => act(api.disconnectRemoteBrowsers())}>
                Disconnect them
              </Button>
            )}
          </div>
        )}
        <div className={styles.name}>
          <Input
            className={styles.nameInput}
            value={name}
            maxLength={60}
            onChange={(_, d) => setName(d.value)}
            aria-label="This PC’s name in Primnox Web"
            placeholder="This PC’s name"
          />
          <Button disabled={busy || name.trim() === r.name} onClick={() => act(api.renameRemotePc(name))}>
            Rename
          </Button>
        </div>
        <Caption1 className={s.sub}>
          The name Primnox Web shows for this PC. Permissions still ask before Primnox runs a command or controls a window,
          in the browser you’re using. Your account, backup and encryption can only be changed here.
        </Caption1>
        {error && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{error}</MessageBarBody>
          </MessageBar>
        )}
      </div>
    </Section>
  );
}
