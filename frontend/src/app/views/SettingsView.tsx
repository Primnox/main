import { useState } from 'react';
import { Body1, Button, Card, Switch, Tab, TabList, Text, Title2, Title3, makeStyles, tokens } from '@fluentui/react-components';
import { DeleteRegular } from '@fluentui/react-icons';
import { MOCK_MEMORIES } from '../mock-data';

const TABS = ['General', 'Memory', 'AI', 'Privacy', 'Account'] as const;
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
  memoryCard: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: tokens.spacingHorizontalM,
    padding: tokens.spacingHorizontalM,
    marginBottom: tokens.spacingVerticalS,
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

        {tab === 'Memory' && (
          <>
            <Title2>Memory</Title2>
            <Body1 style={{ color: tokens.colorNeutralForeground3, display: 'block', marginTop: tokens.spacingVerticalXS, marginBottom: tokens.spacingVerticalL }}>
              What Primnox remembers about you, and can forget on request.
            </Body1>
            {MOCK_MEMORIES.map((m) => (
              <Card key={m.id} className={styles.memoryCard}>
                <div>
                  <Text>{m.text}</Text>
                  <br />
                  <Text size={100} style={{ color: tokens.colorNeutralForeground3 }}>
                    Added {m.addedAt}
                  </Text>
                </div>
                <Button appearance="subtle" icon={<DeleteRegular />} size="small" aria-label="Forget" />
              </Card>
            ))}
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
