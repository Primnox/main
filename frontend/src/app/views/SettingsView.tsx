import { useEffect, useState } from 'react';
import { Body1, Button, Card, Link, MessageBar, MessageBarBody, Switch, Tab, TabList, Text, Title1, Title2, Title3, makeStyles, tokens } from '@fluentui/react-components';
import {
  CheckmarkCircleFilled,
  CheckmarkRegular,
  DesktopRegular,
  LinkRegular,
  WeatherMoonRegular,
  WeatherSunnyRegular,
} from '@fluentui/react-icons';
import { PrimnoxMark, useThemeMode, type ThemeMode } from '@primnox/ui';
import { api } from '../../lib/crs';
import { MOCK_INTEGRATIONS } from '../mock-data';

// Memory itself (what's remembered) moved to its own rail destination —
// this tab list only holds the on/off preference for whether Primnox
// remembers at all (see the Privacy & Security tab below).
const TABS = ['General', 'Appearance', 'Models', 'Tools & Integrations', 'Privacy & Security', 'Account', 'Billing', 'About'] as const;
type SettingsTab = (typeof TABS)[number];

interface ModelProfile {
  name: string;
  model: string;
  active: boolean;
}

const THEME_OPTIONS: { mode: ThemeMode; label: string; icon: React.ReactElement }[] = [
  { mode: 'system', label: 'System', icon: <DesktopRegular fontSize={28} /> },
  { mode: 'light', label: 'Light', icon: <WeatherSunnyRegular fontSize={28} /> },
  { mode: 'dark', label: 'Dark', icon: <WeatherMoonRegular fontSize={28} /> },
];

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%' },
  nav: { width: '220px', flex: 'none', padding: tokens.spacingHorizontalM, borderRight: `1px solid ${tokens.colorNeutralStroke1}` },
  body: { flex: 1, minWidth: 0, padding: tokens.spacingHorizontalXXL, overflowY: 'auto' },
  row: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: `${tokens.spacingVerticalM} 0`,
    borderTop: `1px solid ${tokens.colorNeutralStroke2}`,
  },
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
  // Card handles padding/radius/background/border itself; these only add the
  // row's own alignment. `orientation="horizontal"` on the Card is what makes
  // it a row — Card defaults to vertical, which is where its flex-direction
  // comes from.
  modelRow: {
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: tokens.spacingVerticalS,
  },
  integrationCard: {
    alignItems: 'center',
    marginBottom: tokens.spacingVerticalS,
  },
  integrationLogo: { width: '24px', height: '24px', flex: 'none' },
  integrationName: { flex: 1 },
  integrationStatus: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXXS,
    fontSize: tokens.fontSizeBase200,
    color: tokens.colorPaletteGreenForeground1,
  },
  planHeader: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, marginBottom: tokens.spacingVerticalL },
  planCard: {
    padding: tokens.spacingHorizontalL,
    marginBottom: tokens.spacingVerticalL,
  },
  planFeatures: {
    listStyle: 'none',
    margin: `${tokens.spacingVerticalM} 0 0`,
    padding: 0,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
  },
  planFeature: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS, color: tokens.colorNeutralForeground2 },
  usage: { marginTop: tokens.spacingVerticalM },
  usageBar: {
    height: '6px',
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorNeutralBackground3,
    overflow: 'hidden',
    marginTop: tokens.spacingVerticalXS,
  },
  usageFill: {
    height: '100%',
    backgroundColor: tokens.colorBrandBackground,
  },
  about: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, alignItems: 'flex-start' },
  credit: { color: tokens.colorNeutralForeground3, marginTop: tokens.spacingVerticalL },
});

function UsageMeter({ label, used, total }: { label: string; used: number; total: number }) {
  const styles = useStyles();
  const pct = Math.min(100, Math.round((used / total) * 100));
  return (
    <div className={styles.usage}>
      <Text size={200} style={{ color: tokens.colorNeutralForeground3 }}>
        {label} — {used} / {total}
      </Text>
      <div className={styles.usageBar}>
        <div className={styles.usageFill} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function SettingsView() {
  const styles = useStyles();
  const [tab, setTab] = useState<SettingsTab>('General');
  const { mode, setMode } = useThemeMode();
  const [profiles, setProfiles] = useState<ModelProfile[]>([]);
  const [busyModel, setBusyModel] = useState<string | null>(null);

  /* null until the stored value is read — the switch stays disabled rather
     than rendering a default that might contradict what the backend has. */
  const [mirrorOn, setMirrorOn] = useState<boolean | null>(null);
  const [mirrorBusy, setMirrorBusy] = useState(false);
  const [mirrorError, setMirrorError] = useState<string | null>(null);

  useEffect(() => {
    if (tab !== 'Privacy & Security' || mirrorOn !== null) return;
    api
      .settings()
      .then((s) => setMirrorOn(s.stored?.['privacy.mirror_enabled'] === 'on'))
      .catch(() => setMirrorError('Could not read the current privacy setting.'));
  }, [tab, mirrorOn]);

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

  const refreshModels = async () => {
    try {
      const { profiles: list } = await api.models();
      setProfiles((list ?? []) as ModelProfile[]);
    } catch {
      setProfiles([]);
    }
  };

  useEffect(() => {
    if (tab === 'Models' && profiles.length === 0) refreshModels();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab]);

  const activateModel = async (name: string) => {
    setBusyModel(name);
    try {
      await api.activateModel(name);
      await refreshModels();
    } finally {
      setBusyModel(null);
    }
  };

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
            <div className={styles.row}>
              <div>
                <Text weight="semibold">Language</Text>
                <br />
                <Text size={200} style={{ color: tokens.colorNeutralForeground3 }}>
                  English
                </Text>
              </div>
            </div>
          </>
        )}

        {tab === 'Appearance' && (
          <>
            <Title2>Appearance</Title2>
            <Body1 style={{ color: tokens.colorNeutralForeground3, display: 'block', marginTop: tokens.spacingVerticalXS }}>
              Choose how Primnox looks. System follows your OS setting.
            </Body1>
            <div className={styles.themeCards}>
              {THEME_OPTIONS.map((opt) => (
                <button
                  key={opt.mode}
                  type="button"
                  className={`${styles.themeCard} ${mode === opt.mode ? styles.themeCardActive : ''}`}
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
            <Body1 style={{ color: tokens.colorNeutralForeground3, display: 'block', marginTop: tokens.spacingVerticalXS, marginBottom: tokens.spacingVerticalL }}>
              Choose which model handles new messages.
            </Body1>
            {profiles.length === 0 && (
              <Text style={{ color: tokens.colorNeutralForeground3 }}>No model profiles reported by the backend.</Text>
            )}
            {profiles.map((p) => (
              <Card key={p.name} orientation="horizontal" className={styles.modelRow}>
                <div>
                  <Text weight="semibold">{p.name}</Text>
                  <br />
                  <Text size={200} style={{ color: tokens.colorNeutralForeground3 }}>
                    {p.model}
                  </Text>
                </div>
                {p.active ? (
                  <span className={styles.integrationStatus}>
                    <CheckmarkCircleFilled fontSize={14} />
                    Active
                  </span>
                ) : (
                  <Button appearance="outline" size="small" disabled={busyModel === p.name} onClick={() => activateModel(p.name)}>
                    Set active
                  </Button>
                )}
              </Card>
            ))}
          </>
        )}

        {tab === 'Tools & Integrations' && (
          <>
            <Title2>Tools & Integrations</Title2>
            <Body1 style={{ color: tokens.colorNeutralForeground3, display: 'block', marginTop: tokens.spacingVerticalXS, marginBottom: tokens.spacingVerticalL }}>
              Connect your tools. Primnox reads what you allow, nothing more.
            </Body1>
            {MOCK_INTEGRATIONS.map((i) => (
              <Card key={i.id} orientation="horizontal" className={styles.integrationCard}>
                <img src={i.icon} alt="" aria-hidden="true" className={styles.integrationLogo} />
                <Text weight="semibold" className={styles.integrationName}>
                  {i.name}
                </Text>
                {i.connected ? (
                  <span className={styles.integrationStatus}>
                    <CheckmarkCircleFilled fontSize={14} />
                    Connected
                  </span>
                ) : (
                  <Button appearance="outline" icon={<LinkRegular />} size="small">
                    Connect
                  </Button>
                )}
              </Card>
            ))}
          </>
        )}

        {tab === 'Privacy & Security' && (
          <>
            <Title2>Privacy & Security</Title2>
            {/* One real control, not three decorative ones. This tab used to
                show "Save conversation history", "Allow memory" and "Allow
                file access" as switches wired to nothing — privacy theatre,
                which is worse than an empty tab. privacy.mirror_enabled is
                the setting the backend actually has. */}
            <div className={styles.row}>
              <div>
                <Text weight="semibold">Privacy Mirror</Text>
                <br />
                <Text size={200} style={{ color: tokens.colorNeutralForeground3 }}>
                  Replace personal details with placeholders before a turn leaves this device. Only turns that go
                  to a cloud model or a gateway are scrubbed — a model running on this machine is never sent
                  anything to replace. What was replaced appears in the turn itself, while that turn is on screen;
                  the map of real values is never written to disk, so it cannot be shown again later.
                </Text>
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
          </>
        )}

        {tab === 'Account' && (
          <>
            <Title2>Account</Title2>
            <div className={styles.row}>
              <Text weight="semibold">Aniketh Pani</Text>
              <Text style={{ color: tokens.colorNeutralForeground3 }}>panianiketh@gmail.com</Text>
            </div>
            <div className={styles.row}>
              <Text weight="semibold">Sign out</Text>
              <Button appearance="outline" size="small">
                Sign out
              </Button>
            </div>
          </>
        )}

        {tab === 'Billing' && (
          <>
            <Title2>Billing</Title2>
            <Card className={styles.planCard}>
              <div className={styles.planHeader}>
                <PrimnoxMark size={24} />
                <Text weight="semibold" size={400}>
                  Free plan
                </Text>
              </div>
              <ul className={styles.planFeatures}>
                <li className={styles.planFeature}>
                  <CheckmarkRegular fontSize={16} />
                  <Text size={200}>Access to Primnox 1</Text>
                </li>
                <li className={styles.planFeature}>
                  <CheckmarkRegular fontSize={16} />
                  <Text size={200}>Limited file uploads</Text>
                </li>
                <li className={styles.planFeature}>
                  <CheckmarkRegular fontSize={16} />
                  <Text size={200}>Basic memory</Text>
                </li>
                <li className={styles.planFeature}>
                  <CheckmarkRegular fontSize={16} />
                  <Text size={200}>Community support</Text>
                </li>
              </ul>
              <UsageMeter label="Messages this month" used={234} total={500} />
              <UsageMeter label="Files" used={12} total={50} />
              <UsageMeter label="Image generations" used={3} total={20} />
              <Button appearance="primary" style={{ marginTop: tokens.spacingVerticalL }}>
                Upgrade to Pro
              </Button>
            </Card>
            <div className={styles.row}>
              <Text weight="semibold">Manage subscription</Text>
              <Button appearance="outline" size="small">
                Manage
              </Button>
            </div>
          </>
        )}

        {tab === 'About' && (
          <div className={styles.about}>
            <PrimnoxMark size={32} />
            <Title1>Primnox</Title1>
            <Text style={{ color: tokens.colorNeutralForeground3 }}>Think. Create. Explore.</Text>
            <Text size={200} style={{ color: tokens.colorNeutralForeground3, marginTop: tokens.spacingVerticalM }}>
              Version 2.0.0-alpha
            </Text>
            {/* Required by Icons8's free tier for the service logos in
                Tools & Integrations — see public/integrations/README.md. */}
            <Text size={200} className={styles.credit}>
              Service icons by{' '}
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
