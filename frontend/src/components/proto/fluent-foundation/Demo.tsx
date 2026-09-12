import { useState } from 'react';
import {
  Avatar,
  Body1,
  Button,
  Card,
  CardHeader,
  Divider,
  Switch,
  Text,
  Title3,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { PrimnoxFluentProvider, primnoxBrandRamp } from '@primnox/ui';

/* The foundation feature's only UI surface — a dev-only proof that
 * PrimnoxFluentProvider's theme (Feature 1 of the Fluent redesign epic)
 * actually renders real Fluent v9 components with the right color, radius,
 * shadow and font before Feature 2 (app shell) starts depending on it.
 * Rendered through the proto gallery, deliberately outside the CRT App.tsx
 * tree, so nothing in Tailwind's CRT utilities can bleed into it — that
 * isolation is the point, not an oversight.
 *
 * Layout follows .planning/design/screens/fluent-foundation/design.md
 * (design-critic ACCEPT, 2026-09-12): mode toggle first, then color proof,
 * radius/shadow proof, buttons, avatar, type sample.
 */

const useStyles = makeStyles({
  panel: {
    maxWidth: '520px',
    margin: '48px auto',
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalXL,
    padding: tokens.spacingHorizontalXL,
  },
  toggleRow: {
    display: 'flex',
    alignItems: 'center',
    columnGap: tokens.spacingHorizontalS,
  },
  swatchGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, 1fr)',
    gap: tokens.spacingHorizontalM,
  },
  swatch: {
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalXS,
  },
  swatchFill: {
    height: '40px',
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
  },
  swatchLabel: {
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase100,
    color: tokens.colorNeutralForeground3,
  },
  radiusRow: {
    display: 'flex',
    columnGap: tokens.spacingHorizontalM,
  },
  radiusBox: {
    width: '64px',
    height: '64px',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: tokens.colorNeutralBackground1,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    fontSize: tokens.fontSizeBase100,
    color: tokens.colorNeutralForeground3,
  },
  radiusSmall: { borderRadius: tokens.borderRadiusSmall },
  radiusMedium: { borderRadius: tokens.borderRadiusMedium },
  radiusLarge: { borderRadius: tokens.borderRadiusLarge },
  shadowRow: {
    display: 'flex',
    columnGap: tokens.spacingHorizontalXL,
    paddingTop: tokens.spacingVerticalS,
  },
  shadowBox: {
    width: '64px',
    height: '64px',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground1,
    fontSize: tokens.fontSizeBase100,
    color: tokens.colorNeutralForeground3,
  },
  shadow4: { boxShadow: tokens.shadow4 },
  shadow8: { boxShadow: tokens.shadow8 },
  shadow16: { boxShadow: tokens.shadow16 },
  buttonRow: {
    display: 'flex',
    columnGap: tokens.spacingHorizontalS,
    flexWrap: 'wrap',
  },
  typeSample: {
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalXS,
  },
});

// Color-token proof: semantic tokens the theme overrides, captioned by their
// real Fluent name so this view is a provable mapping, not a pretty panel.
const SEMANTIC_SWATCHES: { label: string; color: string }[] = [
  { label: 'colorBrandBackground', color: tokens.colorBrandBackground },
  { label: 'colorNeutralBackground1', color: tokens.colorNeutralBackground1 },
  { label: 'colorNeutralBackground2', color: tokens.colorNeutralBackground2 },
  { label: 'colorNeutralBackground3', color: tokens.colorNeutralBackground3 },
  { label: 'colorNeutralBackground4', color: tokens.colorNeutralBackground4 },
  { label: 'colorNeutralStroke1', color: tokens.colorNeutralStroke1 },
  { label: 'colorNeutralForeground1', color: tokens.colorNeutralForeground1 },
  { label: 'colorNeutralForeground2', color: tokens.colorNeutralForeground2 },
];

// Raw ramp proof: the actual generated steps, not the derived semantic
// aliases above — step 100/110 are nearest the reference's two accents.
const RAMP_SWATCHES: (keyof typeof primnoxBrandRamp)[] = [40, 100, 110, 140];

function Panel() {
  const styles = useStyles();
  const [mode, setMode] = useState<'dark' | 'light'>('dark');

  return (
    <PrimnoxFluentProvider mode={mode}>
      <div className={styles.panel} style={{ backgroundColor: tokens.colorNeutralBackground3, minHeight: '100vh' }}>
        <div className={styles.toggleRow}>
          <Switch
            checked={mode === 'light'}
            onChange={(_, data) => setMode(data.checked ? 'light' : 'dark')}
            label={mode === 'dark' ? 'Dark theme' : 'Light theme'}
          />
        </div>

        <Card>
          <CardHeader header={<Text weight="semibold">Semantic tokens</Text>} />
          <div className={styles.swatchGrid}>
            {SEMANTIC_SWATCHES.map((s) => (
              <div key={s.label} className={styles.swatch}>
                <div className={styles.swatchFill} style={{ backgroundColor: s.color }} />
                <span className={styles.swatchLabel}>{s.label}</span>
              </div>
            ))}
            {RAMP_SWATCHES.map((step) => (
              <div key={`ramp-${step}`} className={styles.swatch}>
                <div className={styles.swatchFill} style={{ backgroundColor: primnoxBrandRamp[step] }} />
                <span className={styles.swatchLabel}>ramp[{step}]</span>
              </div>
            ))}
          </div>
        </Card>

        <div>
          <Text weight="semibold">Radius scale</Text>
          <div className={styles.radiusRow}>
            <div className={`${styles.radiusBox} ${styles.radiusSmall}`}>small</div>
            <div className={`${styles.radiusBox} ${styles.radiusMedium}`}>medium</div>
            <div className={`${styles.radiusBox} ${styles.radiusLarge}`}>large</div>
          </div>
          <Text weight="semibold">Shadow scale</Text>
          <div className={styles.shadowRow}>
            <div className={`${styles.shadowBox} ${styles.shadow4}`}>shadow4</div>
            <div className={`${styles.shadowBox} ${styles.shadow8}`}>shadow8</div>
            <div className={`${styles.shadowBox} ${styles.shadow16}`}>shadow16</div>
          </div>
        </div>

        <Divider />

        <div className={styles.buttonRow}>
          <Button appearance="primary">Primary</Button>
          <Button appearance="secondary">Secondary</Button>
          <Button appearance="outline">Outline</Button>
          <Button appearance="subtle">Subtle</Button>
        </div>

        <div>
          <Avatar name="Primnox" shape="square" />
        </div>

        <div className={styles.typeSample}>
          <Title3>Primnox, in Inter</Title3>
          <Body1>
            This line proves the self-hosted font actually loaded — if it silently fell back, this would render
            in the platform's default UI font instead.
          </Body1>
        </div>
      </div>
    </PrimnoxFluentProvider>
  );
}

export function FluentFoundationDemo() {
  return <Panel />;
}
