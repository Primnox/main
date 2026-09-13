import { useState } from 'react';
import { Button, Card, Switch, Tab, TabList, Text, Title2, Title3, makeStyles, tokens } from '@fluentui/react-components';
import { CheckmarkCircleFilled, LinkRegular } from '@fluentui/react-icons';
import { MOCK_INTEGRATIONS } from '../mock-data';

// Memory itself (what's remembered) moved to its own rail destination —
// this tab list only holds the on/off preference for whether Primnox
// remembers at all (see the Privacy tab below).
const TABS = ['General', 'AI', 'Privacy', 'Integrations', 'Account', 'Billing'] as const;
type SettingsTab = (typeof TABS)[number];

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%' },
  nav: { width: '200px', flex: 'none', padding: tokens.spacingHorizontalM, borderRight: `1px solid ${tokens.colorNeutralStroke1}` },
  body: { flex: 1, minWidth: 0, padding: tokens.spacingHorizontalXXL, overflowY: 'auto' },
  row: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: `${tokens.spacingVerticalM} 0`,
    borderTop: `1px solid ${tokens.colorNeutralStroke2}`,
  },
  integrationCard: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: tokens.spacingHorizontalM,
    marginBottom: tokens.spacingVerticalS,
  },
  integrationStatus: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalXXS,
    fontSize: tokens.fontSizeBase200,
    color: tokens.colorPaletteGreenForeground1,
  },
  planCard: {
    padding: tokens.spacingHorizontalL,
    marginBottom: tokens.spacingVerticalL,
  },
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
});

export function SettingsView() {
  const styles = useStyles();
  const [tab, setTab] = useState<SettingsTab>('General');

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
            <div className={styles.row}>
              <div>
                <Text weight="semibold">Theme</Text>
                <br />
                <Text size={200} style={{ color: tokens.colorNeutralForeground3 }}>
                  Dark
                </Text>
              </div>
            </div>
          </>
        )}

        {tab === 'AI' && (
          <>
            <Title2>AI</Title2>
            <div className={styles.row}>
              <Text weight="semibold">Default model</Text>
              <Text style={{ color: tokens.colorNeutralForeground3 }}>Auto (Recommended)</Text>
            </div>
            <div className={styles.row}>
              <Text weight="semibold">Response length</Text>
              <Text style={{ color: tokens.colorNeutralForeground3 }}>Balanced</Text>
            </div>
          </>
        )}

        {tab === 'Privacy' && (
          <>
            <Title2>Privacy & Data</Title2>
            <div className={styles.row}>
              <Text weight="semibold">Save conversation history</Text>
              <Switch defaultChecked />
            </div>
            <div className={styles.row}>
              <Text weight="semibold">Allow memory</Text>
              <Switch defaultChecked />
            </div>
            <div className={styles.row}>
              <Text weight="semibold">Allow file access</Text>
              <Switch defaultChecked />
            </div>
          </>
        )}

        {tab === 'Integrations' && (
          <>
            <Title2>Integrations</Title2>
            <Text
              style={{
                color: tokens.colorNeutralForeground3,
                display: 'block',
                marginTop: tokens.spacingVerticalXS,
                marginBottom: tokens.spacingVerticalL,
              }}
            >
              Connect your tools. Primnox reads what you allow, nothing more.
            </Text>
            {MOCK_INTEGRATIONS.map((i) => (
              <Card key={i.id} className={styles.integrationCard}>
                <Text weight="semibold">{i.name}</Text>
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
              <Text weight="semibold" size={400}>
                Free plan
              </Text>
              <div style={{ marginTop: tokens.spacingVerticalM }}>
                <Text size={200} style={{ color: tokens.colorNeutralForeground3 }}>
                  Messages this month — 234 / 500
                </Text>
                <div className={styles.usageBar}>
                  <div className={styles.usageFill} style={{ width: '47%' }} />
                </div>
              </div>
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
      </div>
    </div>
  );
}
