import { isValidElement } from 'react';
import { Caption1, Subtitle2, Switch, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';

/* The few pieces every settings section repeats — a titled section, the
 * muted explanatory line, and a status that is a word plus an icon rather
 * than colour alone. Kept together so eight tabs read as one screen. */
export const useSettingsStyles = makeStyles({
  section: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, marginBottom: tokens.spacingVerticalXXXL,
    /* A switch's track has its own inset; pull it back so it lines up with the
       section title above it. */
    '& .fui-Switch': { marginLeft: '-8px' } },
  panel: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalM,
    marginBottom: tokens.spacingVerticalM,
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalXL}`,
    borderRadius: tokens.borderRadiusXLarge,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    backgroundColor: tokens.colorNeutralBackground1,
    backgroundImage: 'var(--pnx-glass)',
    boxShadow: 'var(--pnx-lit)',
  },
  /* A button goes under the words when there isn't room beside them: next to one, on a phone,
     the words ran down the card four at a time. A switch is small enough to stay. */
  panelRow: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalXL}` },
  panelText: { flex: '1 1 220px', minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  panelControl: { flex: 'none', '& .fui-Switch': { marginRight: '-8px' } },
  /* The first row's line would sit right under the title, and the last row's room doubles the card's. */
  boxed: {
    gap: tokens.spacingVerticalS,
    '& .fui-Switch': { marginInline: '-8px' },
  },
  panelRowSwitch: { flexWrap: 'nowrap' },
  panelTextSwitch: { flexBasis: '0' },
  sectionHead: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  sectionActions: { marginLeft: 'auto', '@media (max-width: 600px)': { marginLeft: 0, width: '100%' }, display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS },
  lead: { color: tokens.colorNeutralForeground3, display: 'block', maxWidth: '76ch', fontSize: '13px', lineHeight: '20px', textWrap: 'pretty' } as Record<string, string>,
  sub: { color: tokens.colorNeutralForeground3 },
  mono: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200 },
  ok: { color: tokens.colorPaletteGreenForeground1 },
  warn: { color: tokens.colorPaletteMarigoldForeground1 },
  bad: { color: tokens.colorPaletteRedForeground1 },
  row: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: tokens.spacingHorizontalL,
    padding: `${tokens.spacingVerticalM} 0`,
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  rowText: { minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  card: { marginBottom: tokens.spacingVerticalS },
  cardRow: { alignItems: 'center' },
  cardMain: { flex: '1 1 240px', minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  cardActions: { display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS, flex: 'none' },
  titleLine: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', minWidth: 0 },
  status: { display: 'inline-flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS, fontSize: tokens.fontSizeBase200 },
  dot: { width: '8px', height: '8px', borderRadius: tokens.borderRadiusCircular, flex: 'none' },
  dotOk: { backgroundColor: tokens.colorPaletteGreenBackground3 },
  dotWarn: { backgroundColor: tokens.colorPaletteMarigoldBackground3 },
  dotBad: { backgroundColor: tokens.colorPaletteRedBackground3 },
  dotIdle: { backgroundColor: tokens.colorNeutralStroke1 },
  tableWrap: {
    overflowX: 'auto',
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
});

/** "since 9:40", or the date when it isn't today. */
export function since(ms: number): string {
  const d = new Date(ms);
  const today = new Date().toDateString() === d.toDateString();
  return today
    ? d.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })
    : d.toLocaleDateString([], { day: 'numeric', month: 'short' });
}

export type Tone = 'ok' | 'warn' | 'bad' | 'idle';

export function StatusDot({ tone }: { tone: Tone }) {
  const s = useSettingsStyles();
  return (
    <span
      aria-hidden="true"
      className={mergeClasses(
        s.dot,
        tone === 'ok' ? s.dotOk : tone === 'warn' ? s.dotWarn : tone === 'bad' ? s.dotBad : s.dotIdle,
      )}
    />
  );
}

export function Section({
  title,
  lead,
  actions,
  control,
  boxed = false,
  children,
}: {
  title: string;
  lead?: React.ReactNode;
  actions?: React.ReactNode;
  /** One switch or button that is the whole setting: it sits across from the words, and
   *  anything it opens goes below them. Several in a row share one card, with a line
   *  between them (fluid-surfaces.css, "One list, not a box each"). */
  control?: React.ReactNode;
  /** On a card like the ones with a control: for a section whose insides aren't cards already. */
  boxed?: boolean;
  children?: React.ReactNode;
}) {
  const s = useSettingsStyles();
  const small = isValidElement(control) && control.type === Switch;
  if (control)
    return (
      <section className={mergeClasses('pnx-set-row', s.panel)}>
        <div className={mergeClasses(s.panelRow, small && s.panelRowSwitch)}>
          <div className={mergeClasses(s.panelText, small && s.panelTextSwitch)}>
            <Subtitle2>{title}</Subtitle2>
            {lead && <Caption1 className={s.lead}>{lead}</Caption1>}
          </div>
          <div className={s.panelControl}>{control}</div>
        </div>
        {children}
      </section>
    );
  return (
    <section className={boxed ? mergeClasses(s.panel, s.boxed) : mergeClasses('pnx-set-open', s.section)}>
      <div className={s.sectionHead}>
        <Subtitle2>{title}</Subtitle2>
        {actions && <div className={s.sectionActions}>{actions}</div>}
      </div>
      {lead && <Caption1 className={s.lead}>{lead}</Caption1>}
      {children}
    </section>
  );
}
