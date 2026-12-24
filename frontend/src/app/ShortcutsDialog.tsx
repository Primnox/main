import { useMemo, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Input,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { PnxSearch } from '@primnox/ui';
import { filterShortcuts, isMac, keysFor } from './shortcuts';
import { ACTIONS, bindingFor, comboFrom, isDefault, resetBinding, setBinding, takenBy, useShortcutPrefs, type ShortcutAction } from './shortcutPrefs';

const useStyles = makeStyles({
  surface: { width: 'min(640px, 94vw)', maxWidth: 'none' },
  content: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL, maxHeight: '64vh', overflowY: 'auto' },
  group: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  groupTitle: { color: tokens.colorNeutralForeground3, fontWeight: tokens.fontWeightSemibold, marginBottom: '2px' },
  row: {
    display: 'grid',
    gridTemplateColumns: '1fr auto',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: '6px 8px',
    borderRadius: tokens.borderRadiusMedium,
    minHeight: '36px',
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover },
    /* Change and Turn off wait for the row to be pointed at or reached: on every
       row at once they were louder than the keys. Always there on a touch screen. */
    '@media (hover: hover)': {
      '& .pnx-key-controls': { opacity: 0, transitionProperty: 'opacity', transitionDuration: '160ms' },
      ':hover .pnx-key-controls': { opacity: 1 },
      ':focus-within .pnx-key-controls': { opacity: 1 },
    },
    '@media (max-width: 560px)': { gridTemplateColumns: 'minmax(0, 1fr)', gap: '4px', '& > span': { justifyContent: 'flex-start' } },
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
  // Before the keys, so every row's keys end on the same edge.
  controls: { order: -1, display: 'flex', alignItems: 'center', gap: '2px', marginLeft: tokens.spacingHorizontalS },
  off: { color: tokens.colorNeutralForeground3 },
  hidden: { visibility: 'hidden' },
  listening: { color: tokens.colorBrandForeground1 },
});

export function ShortcutsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const s = useStyles();
  const [q, setQ] = useState('');
  const shown = useMemo(() => filterShortcuts(q), [q]);
  const mac = isMac();
  useShortcutPrefs();
  // The action waiting for its new keys, and what went wrong with the last try.
  const [recording, setRecording] = useState<ShortcutAction | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const record = (e: React.KeyboardEvent) => {
    if (!recording) return;
    e.preventDefault();
    e.stopPropagation();
    if (e.key === 'Escape') { setRecording(null); setProblem(null); return; }
    const combo = comboFrom(e.nativeEvent);
    if (!combo) { setProblem('Use Ctrl or Alt with a key, so it never fires while you type.'); return; }
    const other = takenBy(combo, recording);
    if (other) { setProblem(`${combo.join('+')} is already “${ACTIONS[other].what}”. Change that one first.`); return; }
    setBinding(recording, combo);
    setRecording(null);
    setProblem(null);
  };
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
              contentBefore={<PnxSearch />}
              placeholder="Find a shortcut"
              aria-label="Find a shortcut"
            />
            {shown.length === 0 && <Body1 className={s.empty}>No shortcut matches “{q.trim()}”.</Body1>}
            {problem && <Caption1 role="alert" className={s.listening}>{problem}</Caption1>}
            <div className="pnx-flow" style={{ display: 'contents' }}>
              {shown.map((g) => (
                <section key={g.title} className={s.group} aria-label={g.title}>
                  <Caption1 className={s.groupTitle}>{g.title}</Caption1>
                  {g.items.map((it) => (
                    <div key={it.what} className={s.row}>
                      <Body1>{it.what}</Body1>
                      {it.id ? (
                        <span className={s.keys}>
                          {recording === it.id ? (
                            <Caption1 className={s.listening} role="status">Press the new keys… (Esc to cancel)</Caption1>
                          ) : bindingFor(it.id) ? (
                            keysFor(bindingFor(it.id)!, mac).map((k, n) => <kbd key={n} className={s.kbd}>{k}</kbd>)
                          ) : (
                            <Caption1 className={s.off}>Off</Caption1>
                          )}
                          <span className={`pnx-key-controls ${s.controls}`}>
                            <Button size="small" appearance="subtle" onClick={() => { setProblem(null); setRecording(it.id!); }} onKeyDown={recording === it.id ? record : undefined} aria-label={`Change the shortcut for ${it.what}`}>
                              Change
                            </Button>
                            {/* Always laid out, hidden when they do nothing, so every row's
                                Change sits in the same place. */}
                            <Button size="small" appearance="subtle" onClick={() => setBinding(it.id!, null)} aria-label={`Turn off the shortcut for ${it.what}`}
                              className={bindingFor(it.id) ? undefined : s.hidden} tabIndex={bindingFor(it.id) ? undefined : -1} aria-hidden={bindingFor(it.id) ? undefined : true}>
                              Turn off
                            </Button>
                            <Button size="small" appearance="subtle" onClick={() => resetBinding(it.id!)} aria-label={`Reset the shortcut for ${it.what}`}
                              className={isDefault(it.id) ? s.hidden : undefined} tabIndex={isDefault(it.id) ? -1 : undefined} aria-hidden={isDefault(it.id) ? true : undefined}>
                              Reset
                            </Button>
                          </span>
                        </span>
                      ) : (
                      <span className={s.keys}>
                        {it.keys.map((combo, i) => (
                          <span key={i} className={s.keys}>
                            {i > 0 && <span className={s.or}>or</span>}
                            {/* Not by the key's own name: twice Esc is two of them. */}
                            {keysFor(combo, mac).map((k, n) => (
                              <kbd key={n} className={s.kbd}>
                                {k}
                              </kbd>
                            ))}
                          </span>
                        ))}
                      </span>
                      )}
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
