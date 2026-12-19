import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Badge,
  Body1,
  Button,
  Caption1,
  Card,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Input,
  Link,
  MessageBar,
  MessageBarBody,
  Switch,
  Text,
  Title2,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { GooSpinner, PnxChatMultiple, PnxGlobe, PnxLock } from '@primnox/ui';
import { api, type Integration } from '../../lib/crs';
import { StatusDot, useSettingsStyles } from './shared';
import { isComposing } from '../../lib/keys';
import { IS_REMOTE } from '../../lib/platform';

const LOGOS: Record<string, string[]> = {
  github: ['/integrations/github.png'],
  google: ['/integrations/gmail.png', '/integrations/google-drive.png', '/integrations/google-calendar.png'],
  notion: ['/integrations/notion.png'],
  slack: ['/integrations/slack.png'],
};

const GOOGLE_POLL_MS = 2000;
const GOOGLE_POLL_LIMIT_MS = 10 * 60 * 1000;

const useStyles = makeStyles({
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, marginTop: tokens.spacingVerticalL },
  card: { padding: tokens.spacingHorizontalL, gap: tokens.spacingHorizontalL },
  logos: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS, width: '84px', flex: 'none' },
  logo: { width: '28px', height: '28px' },
  logoSmall: { width: '24px', height: '24px' },
  webLogo: { fontSize: '28px', color: tokens.colorBrandForeground1 },
  reads: { color: tokens.colorNeutralForeground3, maxWidth: '70ch' },
  toolNames: { color: tokens.colorNeutralForeground3, fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase100 },
  error: { color: tokens.colorPaletteRedForeground1 },
  dialog: { maxWidth: '640px', width: 'min(640px, 94vw)' },
  steps: { margin: `${tokens.spacingVerticalS} 0 ${tokens.spacingVerticalM}`, paddingLeft: tokens.spacingHorizontalXL, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  waiting: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  privacy: { display: 'flex', alignItems: 'flex-start', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
});

function Logos({ integration }: { integration: Integration }) {
  const styles = useStyles();
  if (integration.id === 'web') {
    return (
      <span className={styles.logos}>
        <PnxGlobe className={styles.webLogo} />
      </span>
    );
  }
  const logos = LOGOS[integration.id] ?? [];
  // A service without a logo file (Reddit) gets a neutral glyph rather than
  // an empty gap where the others have one.
  if (logos.length === 0) {
    return (
      <span className={styles.logos} aria-hidden="true">
        <PnxChatMultiple className={styles.webLogo} />
      </span>
    );
  }
  return (
    <span className={styles.logos} aria-hidden="true">
      {logos.map((src) => (
        <img key={src} src={src} alt="" className={logos.length > 1 ? styles.logoSmall : styles.logo} />
      ))}
    </span>
  );
}

/* Settings › Integrations: the services Primnox can read, each proven before
 * it is called connected.
 *
 * Nothing here says "Connected" on the frontend's own authority — every badge
 * is the backend's verdict after it called the service with the credential,
 * and a token that stops working mid-conversation turns the badge red here
 * without anyone pressing Test.
 */
export function IntegrationsTab() {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [items, setItems] = useState<Integration[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [connecting, setConnecting] = useState<Integration | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [rowError, setRowError] = useState<Record<string, string>>({});

  const load = useCallback(async () => {
    try {
      const d = await api.integrations();
      setItems(d.integrations ?? []);
      setLoadError(null);
      return d.integrations ?? [];
    } catch (e) {
      setItems((prev) => prev ?? []);
      setLoadError(e instanceof Error ? e.message : String(e));
      return [];
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const replace = (next: Integration) => setItems((list) => (list ?? []).map((i) => (i.id === next.id ? next : i)));

  const act = async (id: string, fn: () => Promise<Integration>) => {
    setBusy(id);
    setRowError((e) => ({ ...e, [id]: '' }));
    try {
      replace(await fn());
    } catch (e) {
      setRowError((errs) => ({ ...errs, [id]: e instanceof Error ? e.message : String(e) }));
    } finally {
      setBusy(null);
    }
  };

  return (
    <>
      <Title2>Integrations</Title2>
      <Caption1 className={s.lead}>
        Services Primnox can read while it answers. Every connection is read-only, is checked with the service before it
        is saved, and keeps its credential in this device's keyring — never in Primnox's database.
      </Caption1>

      {loadError && (
        <MessageBar intent="error">
          <MessageBarBody>Couldn't load integrations: {loadError}</MessageBarBody>
        </MessageBar>
      )}
      {items === null && <GooSpinner size="small" />}

      <div className={mergeClasses('pnx-stagger', styles.list)}>
        {items?.map((it) => {
          const tone = it.status === 'error' ? 'bad' : it.connected ? 'ok' : 'idle';
          const isWeb = it.id === 'web';
          return (
            <Card key={it.id} orientation="horizontal" className={mergeClasses(s.cardRow, styles.card)}>
              <Logos integration={it} />
              <div className={s.cardMain}>
                <div className={s.titleLine}>
                  <Text weight="semibold">{it.name}</Text>
                  <span className={s.status}>
                    <StatusDot tone={tone} />
                    {it.status === 'error'
                      ? 'Needs attention'
                      : it.connected
                        ? isWeb
                          ? `On · ${it.account}`
                          : it.account
                            ? `Connected as ${it.account}`
                            : 'Connected'
                        : isWeb
                          ? 'Off'
                          : 'Not connected'}
                  </span>
                  {it.id === 'github' && it.connected && it.config.token === false && (
                    <Badge appearance="tint" color="informative" size="small">
                      public repositories only
                    </Badge>
                  )}
                </div>
                <Caption1 className={styles.reads}>{it.reads}</Caption1>
                {it.error && <Caption1 className={styles.error}>{it.error}</Caption1>}
                {rowError[it.id] && <Caption1 className={styles.error}>{rowError[it.id]}</Caption1>}
                <Caption1 className={styles.toolNames}>{it.tools.map((t) => t.name).join(' · ')}</Caption1>
              </div>
              <div className={s.cardActions}>
                {busy === it.id && <GooSpinner size="tiny" />}
                {isWeb ? (
                  <>
                    <Button size="small" appearance="subtle" onClick={() => setConnecting(it)} disabled={!it.connected}>
                      {it.config.brave ? 'Search key' : 'Add search key'}
                    </Button>
                    <Switch
                      checked={it.connected}
                      disabled={busy === it.id}
                      aria-label="Let Primnox search and read the web"
                      onChange={(_, d) =>
                        act(it.id, () => (d.checked ? api.connectIntegration(it.id, {}) : api.disconnectIntegration(it.id)))
                      }
                    />
                  </>
                ) : it.connected ? (
                  <>
                    <Button size="small" disabled={busy === it.id} onClick={() => act(it.id, () => api.testIntegration(it.id))}>
                      Test
                    </Button>
                    {it.status === 'error' && (
                      <Button size="small" appearance="primary" onClick={() => setConnecting(it)}>
                        Reconnect
                      </Button>
                    )}
                    <Button
                      size="small"
                      appearance="subtle"
                      disabled={busy === it.id}
                      onClick={() => act(it.id, () => api.disconnectIntegration(it.id))}
                    >
                      Disconnect
                    </Button>
                  </>
                ) : (
                  <Button size="small" appearance="primary" onClick={() => setConnecting(it)}>
                    Connect
                  </Button>
                )}
              </div>
            </Card>
          );
        })}
      </div>

      {connecting && (
        <ConnectDialog
          integration={connecting}
          onClose={() => setConnecting(null)}
          onConnected={(next) => {
            replace(next);
            setConnecting(null);
          }}
          reload={load}
        />
      )}
    </>
  );
}

function ConnectDialog({
  integration,
  onClose,
  onConnected,
  reload,
}: {
  integration: Integration;
  onClose: () => void;
  onConnected: (next: Integration) => void;
  reload: () => Promise<Integration[]>;
}) {
  const styles = useStyles();
  const [values, setValues] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [authUrl, setAuthUrl] = useState<string | null>(null);
  const polling = useRef<number | null>(null);
  const feedback = useRef<HTMLDivElement>(null);
  const isGoogle = integration.auth === 'oauth';

  // The setup steps make this dialog scroll, and the outcome is below them.
  useEffect(() => {
    if (error || authUrl) feedback.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [error, authUrl]);

  useEffect(
    () => () => {
      if (polling.current) window.clearInterval(polling.current);
    },
    [],
  );

  const missing = integration.fields.some((f) => !f.optional && !(values[f.key] ?? '').trim());

  const submit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      if (isGoogle) {
        const { auth_url } = await api.googleAuthorize(values.client_id ?? '', values.client_secret ?? '');
        setAuthUrl(auth_url);
        // The sign-in finishes in the browser, on the backend's own callback
        // page; this dialog learns about it the only way it can — by asking.
        const started = Date.now();
        polling.current = window.setInterval(async () => {
          const list = await reload();
          const google = list.find((i) => i.id === 'google');
          if (google?.connected) {
            window.clearInterval(polling.current!);
            onConnected(google);
          } else if (Date.now() - started > GOOGLE_POLL_LIMIT_MS) {
            window.clearInterval(polling.current!);
            setSubmitting(false);
            setError('No sign-in arrived from Google. Start again when you are ready.');
          }
        }, GOOGLE_POLL_MS);
        return;
      }
      onConnected(await api.connectIntegration(integration.id, values));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setSubmitting(false);
    }
  };

  const isWeb = integration.id === 'web';
  const title = isWeb ? 'Web search key' : `${integration.status === 'error' ? 'Reconnect' : 'Connect'} ${integration.name}`;

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className={styles.dialog}>
        <DialogBody>
          <DialogTitle>{title}</DialogTitle>
          <DialogContent>
            <form
              className={styles.form}
              onSubmit={(e) => {
                e.preventDefault();
                if (!missing && !submitting) submit();
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !isComposing(e) && (e.target as HTMLElement).tagName === 'INPUT') {
                  e.preventDefault();
                  if (!missing && !submitting) submit();
                }
              }}
            >
              <Body1>{integration.reads}</Body1>
              {integration.note && (
                <MessageBar intent="warning" layout="multiline">
                  <MessageBarBody>{integration.note}</MessageBarBody>
                </MessageBar>
              )}
              <div>
                <Text weight="semibold">{isWeb ? 'Optional' : 'Set up'}</Text>
                <ol className={styles.steps}>
                  {integration.setup.map((step) => (
                    <li key={step.text}>
                      <Caption1>
                        {step.text}{' '}
                        {step.url && (
                          <Link href={step.url} target="_blank" rel="noreferrer" title={step.url}>
                            Open
                          </Link>
                        )}
                      </Caption1>
                    </li>
                  ))}
                </ol>
              </div>
              {integration.fields.map((f) => (
                <Field key={f.key} label={f.label} hint={f.help || undefined} required={!f.optional}>
                  <Input
                    type={f.secret ? 'password' : 'text'}
                    placeholder={f.placeholder}
                    value={values[f.key] ?? ''}
                    autoComplete="off"
                    disabled={submitting}
                    onChange={(_, d) => setValues((v) => ({ ...v, [f.key]: d.value }))}
                  />
                </Field>
              ))}
              <span className={styles.privacy}>
                <PnxLock fontSize={16} />
                <Caption1>
                  Stored in this device's keyring after {integration.name} accepts it. Primnox can only read — never send,
                  post or change anything.
                </Caption1>
              </span>
              {authUrl && submitting && (
                <MessageBar intent="info" layout="multiline">
                  <MessageBarBody>
                    <span className={styles.waiting}>
                      <GooSpinner size="tiny" /> Finish signing in in your browser. If it didn't open,{' '}
                      <Link href={authUrl} target="_blank" rel="noreferrer">
                        open the Google sign-in page
                      </Link>
                      .
                    </span>
                  </MessageBarBody>
                </MessageBar>
              )}
              {error && (
                <MessageBar intent="error" layout="multiline">
                  <MessageBarBody>{error}</MessageBarBody>
                </MessageBar>
              )}
              <div ref={feedback} />
            </form>
          </DialogContent>
          {IS_REMOTE && isGoogle && (
            <Caption1>Signing in to Google opens a page on the PC, so connect it there.</Caption1>
          )}
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>
              Cancel
            </Button>
            <Button appearance="primary" disabled={missing || submitting || (IS_REMOTE && isGoogle)} onClick={submit}>
              {submitting && !authUrl ? 'Checking…' : isGoogle ? 'Sign in with Google' : isWeb ? 'Save' : 'Connect'}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
