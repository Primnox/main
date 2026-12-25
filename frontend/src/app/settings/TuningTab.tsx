import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  MessageBar,
  MessageBarBody,
  SearchBox,
  Slider,
  SpinButton,
  Subtitle2,
  Text,
  Title2,
  Tooltip,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { GooSpinner, PnxRefreshBack } from '@primnox/ui';
import { api, errorText, type Tunable } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { useSettingsStyles } from './shared';

const GROUPS: Record<string, string> = {
  context: 'Context window',
  knowledge: 'Knowledge graph',
  live: 'Conversation graph',
  calendar: 'Calendar',
  memory: 'Memory',
  facts: 'Facts graph',
  assets: 'Documents',
  scheduler: 'Streaming',
  skills: 'Skills',
  tools: 'Tools',
  models: 'Providers',
};
const ORDER = Object.keys(GROUPS);

const useStyles = makeStyles({
  toolbar: {
    position: 'sticky',
    top: 0,
    zIndex: 1,
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} 0`,
    backgroundColor: tokens.colorNeutralBackground3,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    marginBottom: tokens.spacingVerticalM,
  },
  push: { marginLeft: 'auto', display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'center' },
  group: { marginBottom: tokens.spacingVerticalXL },
  knob: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) 110px auto',
    alignItems: 'center',
    columnGap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalS} 0`,
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  knobText: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS, minWidth: 0 },
  slider: { gridColumn: '1 / -1', width: '100%' },
  /* Fluent marks every step on the rail. Past a couple of dozen they run
     together into a dashed line (2–8 in 0.05s is 120 marks), so they go. */
  railNoMarks: { '::before': { backgroundImage: 'none' } },
  meta: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXS },
});

/* The most step marks a slider shows before they stop being countable. */
const MAX_MARKS = 24;

/* Every number the runtime reads, as a control.
 *
 * Nothing restates the registry: the label is its `summary`, the helper is its
 * `cost`, the bounds are its min/max and the step follows its type. A value set
 * by environment variable outranks anything saved, so that knob is disabled and
 * says which variable to change — a control whose change is silently discarded
 * is worse than no control.
 */
export function TuningTab() {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [rows, setRows] = useState<Tunable[] | null>(null);
  const [unread, setUnread] = useState<string | null>(null);
  const [draft, setDraft] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ intent: 'success' | 'warning' | 'error'; text: string } | null>(null);
  const [query, setQuery] = useState('');
  const [confirmReset, setConfirmReset] = useState(false);

  const load = useCallback(() => {
    api
      .tunables()
      .then((d) => {
        setRows(d.tunables ?? []);
        setDraft({});
        setUnread(null);
      })
      .catch((e) => setUnread(errorText(e)));
  }, []);
  useEffect(load, [load]);

  const dirty = Object.keys(draft).length;

  const save = async () => {
    setBusy(true);
    setNote(null);
    try {
      const result: any = await api.setTunables(draft);
      setRows(result.tunables ?? []);
      setDraft({});
      // Out-of-range values are clamped and reported, not refused — a silent
      // success would hide that what landed isn't what was typed.
      const rejected = Object.entries(result.rejected ?? {});
      setNote(
        rejected.length
          ? { intent: 'warning', text: rejected.map(([k, why]) => `${k}: ${why}`).join(' · ') }
          : { intent: 'success', text: 'Saved. Applies from the next turn.' },
      );
    } catch (e) {
      setNote({ intent: 'error', text: e instanceof Error ? e.message : 'Could not save.' });
    } finally {
      setBusy(false);
    }
  };

  const reset = async (key?: string) => {
    setBusy(true);
    setNote(null);
    try {
      const result: any = await api.resetTunable(key);
      setRows(result.tunables ?? []);
      setDraft((d) => {
        if (!key) return {};
        const { [key]: _drop, ...rest } = d;
        return rest;
      });
      if (!key) setNote({ intent: 'success', text: 'Every saved value is back to its default.' });
    } catch (e) {
      setNote({ intent: 'error', text: e instanceof Error ? e.message : 'Could not reset.' });
    } finally {
      setBusy(false);
    }
  };

  const grouped = useMemo(() => {
    const q = query.trim().toLowerCase();
    const out = new Map<string, Tunable[]>();
    for (const row of rows ?? []) {
      if (q && !`${row.key} ${row.summary} ${row.cost}`.toLowerCase().includes(q)) continue;
      const prefix = row.key.split('.')[0];
      out.set(prefix, [...(out.get(prefix) ?? []), row]);
    }
    return [...out.entries()].sort(([a], [b]) => (ORDER.indexOf(a) + 1 || 99) - (ORDER.indexOf(b) + 1 || 99));
  }, [rows, query]);

  const savedCount = (rows ?? []).filter((r) => r.source === 'saved').length;

  return (
    <>
      <Title2>Tuning</Title2>
      <Caption1 className={s.lead}>
        Every number the runtime reads, with what moving it costs. Changes apply on the next turn — nothing here needs a
        restart.
      </Caption1>

      <div className={styles.toolbar}>
        <SearchBox placeholder="Search settings" value={query} onChange={(_, d) => setQuery(d.value)} />
        <div className={styles.push}>
          {savedCount > 0 && (
            <Button appearance="subtle" disabled={busy} onClick={() => setConfirmReset(true)}>
              Reset all ({savedCount})
            </Button>
          )}
          {dirty > 0 && (
            <Button appearance="subtle" disabled={busy} onClick={() => setDraft({})}>
              Discard
            </Button>
          )}
          <Button appearance="primary" disabled={busy || dirty === 0} onClick={save}>
            {dirty > 0 ? `Save ${dirty} change${dirty === 1 ? '' : 's'}` : 'Save'}
          </Button>
        </div>
      </div>

      {note && (
        <MessageBar intent={note.intent} layout="multiline">
          <MessageBarBody>{note.text}</MessageBarBody>
        </MessageBar>
      )}
      {unread && <CouldntLoad what="the numbers" error={unread} retry={load} />}
      {rows === null && !unread && <GooSpinner size="small" />}

      {grouped.map(([prefix, group]) => (
        <section key={prefix} className={styles.group}>
          <Subtitle2>{GROUPS[prefix] ?? prefix}</Subtitle2>
          {group.map((t) => {
            const fromEnv = t.source === 'environment';
            const value = draft[t.key] ?? t.value;
            const step = t.type === 'float' ? 0.05 : 1;
            const set = (v: number | null | undefined) => {
              if (v == null || Number.isNaN(v)) return;
              const clamped = Math.min(t.max, Math.max(t.min, t.type === 'int' ? Math.round(v) : v));
              setDraft((d) => {
                if (clamped === t.value) {
                  const { [t.key]: _drop, ...rest } = d;
                  return rest;
                }
                return { ...d, [t.key]: clamped };
              });
            };
            return (
              <div key={t.key} className={styles.knob}>
                <div className={styles.knobText}>
                  <Text weight="semibold">{t.summary}</Text>
                  <Caption1 className={s.sub}>
                    {fromEnv ? `Set by ${t.env} in the environment, which outranks anything saved here. ` : ''}
                    {t.cost}
                  </Caption1>
                </div>
                <SpinButton
                    value={value}
                    min={t.min}
                    max={t.max}
                    step={step}
                    precision={t.type === 'float' ? 2 : 0}
                    disabled={fromEnv || busy}
                    aria-label={t.summary}
                    onChange={(_, d) => set(d.value ?? (d.displayValue !== undefined ? Number(d.displayValue) : undefined))}
                  />
                <div className={styles.meta}>
                  <Badge
                    appearance="tint"
                    size="small"
                    color={fromEnv ? 'warning' : t.source === 'saved' ? 'brand' : draft[t.key] !== undefined ? 'important' : 'informative'}
                  >
                    {draft[t.key] !== undefined ? 'unsaved' : t.source}
                  </Badge>
                  {!fromEnv && t.source === 'saved' && (
                    <Tooltip content={`Back to the default, ${t.default}`} relationship="label">
                      <Button size="small" appearance="subtle" icon={<PnxRefreshBack />} disabled={busy} onClick={() => reset(t.key)} />
                    </Tooltip>
                  )}
                </div>
                <Slider
                  className={styles.slider}
                  rail={{ className: (t.max - t.min) / step > MAX_MARKS ? styles.railNoMarks : undefined }}
                  size="small"
                  min={t.min}
                  max={t.max}
                  step={step}
                  value={value}
                  disabled={fromEnv || busy}
                  aria-label={`${t.summary} slider`}
                  onChange={(_, d) => set(d.value)}
                />
              </div>
            );
          })}
        </section>
      ))}

      <Dialog open={confirmReset} onOpenChange={(_, d) => setConfirmReset(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Reset every saved value?</DialogTitle>
            <DialogContent>
              {savedCount} setting{savedCount === 1 ? '' : 's'} go back to their defaults. Values set by environment variables are
              unaffected.
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setConfirmReset(false)}>
                Cancel
              </Button>
              <Button
                appearance="primary"
                onClick={() => {
                  setConfirmReset(false);
                  reset();
                }}
              >
                Reset all
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </>
  );
}
