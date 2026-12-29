import { useEffect, useMemo, useRef, useState } from 'react';
import { Button, Caption1, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Input, Text, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { GooSpinner, PnxCheck, PnxSearch } from '@primnox/ui';
import { api } from '../lib/crs';
import { isComposing } from '../lib/keys';
import { Dialog } from './Dialog';

/* Every model there is to choose from, found by typing. A provider such as OpenRouter has hundreds, and the menu under
   a message showed the one it was set to: another meant Settings, and a list there that couldn't be searched. */

export type Pickable = { name: string; model: string; active: boolean; models?: string[]; kind?: string };
/** What a provider can be asked for, each once. */
export const modelsOf = (p: Pickable): string[] => [...new Set([...(p.models ?? []), ...(p.model ? [p.model] : [])])].filter(Boolean);

// As many as are read before somebody types; drawing four hundred rows made typing slow.
const SHOWN = 150;
// Providers whose list nobody has asked for yet, asked once while the app is open.
const asked = new Set<string>();

const useStyles = makeStyles({
  surface: { width: 'min(560px, calc(100vw - 32px))' },
  search: { width: '100%' },
  list: { height: 'min(420px, 55vh)', overflowY: 'auto', marginTop: tokens.spacingVerticalS },
  group: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS} ${tokens.spacingVerticalXS}`, color: tokens.colorNeutralForeground3 },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalSNudge} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    cursor: 'pointer',
    ':hover': { backgroundColor: tokens.colorSubtleBackgroundHover },
  },
  at: { backgroundColor: tokens.colorSubtleBackgroundHover },
  check: { flex: 'none', width: '16px', display: 'inline-flex' },
  name: { minWidth: 0, overflowWrap: 'anywhere' },
  quiet: { display: 'block', padding: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
});

export function AllModels({ open, onClose, profiles, only, onChoose, onFound }: {
  open: boolean;
  onClose: () => void;
  profiles: Pickable[];
  /** One provider's alone (Settings › Models). */
  only?: string;
  onChoose: (name: string, model: string) => void;
  /** A provider has said what it has: the list is to be read again. */
  onFound?: () => void;
}) {
  const s = useStyles();
  const [typed, setTyped] = useState('');
  const [at, setAt] = useState(0);
  const [looking, setLooking] = useState<string[]>([]);
  const [silent, setSilent] = useState<string[]>([]);
  const list = useRef<HTMLDivElement>(null);
  const mine = useMemo(() => profiles.filter((p) => !only || p.name === only), [profiles, only]);

  const live = useRef(true);
  useEffect(() => { live.current = true; return () => { live.current = false; }; }, []);
  useEffect(() => {
    if (!open) return;
    setTyped('');
    setAt(0);
    for (const p of mine) {
      if (modelsOf(p).length > 1 || p.kind === 'ollama' || asked.has(p.name)) continue;
      asked.add(p.name);
      setLooking((was) => [...was, p.name]);
      void api.discoverModels(p.name, true)
        .then((r) => {
          if (live.current && (r?.found?.length ?? 0) <= 1) setSilent((was) => [...was, p.name]);
          onFound?.();
        })
        .catch(() => {
          asked.delete(p.name);
          if (live.current) setSilent((was) => [...was, p.name]);
        })
        .finally(() => live.current && setLooking((was) => was.filter((n) => n !== p.name)));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const words = typed.toLowerCase().split(/\s+/).filter(Boolean);
  const found = useMemo(
    () => mine.flatMap((p) => modelsOf(p).filter((m) => words.every((w) => `${p.name} ${m}`.toLowerCase().includes(w))).map((model) => ({ p, model }))),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [mine, typed],
  );
  const shown = found.slice(0, SHOWN);
  const here = Math.min(at, shown.length - 1);

  const go = (to: number) => {
    const next = Math.max(0, Math.min(shown.length - 1, to));
    setAt(next);
    list.current?.querySelector(`[data-at="${next}"]`)?.scrollIntoView?.({ block: 'nearest' });
  };
  const choose = (i: number) => {
    const one = shown[i];
    if (!one) return;
    onClose();
    onChoose(one.p.name, one.model);
  };

  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className={s.surface}>
        <DialogBody>
          <DialogTitle>{only ? `Models from ${only}` : 'All models'}</DialogTitle>
          <DialogContent>
            <Input
              className={s.search}
              value={typed}
              autoFocus
              placeholder="Type a name, e.g. sonnet or qwen"
              contentBefore={<PnxSearch fontSize={16} />}
              onChange={(_, d) => { setTyped(d.value); setAt(0); }}
              input={{ role: 'combobox', 'aria-label': 'Find a model', 'aria-expanded': true, 'aria-controls': 'pnx-all-models', 'aria-activedescendant': shown.length ? `pnx-model-${here}` : undefined }}
              onKeyDown={(e) => {
                if (isComposing(e)) return;
                if (e.key === 'ArrowDown') { e.preventDefault(); go(here + 1); }
                else if (e.key === 'ArrowUp') { e.preventDefault(); go(here - 1); }
                else if (e.key === 'Enter') { e.preventDefault(); choose(here); }
              }}
            />
            <div className={s.list} ref={list} role="listbox" id="pnx-all-models" aria-label="Models">
              {mine.map((p) => {
                const from = shown.findIndex((x) => x.p === p);
                const some = shown.filter((x) => x.p === p);
                const busy = looking.includes(p.name);
                if (!some.length && !busy) return null;
                return (
                  <div key={p.name} role="group" aria-label={p.name}>
                    {!only && (
                      <div className={s.group}>
                        <Caption1>{p.name}</Caption1>
                        {silent.includes(p.name) && <Caption1>· lists no others</Caption1>}
                      </div>
                    )}
                    {some.map((x, j) => {
                      const i = from + j;
                      const on = p.active && p.model === x.model;
                      return (
                        // The arrow keys and Enter work from the box above.
                        // eslint-disable-next-line jsx-a11y/click-events-have-key-events
                        <div key={x.model} id={`pnx-model-${i}`} data-at={i} role="option" aria-selected={on} tabIndex={-1} className={mergeClasses(s.row, i === here && s.at)} onClick={() => choose(i)}>
                          <span className={s.check}>{on && <PnxCheck fontSize={16} />}</span>
                          <Text className={s.name}>{x.model}</Text>
                        </div>
                      );
                    })}
                    {busy && <div className={s.group}><GooSpinner size="extra-tiny" /><Caption1>Asking {p.name} what it has…</Caption1></div>}
                  </div>
                );
              })}
              {!found.length && !looking.length && <Caption1 className={s.quiet}>{typed.trim() ? `No model is called “${typed.trim()}”.` : 'There are no models yet.'}</Caption1>}
              {found.length > shown.length && <Caption1 className={s.quiet}>{found.length - shown.length} more. Type a part of the name to find one.</Caption1>}
            </div>
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>Close</Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
