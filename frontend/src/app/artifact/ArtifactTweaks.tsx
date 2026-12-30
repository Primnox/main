import { useMemo } from 'react';
import { Button, Caption1, Slider, Tab, TabList, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxDismiss } from '@primnox/ui';
import { pageColours, type TweakFont, type Tweaks } from '../../lib/artifactTweaks';

const useStyles = makeStyles({
  root: {
    display: 'grid',
    gridTemplateColumns: 'max-content minmax(0, 1fr)',
    alignItems: 'center',
    gap: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}`,
    margin: '0 8px 8px',
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL} ${tokens.spacingVerticalL}`,
    borderRadius: '16px',
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    backgroundColor: tokens.colorNeutralBackground1,
    backgroundImage: 'var(--pnx-glass)',
    boxShadow: 'var(--pnx-lit)',
    maxHeight: '46vh',
    overflowY: 'auto',
  },
  head: { gridColumn: '1 / -1', display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  title: { flex: 1, fontWeight: tokens.fontWeightSemibold, fontSize: tokens.fontSizeBase300 },
  name: { color: tokens.colorNeutralForeground3 },
  swatches: { display: 'flex', flexWrap: 'wrap', gap: '8px' },
  swatch: {
    position: 'relative', width: '30px', height: '30px', borderRadius: '50%', cursor: 'pointer',
    boxShadow: `inset 0 0 0 1px ${tokens.colorNeutralStrokeAccessible}`,
    ':focus-within': { outline: `2px solid ${tokens.colorStrokeFocus2}`, outlineOffset: '2px' },
    '@media (pointer: coarse)': { width: '40px', height: '40px' },
  },
  changed: { outline: '2px solid var(--pnx-main, #8e95e1)', outlineOffset: '2px' },
  input: { position: 'absolute', inset: 0, width: '100%', height: '100%', opacity: 0, cursor: 'pointer', padding: 0, border: 'none' },
  choices: {
    width: 'fit-content', maxWidth: '100%', overflowX: 'auto', padding: '2px', borderRadius: '12px',
    backgroundColor: 'color-mix(in srgb, currentColor 7%, transparent)',
    '& .fui-Tab': { minWidth: 0, padding: '3px 10px', borderRadius: '8px' },
    '& .fui-Tab[aria-selected="true"]': { backgroundColor: tokens.colorNeutralBackground3 },
    '& .fui-Tab::after, & .fui-Tab::before': { display: 'none' },
  },
  size: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  slider: { flex: 1, maxWidth: '260px', minWidth: 0 },
  value: { color: tokens.colorNeutralForeground3, fontVariantNumeric: 'tabular-nums', minWidth: '40px' },
});

const CORNERS = [['0', 'Square'], ['1', 'Original'], ['1.8', 'Round'], ['3', 'Rounder']] as const;
const FONTS: [TweakFont, string][] = [['own', 'Original'], ['sans', 'Clean'], ['serif', 'Serif'], ['mono', 'Mono']];

/** The look of a page, changed by hand: seen at once, kept only when saved. */
export function ArtifactTweaks({
  html,
  value,
  before,
  busy,
  onChange,
  onSave,
  onClose,
}: {
  html: string;
  value: Tweaks;
  /** What it was when this opened. */
  before: Tweaks;
  busy: boolean;
  onChange: (t: Tweaks) => void;
  onSave: () => void;
  onClose: () => void;
}) {
  const s = useStyles();
  const colours = useMemo(() => pageColours(html), [html]);
  const changed = JSON.stringify(value) !== JSON.stringify(before);
  return (
    <section className={mergeClasses('pnx-flow', s.root)} aria-label="Tweaks">
      <div className={s.head}>
        <span className={s.title}>Tweaks</span>
        <Button size="small" appearance="subtle" disabled={!changed || busy} onClick={() => onChange(before)}>Reset</Button>
        <Button size="small" appearance="primary" disabled={!changed || busy} onClick={onSave}>{busy ? 'Saving…' : 'Save as new version'}</Button>
        <Tooltip content={changed ? 'Close without saving' : 'Close'} relationship="label">
          <Button size="small" appearance="subtle" icon={<PnxDismiss />} onClick={onClose} />
        </Tooltip>
      </div>

      <Caption1 className={s.name}>Colours</Caption1>
      {colours.length ? (
        <div className={s.swatches}>
          {colours.map((c, i) => {
            const now = value.colours[c] ?? c;
            return (
              <label key={c} className={mergeClasses(s.swatch, now !== c && s.changed)} style={{ backgroundColor: now }} title={now}>
                <input
                  type="color"
                  className={s.input}
                  value={now}
                  aria-label={`Colour ${i + 1}, ${now}`}
                  onChange={(e) => {
                    const next = { ...value.colours, [c]: e.target.value.toLowerCase() };
                    if (next[c] === c) delete next[c];
                    onChange({ ...value, colours: next });
                  }}
                />
              </label>
            );
          })}
        </div>
      ) : (
        <Caption1 className={s.name}>This page has no colours of its own to change.</Caption1>
      )}

      <Caption1 className={s.name}>Corners</Caption1>
      <TabList size="small" className={s.choices} aria-label="Corners" selectedValue={String(value.corners)} onTabSelect={(_, d) => onChange({ ...value, corners: Number(d.value) })}>
        {CORNERS.map(([v, label]) => <Tab key={v} value={v}>{label}</Tab>)}
      </TabList>

      <Caption1 className={s.name}>Typeface</Caption1>
      <TabList size="small" className={s.choices} aria-label="Typeface" selectedValue={value.font} onTabSelect={(_, d) => onChange({ ...value, font: d.value as TweakFont })}>
        {FONTS.map(([v, label]) => <Tab key={v} value={v}>{label}</Tab>)}
      </TabList>

      <Caption1 className={s.name}>Size</Caption1>
      <div className={s.size}>
        <Slider className={s.slider} size="small" aria-label="Size" min={70} max={150} step={5} value={Math.round(value.size * 100)} onChange={(_, d) => onChange({ ...value, size: d.value / 100 })} />
        <Caption1 className={s.value}>{Math.round(value.size * 100)}%</Caption1>
      </div>
    </section>
  );
}

