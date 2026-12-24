import type { CSSProperties, ReactNode } from 'react';
import { Body1, Caption1, Subtitle1, Title2, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';

/* The frame every full-page screen shares: Projects, Library, Memory.
 *
 * Each screen used to lay out its own — a different padding, a 880px column
 * stuck to the left on one, edge to edge on another — so moving between them
 * read as moving between apps. One centred column, one header shape (title,
 * a quiet count beside it, actions on the right, a line of explanation under
 * it) and one empty state make them read as one product.
 *
 * Built from Fluent tokens only; nothing here sets a colour of its own. */
import { INK } from './desk/colours';
import { TileSkin } from './liquid/Skin';
import { Scene, sceneColour, type SceneName } from './desk/Scene';

const useStyles = makeStyles({
  scroll: { height: '100%', overflowY: 'auto' },
  column: {
    boxSizing: 'border-box',
    width: '100%',
    marginLeft: 'auto',
    marginRight: 'auto',
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXXXL} ${tokens.spacingVerticalXXXL}`,
    '@media (max-width: 720px)': { padding: `${tokens.spacingVerticalXL} ${tokens.spacingHorizontalL}` },
  },
  wide: { maxWidth: '1120px' },
  narrow: { maxWidth: '820px' },
  header: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM, flexWrap: 'wrap', minHeight: '32px' },
  titleGroup: { display: 'flex', alignItems: 'baseline', gap: tokens.spacingHorizontalS, minWidth: 0, flex: '1 1 auto' },
  title: { letterSpacing: '-0.01em', margin: 0 },
  meta: { color: tokens.colorNeutralForeground3, whiteSpace: 'nowrap' },
  /* On a phone they take their own row, the search box filling it: beside the
     title the box covered the word "Files". */
  actions: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    flexWrap: 'wrap',
    // The box has the row to itself where the others leave it less than this: beside two of them it was nothing at all.
    '@media (max-width: 600px)': { width: '100%', '& .fui-SearchBox': { flex: '1 1 200px', minWidth: 0 } },
  },
  description: {
    display: 'block',
    maxWidth: '640px',
    color: tokens.colorNeutralForeground3,
    marginTop: tokens.spacingVerticalXS,
    marginBottom: tokens.spacingVerticalXL,
  },
  noDescription: { marginBottom: tokens.spacingVerticalL },

  empty: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    textAlign: 'center',
    gap: tokens.spacingVerticalS,
    padding: `${tokens.spacingVerticalXXXL} ${tokens.spacingHorizontalXL}`,
    marginTop: tokens.spacingVerticalXL,
    borderRadius: tokens.borderRadiusXLarge,
    /* No outline: a dashed box around "nothing here" read as a wireframe. The
       icon, words and one action carry it on the page itself. */
  },
  emptyCompact: { padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalL}`, border: 'none', marginTop: 0 },
  emptyIcon: {
    width: '44px',
    height: '44px',
    display: 'grid',
    placeItems: 'center',
    borderRadius: tokens.borderRadiusCircular,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorBrandForeground2,
    fontSize: '22px',
    marginBottom: tokens.spacingVerticalXS,
  },
  emptyBody: { color: tokens.colorNeutralForeground3, maxWidth: '420px', textAlign: 'center', textWrap: 'balance' } as Record<string, string>,
  emptyAction: { marginTop: tokens.spacingVerticalS },
});

export function Page({ children, width = 'wide' }: { children: ReactNode; width?: 'wide' | 'narrow' }) {
  const styles = useStyles();
  return (
    <div className={styles.scroll}>
      <div className={mergeClasses(styles.column, width === 'wide' ? styles.wide : styles.narrow)}>{children}</div>
    </div>
  );
}

export function PageHeader({
  title,
  meta,
  description,
  actions,
}: {
  title: ReactNode;
  meta?: ReactNode;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  const styles = useStyles();
  return (
    <>
      <div className={mergeClasses(styles.header, !description && styles.noDescription)}>
        <div className={styles.titleGroup}>
          <Title2 as="h1" className={styles.title}>
            {title}
          </Title2>
          {meta != null && meta !== false && <Caption1 className={styles.meta}>{meta}</Caption1>}
        </div>
        {actions && <div className={styles.actions}>{actions}</div>}
      </div>
      {description && <Body1 className={styles.description}>{description}</Body1>}
    </>
  );
}

/* What a screen shows when it has nothing to list: what this place is for and
 * the one thing to do next, instead of a grey line of text. `compact` drops
 * the frame for narrow places (a sidebar list) and for "no results". */
export function EmptyState({
  scene,
  icon,
  title,
  children,
  action,
  compact,
}: {
  /** The place's own drawing: the words then stand on a tile of its colour (desk/Scene.tsx). */
  scene?: SceneName;
  icon?: ReactNode;
  title: ReactNode;
  children?: ReactNode;
  action?: ReactNode;
  compact?: boolean;
}) {
  const styles = useStyles();
  if (scene) {
    return (
      <div className="pnx-empty" data-compact={compact || undefined} style={{ backgroundColor: sceneColour(scene), color: INK, '--pnx-thing': sceneColour(scene) } as CSSProperties} role="status">
        <TileSkin colour={sceneColour(scene)} seed={3} />
        <div className="pnx-empty-words">
          <p className="pnx-empty-title">{title}</p>
          {children && <p className="pnx-empty-body">{children}</p>}
          {action && <div className="pnx-empty-action">{action}</div>}
        </div>
        <Scene name={scene} className="pnx-empty-art" />
      </div>
    );
  }
  return (
    <div className={mergeClasses(styles.empty, compact && styles.emptyCompact)} role="status">
      {icon && <div className={styles.emptyIcon} aria-hidden>{icon}</div>}
      <Subtitle1 as="p" style={{ margin: 0 }}>
        {title}
      </Subtitle1>
      {children && <Body1 className={styles.emptyBody}>{children}</Body1>}
      {action && <div className={styles.emptyAction}>{action}</div>}
    </div>
  );
}
