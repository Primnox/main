import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Card,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Dropdown,
  Input,
  Menu,
  MenuDivider,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  MessageBar,
  MessageBarBody,
  Option,
  Text,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { AllModels } from '../AllModels';
import { Dialog } from '../Dialog';
import { BusyIcon, GooSpinner, onDeviceFor, PnxAdd, PnxCheckCircleFilled, PnxDelete, PnxDownload, PnxEdit, PnxMore, PnxNote, PnxPin, PnxPinFilled, PnxPinOff, PnxPlug, PnxRefresh, PnxUpload } from '@primnox/ui';
import { api, type ConnectionTest, type ModelHealth, type ModelProfileRow, type ModelProfiles, errorText } from '../../lib/crs';
import { IS_REMOTE, IS_WEB } from '../../lib/platform';
import { GuideInline } from './GuideInline';
import { ProfileDialog } from './ProfileDialog';
import { CouldntLoad } from '../CouldntLoad';
import { Section, StatusDot, useSettingsStyles, type Tone } from './shared';
import { isComposing } from '../../lib/keys';

const useStyles = makeStyles({
  modelPicker: { minWidth: '160px', maxWidth: '240px' },
  /* Off the warning above it, and the dot off the word. */
  ollamaLine: { marginTop: tokens.spacingVerticalS, gap: '6px' },
  noteRow: { display: 'flex', gap: tokens.spacingHorizontalS, marginTop: tokens.spacingVerticalS },
  noteInput: { flex: 1 },
  detail: {
    marginTop: tokens.spacingVerticalS,
    paddingTop: tokens.spacingVerticalS,
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  hiddenInput: { display: 'none' },
  oneLine: { minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
});

const modelName = (m: string) => m;

/* Status comes from two sources that can disagree, and the disagreement is
   the interesting part: a probe says whether the endpoint answers right now,
   a circuit says what the chain learned from real turns. A provider that
   probes fine but keeps failing mid-conversation is exactly what a single
   indicator would hide. */
function statusOf(benched: boolean, tested: ConnectionTest | undefined, p: ModelProfileRow): { tone: Tone; label: string } {
  if (benched) return { tone: 'warn', label: 'paused after failures' };
  if (tested) {
    return tested.ok
      ? { tone: 'ok', label: `reachable · ${Math.round(tested.latency_ms)} ms` }
      : { tone: 'bad', label: tested.reason.replace(/_/g, ' ') };
  }
  if (!onDeviceFor(p.kind, p.base_url) && !p.has_key && p.kind !== 'gateway') return { tone: 'warn', label: 'no key' };
  return { tone: 'idle', label: 'not tested' };
}

/* The providers you configured, and whether each still works.
 *
 * Keys are never read back to this screen; `has_key` is the whole surface.
 * Export is keyless for the same reason, and goes to the clipboard because a
 * synthesised download is not guaranteed to reach a save dialog in the
 * desktop shell.
 */
export function ProvidersSection({ refreshKey, onChanged }: { refreshKey: number; onChanged: () => void }) {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [data, setData] = useState<ModelProfiles | null>(null);
  const [unread, setUnread] = useState<string | null>(null);
  const [health, setHealth] = useState<ModelHealth | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [tested, setTested] = useState<Record<string, ConnectionTest>>({});
  const [noting, setNoting] = useState<string | null>(null);
  const [noteDraft, setNoteDraft] = useState('');
  const [dialog, setDialog] = useState<{ open: boolean; editing: ModelProfileRow | null }>({ open: false, editing: null });
  const [finding, setFinding] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<ModelProfileRow | null>(null);
  const [message, setMessage] = useState<{ intent: 'success' | 'error' | 'info'; text: string } | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const load = useCallback(() => {
    api.models().then((d) => { setData(d); setUnread(null); }).catch((e) => setUnread(errorText(e)));
    api.modelHealth().then(setHealth).catch(() => setHealth(null));
  }, []);
  useEffect(load, [load, refreshKey]);

  /* Circuits are keyed endpoint|model; matching the endpoint lets a row show
     the state of whichever model it has selected right now. */
  const benchedEndpoints = useMemo(
    () => new Set((health?.circuits ?? []).filter((c) => c.open).map((c) => c.key.split('|')[0].replace(/\/$/, ''))),
    [health],
  );

  const act = async (name: string, run: () => Promise<ModelProfiles | void>, after?: () => void) => {
    setBusy(name);
    setMessage(null);
    try {
      const next = await run();
      if (next && 'profiles' in next) setData(next);
      after?.();
    } catch (e) {
      setMessage({ intent: 'error', text: errorText(e, 'That did not work.') });
    } finally {
      setBusy(null);
    }
  };

  const profiles = data?.profiles ?? [];
  const favourites = data?.favourites ?? [];
  const notes = data?.notes ?? {};
  const sorted = useMemo(
    () =>
      [...profiles].sort(
        (a, b) =>
          Number(favourites.includes(b.name)) - Number(favourites.includes(a.name)) ||
          Number(b.active) - Number(a.active) ||
          a.name.localeCompare(b.name),
      ),
    [profiles, favourites],
  );

  const test = (name: string) =>
    act(name, async () => {
      const result = await api.testProfile(name);
      setTested((t) => ({ ...t, [name]: result }));
      api.modelHealth().then(setHealth).catch(() => undefined);
    });

  const exportProfiles = () =>
    act('__export__', async () => {
      const payload = await api.exportProfiles();
      await navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
      setMessage({ intent: 'success', text: 'Copied to the clipboard, without any keys.' });
    });

  const importProfiles = (file: File) =>
    act('__import__', async () => {
      let parsed: unknown;
      try {
        parsed = JSON.parse(await file.text());
      } catch {
        throw new Error(`${file.name} is not JSON.`);
      }
      const next = await api.importProfiles(parsed);
      setMessage({ intent: 'success', text: 'Imported. Keys are never part of an export, so add them to each profile.' });
      onChanged();
      return next;
    });

  return (
    <Section
      title="Your providers"
      lead={
        IS_WEB
          ? 'What you configured, and whether it still works. Keys stay in this browser and are never shown here.'
          : 'What you configured, and whether it still works. Keys live in the OS keyring and are never shown here.'
      }
      actions={
        <>
          <Button appearance="primary" size="small" icon={<PnxAdd />} onClick={() => setDialog({ open: true, editing: null })}>
            Add provider
          </Button>
          <Tooltip content="Test every provider" relationship="label">
            <Button
              appearance="subtle"
              size="small"
              icon={busy === '__all__' ? <BusyIcon kind="network" /> : <PnxPlug />}
              disabled={busy !== null || profiles.length === 0}
              onClick={() =>
                act('__all__', async () => {
                  const { results } = await api.testAllProfiles();
                  setTested(Object.fromEntries(results.map((r) => [r.profile, r])));
                  api.modelHealth().then(setHealth).catch(() => undefined);
                })
              }
            />
          </Tooltip>
          <Tooltip content="Refresh every model list" relationship="label">
            <Button
              appearance="subtle"
              size="small"
              icon={busy === '__discover__' ? <BusyIcon kind="network" /> : <PnxRefresh />}
              disabled={busy !== null || profiles.length === 0}
              onClick={() => act('__discover__', () => api.discoverAllModels())}
            />
          </Tooltip>
          {/* Export and import happen on the PC itself (remote/policy.py). */}
          {!IS_REMOTE && (
            <>
              <Tooltip content="Copy an export (no keys)" relationship="label">
                <Button appearance="subtle" size="small" icon={<PnxDownload />} disabled={profiles.length === 0} onClick={exportProfiles} />
              </Tooltip>
              <Tooltip content="Import from a file" relationship="label">
                <Button appearance="subtle" size="small" icon={<PnxUpload />} onClick={() => fileInput.current?.click()} />
              </Tooltip>
            </>
          )}
          <input
            ref={fileInput}
            type="file"
            accept="application/json"
            className={styles.hiddenInput}
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = '';
              if (f) importProfiles(f);
            }}
          />
        </>
      }
    >
      {message && (
        <MessageBar intent={message.intent} layout="multiline">
          <MessageBarBody>{message.text}</MessageBarBody>
        </MessageBar>
      )}
      {data && !data.keyring && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>No OS keyring on this machine — profiles save, but keys cannot.</MessageBarBody>
        </MessageBar>
      )}
      {data?.ollama && (
        <Caption1 className={mergeClasses(s.status, styles.ollamaLine)}>
          <StatusDot tone={data.ollama.running ? 'ok' : 'warn'} />
          Ollama{' '}
          {data.ollama.running
            ? `running · ${data.ollama.models.length} model${data.ollama.models.length === 1 ? '' : 's'} installed`
            : `not reachable at ${data.ollama.host}`}
        </Caption1>
      )}

      {unread && <CouldntLoad what="your providers" error={unread} retry={load} />}
      {!data && !unread && <GooSpinner size="small" />}
      {data && sorted.length === 0 && (
        <Caption1 className={s.sub}>
          Nothing configured. Add Ollama to use a model on this device with no account, or a service such as OpenRouter with its API key.
        </Caption1>
      )}

      {sorted.map((p) => {
        const result = tested[p.name];
        const status = statusOf(benchedEndpoints.has(p.base_url.replace(/\/$/, '')), result, p);
        const pinned = favourites.includes(p.name);
        const local = onDeviceFor(p.kind, p.base_url);
        const choices = p.models?.length ? p.models : p.model ? [p.model] : [];
        return (
          <Card key={p.name} className={s.card}>
            <div className={s.sectionHead}>
              <div className={s.cardMain}>
                <div className={s.titleLine}>
                  <StatusDot tone={status.tone} />
                  <Text weight="semibold">{p.name}</Text>
                  {pinned && <PnxPinFilled fontSize={12} aria-label="Pinned" />}
                  <Badge appearance="tint" size="small" color={local ? 'success' : 'informative'}>
                    {local ? 'On device' : p.kind === 'gateway' ? 'Gateway' : 'Cloud'}
                  </Badge>
                  {p.active && (
                    <span className={mergeClasses(s.status, s.ok)}>
                      <PnxCheckCircleFilled fontSize={14} /> Active
                    </span>
                  )}
                </div>
                <Caption1 className={s.sub}>
                  {`${status.label} · ${p.base_url}`}
                </Caption1>
              </div>
              <div className={s.cardActions}>
                {choices.length > 12 ? (
                  // Hundreds of names in a list that can't be searched.
                  <Button size="small" className={styles.modelPicker} disabled={busy !== null} aria-label={`Model for ${p.name}`} title={p.model} onClick={() => setFinding(p.name)}>
                    <span className={styles.oneLine}>{modelName(p.model) || 'Choose a model…'}</span>
                  </Button>
                ) : (
                <Dropdown
                  className={styles.modelPicker}
                  size="small"
                  aria-label={`Model for ${p.name}`}
                  value={modelName(p.model)}
                  placeholder={choices.length ? 'Choose a model' : 'No models yet'}
                  selectedOptions={[p.model]}
                  disabled={busy !== null}
                  onOptionSelect={(_, d) =>
                    d.optionValue && d.optionValue !== p.model && act(p.name, () => api.useModel(p.name, d.optionValue!), onChanged)
                  }
                >
                  {choices.map((m) => (
                    <Option key={m} value={m} text={modelName(m)}>
                      {modelName(m)}
                    </Option>
                  ))}
                </Dropdown>
                )}
                <Button size="small" disabled={busy !== null} onClick={() => test(p.name)} icon={busy === p.name ? <BusyIcon kind="network" /> : undefined}>
                  Test
                </Button>
                {!p.active && (
                  <Button size="small" appearance="primary" disabled={busy !== null || !p.model} title={p.model ? undefined : 'Choose a model for it first'} onClick={() => act(p.name, () => api.activateModel(p.name), onChanged)}>
                    Use
                  </Button>
                )}
                <Menu>
                  <MenuTrigger disableButtonEnhancement>
                    <Button size="small" appearance="subtle" icon={<PnxMore />} aria-label={`More for ${p.name}`} />
                  </MenuTrigger>
                  <MenuPopover>
                    <MenuList>
                      <MenuItem icon={<PnxEdit />} onClick={() => setDialog({ open: true, editing: p })}>
                        Edit
                      </MenuItem>
                      <MenuItem icon={<PnxRefresh />} onClick={() => act(p.name, () => api.discoverModels(p.name))}>
                        Refresh model list
                      </MenuItem>
                      <MenuItem
                        icon={pinned ? <PnxPinOff /> : <PnxPin />}
                        onClick={() =>
                          act(p.name, async () => {
                            const { favourites: next } = await api.favouriteProfile(p.name, !pinned);
                            setData((d) => (d ? { ...d, favourites: next } : d));
                          })
                        }
                      >
                        {pinned ? 'Unpin' : 'Pin to top'}
                      </MenuItem>
                      <MenuItem
                        icon={<PnxNote />}
                        onClick={() => {
                          setNoting(p.name);
                          setNoteDraft(notes[p.name] ?? '');
                        }}
                      >
                        {notes[p.name] ? 'Edit note' : 'Add note'}
                      </MenuItem>
                      <MenuDivider />
                      <MenuItem icon={<PnxDelete />} onClick={() => setDeleting(p)}>
                        Delete
                      </MenuItem>
                    </MenuList>
                  </MenuPopover>
                </Menu>
              </div>
            </div>

            {/* The provider's own words: "insufficient balance" tells the user
                something a generic "connection failed" would throw away. */}
            {result && !result.ok && (
              <Caption1 className={mergeClasses(styles.detail, s.bad)}>{result.error}</Caption1>
            )}
            {result?.ok && result.models.length > 0 && (
              <Caption1 className={mergeClasses(styles.detail, s.sub)}>
                {result.models.length} model{result.models.length === 1 ? '' : 's'} offered. Completions weren't tested — some
                endpoints list models and still refuse them.
              </Caption1>
            )}
            {notes[p.name] && noting !== p.name && <Caption1 className={mergeClasses(styles.detail, s.sub)}>{notes[p.name]}</Caption1>}
            {noting === p.name && (
              <div className={styles.noteRow}>
                <Input
                  className={styles.noteInput}
                  value={noteDraft}
                  placeholder="Which account does this bill to?"
                  onChange={(_, d) => setNoteDraft(d.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !isComposing(e)) {
                      act(p.name, async () => {
                        const { notes: next } = await api.noteProfile(p.name, noteDraft);
                        setData((d) => (d ? { ...d, notes: next } : d));
                        setNoting(null);
                      });
                    }
                    if (e.key === 'Escape') setNoting(null);
                  }}
                  autoFocus
                />
                <Button
                  size="small"
                  appearance="primary"
                  onClick={() =>
                    act(p.name, async () => {
                      const { notes: next } = await api.noteProfile(p.name, noteDraft);
                      setData((d) => (d ? { ...d, notes: next } : d));
                      setNoting(null);
                    })
                  }
                >
                  Save
                </Button>
                <Button size="small" appearance="subtle" onClick={() => setNoting(null)}>
                  Cancel
                </Button>
              </div>
            )}
          </Card>
        );
      })}

      {sorted.length > 0 && <GuideInline slug="when-a-provider-breaks" label="Something stopped working" />}

      <ProfileDialog
        open={dialog.open}
        editing={dialog.editing}
        onClose={() => setDialog({ open: false, editing: null })}
        onSaved={(next) => {
          setData(next);
          onChanged();
        }}
      />

      <AllModels open={!!finding} only={finding ?? undefined} profiles={profiles} onClose={() => setFinding(null)} onFound={load}
        onChoose={(name, model) => void act(name, () => api.useModel(name, model), onChanged)} />

      <Dialog open={!!deleting} onOpenChange={(_, d) => !d.open && setDeleting(null)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Delete {deleting?.name}?</DialogTitle>
            <DialogContent>
              The profile and its stored key are removed from this device.
              {deleting?.active && ' It is the active provider, so choose another one afterwards.'}
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setDeleting(null)}>
                Cancel
              </Button>
              <Button
                appearance="primary"
                onClick={() => {
                  const target = deleting;
                  setDeleting(null);
                  if (target) act(target.name, () => api.deleteProfile(target.name), onChanged);
                }}
              >
                Delete
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </Section>
  );
}
