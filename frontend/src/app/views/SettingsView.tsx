import { useEffect, useMemo, useState } from 'react';
import {
  Badge,
  Body1,
  Button,
  Caption1,
  Card,
  Link,
  MessageBar,
  MessageBarBody,
  SearchBox,
  Spinner,
  Switch,
  Tab,
  TabList,
  Text,
  Title1,
  Title2,
  Title3,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  CheckmarkCircleFilled,
  CheckmarkRegular,
  DesktopRegular,
  DismissCircleFilled,
  WeatherMoonRegular,
  WeatherSunnyRegular,
} from '@fluentui/react-icons';
import { PrimnoxMark, onDeviceFor, useThemeMode, type ThemeMode } from '@primnox/ui';
import { API, api, type ConnectionTest, type ToolSpec } from '../../lib/crs';

/* Every tab here reads or writes something the backend actually has.
 *
 * Billing and the integration list were removed rather than kept as
 * decoration: there is no plan, usage meter or OAuth connection anywhere in
 * the backend, and a "Google Drive — Connected" row that nothing connects is
 * the same privacy theatre the old Privacy tab was cleared of. Tools lists what
 * the model can genuinely call, straight from GET /tools.
 */
const TABS = ['General', 'Appearance', 'Models', 'Tools', 'Privacy & Security', 'About'] as const;
type SettingsTab = (typeof TABS)[number];

interface ModelProfile {
  name: string;
  model: string;
  kind: string;
  base_url: string;
  active: boolean;
  has_key?: boolean;
}

type Health = {
  ok: boolean;
  crs: string;
  model?: { provider: string; model: string; local: boolean; base_url: string };
  sandbox?: string;
  node?: boolean;
};

const THEME_OPTIONS: { mode: ThemeMode; label: string; icon: React.ReactElement }[] = [
  { mode: 'system', label: 'System', icon: <DesktopRegular fontSize={28} /> },
  { mode: 'light', label: 'Light', icon: <WeatherSunnyRegular fontSize={28} /> },
  { mode: 'dark', label: 'Dark', icon: <WeatherMoonRegular fontSize={28} /> },
];

const DANGER_COLOR: Record<string, 'success' | 'warning' | 'danger' | 'informative'> = {
  low: 'success',
  medium: 'warning',
  high: 'danger',
};

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%' },
  nav: { width: '220px', flex: 'none', padding: tokens.spacingHorizontalM, borderRight: `1px solid ${tokens.colorNeutralStroke1}` },
  body: { flex: 1, minWidth: 0, padding: tokens.spacingHorizontalXXL, overflowY: 'auto', maxWidth: '920px' },
  lead: { color: tokens.colorNeutralForeground3, display: 'block', marginTop: tokens.spacingVerticalXS, marginBottom: tokens.spacingVerticalL },
  row: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: tokens.spacingHorizontalL,
    padding: `${tokens.spacingVerticalM} 0`,
    borderTop: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  rowText: { minWidth: 0 },
  sub: { color: tokens.colorNeutralForeground3 },
  themeCards: { display: 'flex', gap: tokens.spacingHorizontalM, marginTop: tokens.spacingVerticalL },
  themeCard: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    gap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalL,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThick} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
    cursor: 'pointer',
    color: tokens.colorNeutralForeground2,
    ':hover': { border: `${tokens.strokeWidthThick} solid ${tokens.colorNeutralStroke1Hover}` },
  },
  themeCardActive: {
    border: `${tokens.strokeWidthThick} solid ${tokens.colorBrandStroke1}`,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorNeutralForeground1,
  },
  // `orientation="horizontal"` on the Card is what makes it a row — Card
  // defaults to vertical. These only add the row's own alignment.
  cardRow: { alignItems: 'center', marginBottom: tokens.spacingVerticalS },
  cardMain: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  cardActions: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flex: 'none' },
  titleLine: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  status: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS, fontSize: tokens.fontSizeBase200 },
  ok: { color: tokens.colorPaletteGreenForeground1 },
  bad: { color: tokens.colorPaletteRedForeground1 },
  mono: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200 },
  toolDescription: {
    color: tokens.colorNeutralForeground3,
    display: '-webkit-box',
    WebkitLineClamp: 2,
    WebkitBoxOrient: 'vertical',
    overflow: 'hidden',
  },
  toolbar: { display: 'flex', gap: tokens.spacingHorizontalM, alignItems: 'center', marginBottom: tokens.spacingVerticalM },
  about: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, alignItems: 'flex-start' },
  credit: { color: tokens.colorNeutralForeground3, marginTop: tokens.spacingVerticalL },
});

export function SettingsView() {
  const styles = useStyles();
  const [tab, setTab] = useState<SettingsTab>('General');
  const { mode, setMode } = useThemeMode();

  const [health, setHealth] = useState<Health | null>(null);
  const [healthError, setHealthError] = useState(false);

  const [profiles, setProfiles] = useState<ModelProfile[] | null>(null);
  const [busyModel, setBusyModel] = useState<string | null>(null);
  const [tests, setTests] = useState<Record<string, ConnectionTest | 'running'>>({});
  const [modelError, setModelError] = useState<string | null>(null);

  const [tools, setTools] = useState<ToolSpec[] | null>(null);
  const [toolQuery, setToolQuery] = useState('');

  /* null until the stored value is read — the switch stays disabled rather
     than rendering a default that might contradict what the backend has. */
  const [mirrorOn, setMirrorOn] = useState<boolean | null>(null);
  const [mirrorBusy, setMirrorBusy] = useState(false);
  const [mirrorError, setMirrorError] = useState<string | null>(null);
  const [vault, setVault] = useState<{ enabled: boolean; locked: boolean } | null>(null);

  useEffect(() => {
    if ((tab === 'General' || tab === 'About') && !health) {
      api
        .health()
        .then((h) => {
          setHealth(h);
          setHealthError(false);
        })
        .catch(() => setHealthError(true));
    }
    if (tab === 'Models' && profiles === null) refreshModels();
    if (tab === 'Tools' && tools === null) {
      api
        .tools()
        .then((d) => setTools([...(d.tools ?? [])].sort((a, b) => a.name.localeCompare(b.name))))
        .catch(() => setTools([]));
    }
    if (tab === 'Privacy & Security') {
      if (mirrorOn === null) {
        api
          .settings()
          .then((s) => setMirrorOn(s.stored?.['privacy.mirror_enabled'] === 'on'))
          .catch(() => setMirrorError('Could not read the current privacy setting.'));
      }
      if (!vault) {
        fetch(`${API}/vault`)
          .then((r) => r.json())
          .then(setVault)
          .catch(() => setVault(null));
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  const setMirror = async (next: boolean) => {
    setMirrorBusy(true);
    setMirrorError(null);
    try {
      const res = await api.writeSettings({ 'privacy.mirror_enabled': next ? 'on' : 'off' });
      // A rejected key comes back in the response rather than as an error, so
      // not checking it would leave the switch showing a change the backend
      // refused — the exact failure this control must never have.
      if (res?.rejected?.['privacy.mirror_enabled']) {
        throw new Error(res.rejected['privacy.mirror_enabled']);
      }
      setMirrorOn(next);
    } catch {
      // Leaving the switch where it was matters more than usual here: showing
      // it as off when the backend still has it on would misreport what is
      // actually protecting the user.
      setMirrorError('Could not change that. The setting is unchanged.');
    } finally {
      setMirrorBusy(false);
    }
  };

  async function refreshModels() {
    try {
      const { profiles: list } = await api.models();
      setProfiles((list ?? []) as ModelProfile[]);
    } catch (e) {
      setProfiles([]);
      setModelError(e instanceof Error ? e.message : 'Could not read model profiles.');
    }
  }

  const activateModel = async (name: string) => {
    setBusyModel(name);
    setModelError(null);
    try {
      await api.activateModel(name);
      await refreshModels();
    } catch (e) {
      setModelError(e instanceof Error ? `Could not switch to ${name}: ${e.message}` : `Could not switch to ${name}.`);
    } finally {
      setBusyModel(null);
    }
  };

  /* Probes the saved endpoint and key without changing anything, so a wrong
     credential is found here rather than as a failed turn. */
  const testModel = async (name: string) => {
    setTests((t) => ({ ...t, [name]: 'running' }));
    try {
      const result = await api.testProfile(name);
      setTests((t) => ({ ...t, [name]: result }));
    } catch (e) {
      setTests((t) => ({
        ...t,
        [name]: { ok: false, reason: 'error', error: e instanceof Error ? e.message : 'failed', latency_ms: 0, models: [], status: null },
      }));
    }
  };

  const shownTools = useMemo(() => {
    const q = toolQuery.trim().toLowerCase();
    return (tools ?? []).filter((t) => !q || t.name.toLowerCase().includes(q) || t.description.toLowerCase().includes(q));
  }, [tools, toolQuery]);

  return (
    <div className={styles.root}>
      <div className={styles.nav}>
        <Title3>Settings</Title3>
        <TabList
          vertical
          selectedValue={tab}
          onTabSelect={(_, data) => setTab(data.value as SettingsTab)}
          style={{ marginTop: tokens.spacingVerticalM }}
        >
          {TABS.map((t) => (
            <Tab key={t} value={t}>
              {t}
            </Tab>
          ))}
        </TabList>
      </div>

      <div className={styles.body}>
        {tab === 'General' && (
          <>
            <Title2>General</Title2>
            <Body1 className={styles.lead}>The Primnox service running on this device.</Body1>
            <div className={styles.row}>
              <div className={styles.rowText}>
                <Text weight="semibold">Service</Text>
                <br />
                <Caption1 className={styles.sub}>{API}</Caption1>
              </div>
              {health ? (
                <span className={mergeClasses(styles.status, styles.ok)}>
                  <CheckmarkCircleFilled fontSize={14} /> Running · {health.crs}
                </span>
              ) : healthError ? (
                <span className={mergeClasses(styles.status, styles.bad)}>
                  <DismissCircleFilled fontSize={14} /> Not reachable
                </span>
              ) : (
                <Spinner size="tiny" />
              )}
            </div>
            {health?.model && (
              <div className={styles.row}>
                <div className={styles.rowText}>
                  <Text weight="semibold">Answering with</Text>
                  <br />
                  <Caption1 className={styles.sub}>{health.model.base_url}</Caption1>
                </div>
                <Text className={styles.mono}>
                  {health.model.model} {health.model.local ? '· on this device' : ''}
                </Text>
              </div>
            )}
            {health?.sandbox && (
              <div className={styles.row}>
                <div className={styles.rowText}>
                  <Text weight="semibold">Code sandbox</Text>
                  <br />
                  <Caption1 className={styles.sub}>Where Python, Node and shell tools run.</Caption1>
                </div>
                <Text className={styles.mono}>
                  {health.sandbox}
                  {health.node === false ? ' · Node unavailable' : ''}
                </Text>
              </div>
            )}
          </>
        )}

        {tab === 'Appearance' && (
          <>
            <Title2>Appearance</Title2>
            <Body1 className={styles.lead}>Choose how Primnox looks. System follows your OS setting.</Body1>
            <div className={styles.themeCards}>
              {THEME_OPTIONS.map((opt) => (
                <button
                  key={opt.mode}
                  type="button"
                  className={mergeClasses(styles.themeCard, mode === opt.mode && styles.themeCardActive)}
                  onClick={() => setMode(opt.mode)}
                  aria-pressed={mode === opt.mode}
                >
                  {opt.icon}
                  <Text weight="semibold">{opt.label}</Text>
                  {mode === opt.mode && <CheckmarkRegular fontSize={16} />}
                </button>
              ))}
            </div>
          </>
        )}

        {tab === 'Models' && (
          <>
            <Title2>Models</Title2>
            <Body1 className={styles.lead}>
              Choose which model handles new messages. This applies to every conversation, not just the open one.
            </Body1>
            {modelError && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{modelError}</MessageBarBody>
              </MessageBar>
            )}
            {profiles === null && <Spinner size="small" />}
            {profiles?.length === 0 && !modelError && <Text className={styles.sub}>No model profiles are saved.</Text>}
            {profiles?.map((p) => {
              const test = tests[p.name];
              const local = onDeviceFor(p.kind, p.base_url);
              return (
                <Card key={p.name} orientation="horizontal" className={styles.cardRow}>
                  <div className={styles.cardMain}>
                    <div className={styles.titleLine}>
                      <Text weight="semibold">{p.name}</Text>
                      <Badge appearance="tint" color={local ? 'success' : 'informative'} size="small">
                        {local ? 'On device' : p.kind === 'gateway' ? 'Gateway' : 'Cloud'}
                      </Badge>
                    </div>
                    <Caption1 className={styles.sub}>
                      <span className={styles.mono}>{p.model}</span> · {p.base_url}
                    </Caption1>
                    {test && test !== 'running' && (
                      <Caption1 className={test.ok ? styles.ok : styles.bad}>
                        {test.ok
                          ? `Reachable in ${Math.round(test.latency_ms)} ms${test.models.length ? ` · ${test.models.length} models` : ''}`
                          : `Failed: ${test.error || test.reason}`}
                      </Caption1>
                    )}
                  </div>
                  <div className={styles.cardActions}>
                    <Button appearance="subtle" size="small" disabled={test === 'running'} onClick={() => testModel(p.name)}>
                      {test === 'running' ? <Spinner size="extra-tiny" /> : 'Test'}
                    </Button>
                    {p.active ? (
                      <span className={mergeClasses(styles.status, styles.ok)}>
                        <CheckmarkCircleFilled fontSize={14} />
                        Active
                      </span>
                    ) : (
                      <Button appearance="outline" size="small" disabled={busyModel === p.name} onClick={() => activateModel(p.name)}>
                        Set active
                      </Button>
                    )}
                  </div>
                </Card>
              );
            })}
          </>
        )}

        {tab === 'Tools' && (
          <>
            <Title2>Tools</Title2>
            <Body1 className={styles.lead}>
              Everything the model can call on this device, and how much each one can change.
            </Body1>
            <div className={styles.toolbar}>
              <SearchBox placeholder="Search tools" value={toolQuery} onChange={(_, d) => setToolQuery(d.value)} />
              {tools && (
                <Caption1 className={styles.sub}>
                  {shownTools.length} of {tools.length}
                </Caption1>
              )}
            </div>
            {tools === null && <Spinner size="small" />}
            {shownTools.map((t) => (
              <Card key={t.name} orientation="horizontal" className={styles.cardRow}>
                <div className={styles.cardMain}>
                  <div className={styles.titleLine}>
                    <Text weight="semibold" className={styles.mono}>
                      {t.name}
                    </Text>
                    <Badge appearance="tint" size="small" color={DANGER_COLOR[t.danger] ?? 'informative'}>
                      {t.danger} risk
                    </Badge>
                  </div>
                  <Caption1 className={styles.toolDescription} title={t.description}>
                    {t.description}
                  </Caption1>
                </div>
              </Card>
            ))}
          </>
        )}

        {tab === 'Privacy & Security' && (
          <>
            <Title2>Privacy & Security</Title2>
            <div className={styles.row} style={{ borderTop: 'none' }}>
              <div className={styles.rowText}>
                <Text weight="semibold">Privacy Mirror</Text>
                <br />
                <Caption1 className={styles.sub}>
                  Replace personal details with placeholders before a turn leaves this device. Only turns that go to a
                  cloud model or a gateway are scrubbed — a model running on this machine is never sent anything to
                  replace. What was replaced appears in the turn itself, while that turn is on screen; the map of real
                  values is never written to disk, so it cannot be shown again later.
                </Caption1>
              </div>
              <Switch
                checked={mirrorOn ?? false}
                disabled={mirrorBusy || mirrorOn === null}
                onChange={(_, d) => setMirror(d.checked)}
              />
            </div>
            {mirrorError && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{mirrorError}</MessageBarBody>
              </MessageBar>
            )}
            <div className={styles.row}>
              <div className={styles.rowText}>
                <Text weight="semibold">Encrypted database</Text>
                <br />
                <Caption1 className={styles.sub}>
                  Whether conversations and memory are stored encrypted on disk. Turning it on shows a recovery phrase
                  exactly once that cannot be recovered later; this screen only reports the status for now.
                </Caption1>
              </div>
              {vault ? (
                <Badge appearance="tint" color={vault.enabled ? 'success' : 'informative'}>
                  {vault.enabled ? (vault.locked ? 'On · locked' : 'On') : 'Off'}
                </Badge>
              ) : (
                <Spinner size="tiny" />
              )}
            </div>
          </>
        )}

        {tab === 'About' && (
          <div className={styles.about}>
            <PrimnoxMark size={32} />
            <Title1>Primnox</Title1>
            <Text className={styles.sub}>Think. Create. Explore.</Text>
            <Caption1 className={styles.sub}>
              Version 2.0.0-alpha{health ? ` · ${health.crs}` : ''}
            </Caption1>
            {/* Required by Icons8's free tier for the vendored file-type and
                service icons — see public/filetypes/README.md. */}
            <Text size={200} className={styles.credit}>
              Icons by{' '}
              <Link href="https://icons8.com" target="_blank" rel="noreferrer">
                Icons8
              </Link>
            </Text>
          </div>
        )}
      </div>
    </div>
  );
}
