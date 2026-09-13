import { useState } from 'react';
import { Switch, Tab, TabList, Text, Title2, Title3, makeStyles, tokens } from '@fluentui/react-components';

// Memory itself (what's remembered) moved to its own rail destination —
// this tab list only holds the on/off preference for whether Primnox
// remembers at all (see the Privacy tab below).
const TABS = ['General', 'AI', 'Privacy', 'Account'] as const;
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

        {tab === 'Account' && (
          <>
            <Title2>Account</Title2>
            <div className={styles.row}>
              <Text weight="semibold">Aniketh Pani</Text>
              <Text style={{ color: tokens.colorNeutralForeground3 }}>panianiketh@gmail.com</Text>
            </div>
            <div className={styles.row}>
              <Text weight="semibold">Plan</Text>
              <Text style={{ color: tokens.colorNeutralForeground3 }}>Free</Text>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
