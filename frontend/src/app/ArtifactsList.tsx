import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { Body1Strong, Button, Caption1, Tooltip, makeStyles, shorthands, tokens } from '@fluentui/react-components';
import { PnxDelete, PnxOpen, PnxPin, PnxPinFilled, PnxRefresh, RailListSkeleton } from '@primnox/ui';
import { refreshPins, setPinned, usePins } from './data/pinnedArtifacts';
import { api, errorText, type ArtifactRow } from '../lib/crs';
import { ACCENT, kindIcon, kindLabel } from './artifactMeta';
import { EmptyState } from './PageChrome';
import { ArtifactThumb } from './ArtifactThumb';

const useStyles = makeStyles({
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))',
    gap: tokens.spacingHorizontalL,
    marginTop: tokens.spacingVerticalM,
    listStyleType: 'none',
    padding: 0,
  },
  tile: {
    position: 'relative',
    borderRadius: '16px',
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    transitionProperty: 'border-color, transform, box-shadow',
    transitionDuration: '180ms',
    transitionTimingFunction: 'cubic-bezier(0.23, 1, 0.32, 1)',
    ':hover': {
      ...shorthands.borderColor(`color-mix(in srgb, ${ACCENT} 45%, ${tokens.colorNeutralStroke1})`),
      transform: 'translateY(-2px)',
      boxShadow: `0 14px 32px -18px color-mix(in srgb, ${ACCENT} 60%, transparent)`,
    },
    ':hover .pnx-tile-actions, :focus-within .pnx-tile-actions': { opacity: 1 },
    '@media (prefers-reduced-motion: reduce)': { ':hover': { transform: 'none' } },
  },
  open: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    width: '100%',
    padding: '6px 6px 12px',
    textAlign: 'left',
    background: 'none',
    border: 'none',
    cursor: 'pointer',
    color: 'inherit',
    font: 'inherit',
    borderRadius: '16px',
    ':focus-visible': { outline: `2px solid ${ACCENT}`, outlineOffset: '2px' },
  },
  thumb: { width: '100% !important' },
  text: { display: 'flex', flexDirection: 'column', gap: '2px', padding: `0 ${tokens.spacingHorizontalS}`, minWidth: 0, '@media (hover: none)': { paddingRight: '136px' } },
  title: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  meta: { display: 'flex', alignItems: 'center', gap: '6px', color: tokens.colorNeutralForeground3, overflow: 'hidden', whiteSpace: 'nowrap' },
  metaText: { overflow: 'hidden', textOverflow: 'ellipsis' },
  kindIcon: { display: 'inline-grid', fontSize: '14px', color: ACCENT, flex: 'none' },
  actions: {
    position: 'absolute',
    top: '12px',
    right: '12px',
    display: 'flex',
    gap: '2px',
    padding: '2px',
    borderRadius: '12px',
    backgroundColor: `color-mix(in srgb, ${tokens.colorNeutralBackground2} 88%, transparent)`,
    backdropFilter: 'blur(8px)',
    opacity: 0,
    transitionProperty: 'opacity',
    transitionDuration: '150ms',
    // Always there on a phone, so beside the name, not over the picture.
    '@media (hover: none)': { opacity: 1, top: 'auto', bottom: '10px', right: '8px', backgroundColor: 'transparent', backdropFilter: 'none' },
  },
  error: { marginTop: tokens.spacingVerticalM },
});

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

/* Everything Primnox has made as an artifact, newest first, searchable by
 * title (the Library's search box feeds `query`). Pressing a row opens the
 * artifact in the chat it came from. */
export function ArtifactsList({
  query,
  onOpen,
  onOpenInChat,
  empty,
}: {
  query: string;
  /** Show it here, beside the list. */
  onOpen: (artifact: ArtifactRow) => void;
  /** Go to the conversation it was made in. */
  onOpenInChat?: (artifact: ArtifactRow) => void;
  /** Shown instead of this list's own words when it has nothing to show: it is then part of a longer one. */
  empty?: ReactNode;
}) {
  const styles = useStyles();
  const pinned = new Set(usePins().map((p) => p.id));
  const [rows, setRows] = useState<ArtifactRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const d = await api.artifacts();
      setRows(d.artifacts ?? []);
      setError(null);
    } catch (e) {
      setRows((r) => r ?? []);
      setError(errorText(e, 'Could not load artifacts.'));
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const remove = async (a: ArtifactRow) => {
    try {
      await api.deleteArtifact(a.id);
      void refreshPins();
      setRows((r) => (r ?? []).filter((x) => x.id !== a.id));
    } catch (e) {
      setError(errorText(e, 'Could not delete that artifact.'));
    }
  };

  const q = query.trim().toLowerCase();
  const shown = (rows ?? []).filter((a) => !q || a.title.toLowerCase().includes(q));

  if (rows === null) return <RailListSkeleton label="Loading artifacts…" rows={5} twoLine />;

  return (
    <>
      {error && (
        <div className={styles.error} role="alert">
          <Caption1>{error} </Caption1>
          <Button size="small" appearance="subtle" icon={<PnxRefresh />} onClick={load}>
            Try again
          </Button>
        </div>
      )}
      {shown.length === 0 ? (
        empty !== undefined && !error ? (
          empty
        ) : rows.length === 0 ? (
          !error && (
            <EmptyState scene="made" title="No artifacts yet">
              When a chat makes a page, document, diagram or file for you, it is kept here. Ask for one in a chat to
              try it.
            </EmptyState>
          )
        ) : (
          <EmptyState scene="nothing" compact title="Nothing matches">
            {`No artifact is titled "${query.trim()}".`}
          </EmptyState>
        )
      ) : (
        <ul className={`pnx-stagger ${styles.grid}`} aria-label="Artifacts">
          {shown.map((a) => (
            <li key={a.id} className={styles.tile}>
              <button type="button" className={styles.open} onClick={() => onOpen(a)} aria-label={`Open ${a.title}`}>
                <ArtifactThumb id={a.id} kind={a.kind} title={a.title} width={260} height={150} className={styles.thumb} />
                <span className={styles.text}>
                  <Body1Strong className={styles.title}>{a.title}</Body1Strong>
                  <Caption1 className={styles.meta}>
                    <span className={styles.kindIcon} aria-hidden="true">
                      {kindIcon(a.kind)}
                    </span>
                    <span className={styles.metaText}>
                      {kindLabel(a.kind, a.language)}{a.current_version > 1 ? ` · Version ${a.current_version}` : ''}
                      {a.conversation_title ? ` · ${a.conversation_title}` : ''} · {dateFormat.format(new Date(a.updated_at))}
                    </span>
                  </Caption1>
                </span>
              </button>
              <div className={`pnx-tile-actions ${styles.actions}`}>
                <Tooltip content={pinned.has(a.id) ? 'Unpin from the sidebar' : 'Pin to the sidebar'} relationship="label">
                  <Button
                    appearance="subtle"
                    size="small"
                    icon={pinned.has(a.id) ? <PnxPinFilled /> : <PnxPin />}
                    onClick={() => void setPinned(a, !pinned.has(a.id)).catch((e) => setError(errorText(e, 'Could not change that pin.')))}
                    aria-label={`${pinned.has(a.id) ? 'Unpin' : 'Pin'} ${a.title}`}
                  />
                </Tooltip>
                <Tooltip content="Open in its chat" relationship="label">
                  <Button appearance="subtle" size="small" icon={<PnxOpen />} onClick={() => (onOpenInChat ?? onOpen)(a)} aria-label={`Open ${a.title} in its chat`} />
                </Tooltip>
                <Tooltip content="Delete" relationship="label">
                  <Button appearance="subtle" size="small" icon={<PnxDelete />} onClick={() => remove(a)} aria-label={`Delete ${a.title}`} />
                </Tooltip>
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
