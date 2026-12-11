import { useMemo, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Input,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { SearchRegular } from '@fluentui/react-icons';
import { filterShortcuts, isMac, keysFor } from './shortcuts';

const useStyles = makeStyles({
  surface: { width: 'min(640px, 94vw)', maxWidth: 'none' },
  content: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, maxHeight: '64vh', overflowY: 'auto' },
  group: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  groupTitle: { color: tokens.colorNeutralForeground3, textTransform: 'uppercase', letterSpacing: '0.06em', marginBottom: '2px' },
  row: {
    display: 'grid',
    gridTemplateColumns: '1fr auto',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: '6px 8px',
    borderRadius: tokens.borderRadiusMedium,
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover },
  },
  keys: { display: 'flex', alignItems: 'center', gap: '4px', flexWrap: 'wrap', justifyContent: 'flex-end' },
  /* A keycap: raised a step, with a lilac underside, as Primnox's planes. */
  kbd: {
    minWidth: '22px',
    height: '22px',
    padding: '0 6px',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontFamily: tokens.fontFamilyBase,
    fontSize: tokens.fontSizeBase200,
    borderRadius: '8px',
    backgroundColor: tokens.colorNeutralBackground3,
    border: `1px solid ${tokens.colorNeutralStroke2}`,
    boxShadow: '0 1.5px 0 color-mix(in srgb, var(--pnx-main, #8e95e1) 45%, transparent)',
  },
  or: { color: tokens.colorNeutralForeground3, padding: '0 2px' },
  empty: { color: tokens.colorNeutralForeground3, padding: tokens.spacingVerticalM },
});

export function ShortcutsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const s = useStyles();
  const [q, setQ] = useState('');
  const shown = useMemo(() => filterShortcuts(q), [q]);
  const mac = isMac();
  if (!open) return null;
  return (
    <Dialog open onOpenChange={(_, d) => !d.open && (setQ(''), onClose())}>
      <DialogSurface className={s.surface} aria-describedby={undefined}>
        <DialogBody>
          <DialogTitle>Keyboard shortcuts</DialogTitle>
          <DialogContent className={s.content}>
            <Input
              autoFocus
              value={q}
              onChange={(_, d) => setQ(d.value)}
              contentBefore={<SearchRegular />}
              placeholder="Find a shortcut"
              aria-label="Find a shortcut"
            />
            {shown.length === 0 && <Body1 className={s.empty}>No shortcut matches “{q.trim()}”.</Body1>}
            <div className="pnx-flow" style={{ display: 'contents' }}>
              {shown.map((g) => (
                <section key={g.title} className={s.group} aria-label={g.title}>
                  <Caption1 className={s.groupTitle}>{g.title}</Caption1>
                  {g.items.map((it) => (
                    <div key={it.what} className={s.row}>
                      <Body1>{it.what}</Body1>
                      <span className={s.keys}>
                        {it.keys.map((combo, i) => (
                          <span key={i} className={s.keys}>
                            {i > 0 && <span className={s.or}>or</span>}
                            {keysFor(combo, mac).map((k) => (
                              <kbd key={k} className={s.kbd}>
                                {k}
                              </kbd>
                            ))}
                          </span>
                        ))}
                      </span>
                    </div>
                  ))}
                </section>
              ))}
            </div>
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={() => (setQ(''), onClose())}>
              Close
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
