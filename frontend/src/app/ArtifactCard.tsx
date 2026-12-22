import { useState } from 'react';
import { Button, Caption1, Body1Strong, Tooltip, makeStyles, mergeClasses, shorthands, tokens } from '@fluentui/react-components';
import { PnxArrowRight, PnxDownload } from '@primnox/ui';
import { api } from '../lib/crs';
import { ArtifactThumb, useFlavor } from './ArtifactThumb';
import { morph } from '../lib/morph';
import { ACCENT, kindLabel, saveArtifact } from './artifactMeta';

const useStyles = makeStyles({
  /* The card and its Download sit side by side in one frame: a button can't
     hold another button. */
  wrap: { position: 'relative', width: '100%', maxWidth: '440px', margin: `${tokens.spacingVerticalS} 0 ${tokens.spacingVerticalM}` },
  download: { position: 'absolute', right: '44px', top: '50%', transform: 'translateY(-50%)', zIndex: 1 },
  card: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    margin: 0,
    padding: '6px',
    paddingRight: tokens.spacingHorizontalM,
    borderRadius: '16px',
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    cursor: 'pointer',
    textAlign: 'left',
    width: '100%',
    color: 'inherit',
    font: 'inherit',
    transitionProperty: 'border-color, background-color, transform, box-shadow',
    transitionDuration: '180ms',
    transitionTimingFunction: 'cubic-bezier(0.23, 1, 0.32, 1)',
    ':hover': {
      backgroundColor: tokens.colorNeutralBackground1Hover,
      ...shorthands.borderColor(`color-mix(in srgb, ${ACCENT} 45%, ${tokens.colorNeutralStroke1})`),
      transform: 'translateY(-1px)',
      boxShadow: `0 10px 28px -14px color-mix(in srgb, ${ACCENT} 55%, transparent)`,
    },
    ':hover .pnx-artifact-go': { transform: 'translateX(3px)', color: ACCENT },
    ':active': { transform: 'translateY(0)' },
    ':focus-visible': { outline: `2px solid ${ACCENT}`, outlineOffset: '-1px' },
    '@media (prefers-reduced-motion: reduce)': { transitionProperty: 'border-color, background-color', ':hover': { transform: 'none' } },
  },
  active: { ...shorthands.borderColor(ACCENT), backgroundColor: tokens.colorNeutralBackground1Selected },
  metaActive: { color: tokens.colorNeutralForeground2 },
  text: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '2px', paddingRight: '36px' },
  title: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  meta: { display: 'flex', alignItems: 'center', gap: '6px', color: tokens.colorNeutralForeground3 },
  go: {
    flex: 'none',
    display: 'grid',
    fontSize: '18px',
    color: tokens.colorNeutralForeground3,
    transitionProperty: 'transform, color',
    transitionDuration: '180ms',
  },
});

/* The marker in the transcript where an artifact was made or changed: what it
 * is, its title and the version THIS turn left, and one press to open it in
 * the panel, with a live miniature of what it is. The whole card is the
 * button, so it is one tab stop and a large target. */
export function ArtifactCard({
  id,
  title,
  kind,
  language,
  version,
  latest,
  active = false,
  onOpen,
}: {
  id: string;
  title: string;
  kind: string;
  language?: string | null;
  version: number;
  /** The newest version, when it is past the one this turn left. */
  latest?: number;
  active?: boolean;
  onOpen: (id: string) => void;
}) {
  const styles = useStyles();
  const flavor = useFlavor(id, version, kind);
  const [saving, setSaving] = useState(false);
  const download = async () => {
    setSaving(true);
    try {
      const a = await api.artifact(id, version);
      saveArtifact(a.title, a.kind, a.language, a.content);
    } catch {
      /* Opening it still works, and its panel has Download with a reason. */
    } finally {
      setSaving(false);
    }
  };
  return (
    <div className={mergeClasses('pnx-reply-in', styles.wrap)}>
    <button
      type="button"
      className={mergeClasses('pnx-artifact-card', styles.card, active && styles.active)}
      data-artifact-id={id}
      aria-label={`Open ${kindLabel(kind, language, flavor)} artifact: ${title}, version ${version}`}
      aria-pressed={active}
      // Grows into the panel it opens (lib/morph.ts); already open, it just shows.
      onClick={(e) => (active ? onOpen(id) : morph(e.currentTarget, '[data-pnx-morph="artifact"]', () => onOpen(id)))}
    >
      <ArtifactThumb id={id} kind={kind} version={version} title={title} width={88} height={60} />
      <span className={styles.text}>
        <Body1Strong className={styles.title}>{title}</Body1Strong>
        <Caption1 className={mergeClasses(styles.meta, active && styles.metaActive)}>
          {kindLabel(kind, language, flavor)}
          {/* A first and only version needs no number. */}
          {version > 1 || (latest && latest > version) ? ` · Version ${version}` : ''}
          {latest && latest > version ? ` · latest is ${latest}` : ''}
        </Caption1>
      </span>
      <span className={mergeClasses('pnx-artifact-go', styles.go)} aria-hidden="true">
        <PnxArrowRight />
      </span>
    </button>
    <Tooltip content="Download" relationship="label">
      <Button
        appearance="subtle"
        size="small"
        className={styles.download}
        icon={<PnxDownload />}
        disabled={saving}
        onClick={download}
        aria-label={`Download ${title}`}
      />
    </Tooltip>
    </div>
  );
}
