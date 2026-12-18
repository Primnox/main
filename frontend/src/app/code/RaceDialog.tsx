import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Badge,
  Body1,
  Button,
  Caption1,
  Checkbox,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  Field,
  MessageBar,
  MessageBarBody,
  Radio,
  RadioGroup,
  Textarea,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { DeskTitle } from '../desk/DeskTitle';
import { Dialog } from '../Dialog';
import { GooSpinner } from '@primnox/ui';
import { api, type CodeRace, type ModelProfileRow } from '../../lib/crs';
import { codeError } from './errors';

/* Race: the same request to two to four models, each in a worktree of its
   own. The dialog picks up where an unfinished race in this folder left
   off, follows the attempts by itself while they work, and keeps the one
   the person chooses (merged into the folder's branch; the rest removed). */

const FINAL = new Set(['completed', 'cancelled', 'failed', 'gone']);
const STATUS_COLOR: Record<string, 'success' | 'danger' | 'informative' | 'subtle' | 'warning'> = {
  completed: 'success',
  failed: 'danger',
  cancelled: 'subtle',
  gone: 'subtle',
  running: 'informative',
  queued: 'informative',
  waiting: 'warning',
};

const useStyles = makeStyles({
  surface: { maxWidth: '720px', width: 'min(720px, 96vw)' },
  body: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  muted: { color: tokens.colorNeutralForeground3 },
  models: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: '2px' },
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground3,
  },
  grow: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  mono: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200 },
  add: { color: tokens.colorPaletteGreenForeground1 },
  del: { color: tokens.colorPaletteRedForeground1 },
});

/* The models a race starts with, unless the person changes them: the one in
   use, then the favourites, up to four. */
export function defaultRaceModels(profiles: ModelProfileRow[], favourites: string[]): string[] {
  const local = (url: string) => /^https?:\/\/(127\.|localhost\b|\[::1\])/i.test(url);
  const usable = profiles.filter((p) => p.active || p.has_key || local(p.base_url)).map((p) => p.name);
  const order = [...profiles.filter((p) => p.active).map((p) => p.name), ...favourites, ...usable];
  return [...new Set(order.filter((n) => usable.includes(n)))].slice(0, 4);
}

export function RaceDialog({
  open,
  folder,
  initialPrompt,
  onClose,
  onOpenSession,
}: {
  open: boolean;
  folder: string;
  initialPrompt?: string;
  onClose: () => void;
  onOpenSession: (id: string) => void;
}) {
  const s = useStyles();
  const [profiles, setProfiles] = useState<ModelProfileRow[] | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [prompt, setPrompt] = useState('');
  const [mode, setMode] = useState<'edits' | 'ask'>('edits');
  const [race, setRace] = useState<CodeRace | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);

  /* On open: the models, and an unfinished race in this folder if there is one. */
  useEffect(() => {
    if (!open) return;
    setError(null);
    setNote(null);
    setPrompt(initialPrompt ?? '');
    api
      .models()
      .then((m) => {
        setProfiles(m.profiles);
        setPicked(defaultRaceModels(m.profiles, m.favourites ?? []));
      })
      /* A list that failed to load was taken as an empty one, and the dialog
         said to set up two models in Settings: wrong advice for a lost connection. */
      .catch((e) => {
        setProfiles([]);
        setError(`Could not read your models. ${codeError(e)}`);
      });
    api
      .codeRaces(folder)
      .then((r) => {
        const live = r.races.find((x) => !x.winner);
        return live ? api.codeRace(live.id).then(setRace) : setRace(null);
      })
      // Unsaid, a race still running here looked like none: one could be started over it.
      .catch((e) => {
        setRace(null);
        setError(`Could not check for a race already running in this folder. ${codeError(e)}`);
      });
  }, [open, folder, initialPrompt]);

  /* Follow the attempts while any is still working. */
  const working = !!race && !race.winner && race.entries.some((e) => !FINAL.has(e.status));
  const raceId = race?.id;
  const timer = useRef<number | null>(null);
  useEffect(() => {
    if (!open || !working || !raceId) return;
    timer.current = window.setInterval(() => {
      api.codeRace(raceId).then(setRace).catch(() => undefined);
    }, 3000);
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, [open, working, raceId]);

  const toggle = (name: string, on: boolean) =>
    setPicked((p) => (on ? (p.length >= 4 ? p : [...p, name]) : p.filter((n) => n !== name)));

  const start = () => {
    setBusy(true);
    setError(null);
    api
      .startCodeRace({ folder, prompt: prompt.trim(), models: picked, mode })
      .then(setRace)
      .catch((e) => setError(codeError(e)))
      .finally(() => setBusy(false));
  };

  const keep = useCallback(
    (conversationId: string, model: string) => {
      if (!race) return;
      setBusy(true);
      setError(null);
      api
        .pickCodeRace(race.id, conversationId)
        .then((r) => {
          setNote(r.merged ? `Kept ${model}: merged into the folder's branch. The other attempts are removed.` : `Kept ${model}.`);
          setRace(null);
        })
        .catch((e) => setError(codeError(e)))
        .finally(() => setBusy(false));
    },
    [race],
  );

  const discard = () => {
    if (!race) return;
    setBusy(true);
    api
      .discardCodeRace(race.id)
      .then(() => {
        setRace(null);
        setNote('Every attempt was thrown away.');
      })
      .catch((e) => setError(codeError(e)))
      .finally(() => setBusy(false));
  };

  const close = useCallback(() => onClose(), [onClose]);

  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && close()}>
      <DialogSurface className={mergeClasses('pnx-window', s.surface)}>
        <DialogBody>
          <DeskTitle small hue={4} drawn={3}>Race models</DeskTitle>
          <DialogContent className={s.body}>
            {error && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{error}</MessageBarBody>
              </MessageBar>
            )}
            {note && (
              <MessageBar intent="success" layout="multiline">
                <MessageBarBody>{note}</MessageBarBody>
              </MessageBar>
            )}
            {race ? (
              <>
                <Body1>{race.prompt}</Body1>
                <Caption1 className={s.muted}>
                  {working ? 'The attempts are working; this updates by itself.' : 'Every attempt has finished. Open one to look closer, then keep the best.'}
                </Caption1>
                <div className={s.list}>
                  {race.entries.map((e) => (
                    <div key={e.conversation_id} className={s.row}>
                      <Badge appearance="tint" color={STATUS_COLOR[e.status] ?? 'subtle'}>
                        {e.status}
                      </Badge>
                      <div className={s.grow}>
                        <Body1>{e.model}</Body1>
                        <Caption1 className={s.mono}>
                          {e.files} file{e.files === 1 ? '' : 's'} · <span className={s.add}>+{e.insertions}</span>{' '}
                          <span className={s.del}>−{e.deletions}</span> · {e.branch}
                        </Caption1>
                      </div>
                      {/* Every row's buttons had the same two names; each now says whose attempt it is. */}
                      <Button size="small" appearance="subtle" aria-label={`Open ${e.model}'s attempt`} onClick={() => onOpenSession(e.conversation_id)}>
                        Open
                      </Button>
                      <Button size="small" appearance="primary" disabled={busy || !FINAL.has(e.status) || !e.exists}
                        aria-label={`Keep this one: ${e.model}'s attempt`}
                        onClick={() => keep(e.conversation_id, e.model)}>
                        Keep this one
                      </Button>
                    </div>
                  ))}
                </div>
              </>
            ) : (
              <>
                <Caption1 className={s.muted}>
                  Each model gets the same request in a worktree of its own, so the attempts never touch each other or your folder. You keep one; it is
                  merged into the folder’s branch. Needs a git repository with at least one commit.
                </Caption1>
                <Field label="What each model should do">
                  <Textarea value={prompt} onChange={(_, d) => setPrompt(d.value)} resize="vertical" rows={4} />
                </Field>
                <Field label={`Models (${picked.length} of 2–4)`}>
                  {profiles == null ? (
                    <GooSpinner size="small" />
                  ) : profiles.length < 2 && !error ? (
                    <Caption1 className={s.muted}>A race needs at least two models set up in Settings → Models.</Caption1>
                  ) : (
                    <div className={s.models}>
                      {profiles.map((p) => (
                        <Checkbox key={p.name} label={p.name} checked={picked.includes(p.name)}
                          disabled={!picked.includes(p.name) && picked.length >= 4}
                          onChange={(_, d) => toggle(p.name, !!d.checked)} />
                      ))}
                    </div>
                  )}
                </Field>
                <RadioGroup layout="horizontal" value={mode} onChange={(_, d) => setMode(d.value as 'edits' | 'ask')}>
                  <Radio value="edits" label="Edit without asking (each in its own worktree)" />
                  <Radio value="ask" label="Ask before edits" />
                </RadioGroup>
              </>
            )}
          </DialogContent>
          <DialogActions>
            {race && !race.winner && (
              <Button appearance="subtle" disabled={busy} onClick={discard}>
                Throw all away
              </Button>
            )}
            {!race && (
              <Button appearance="primary" disabled={busy || !prompt.trim() || picked.length < 2} onClick={start}>
                {busy ? 'Starting…' : 'Start race'}
              </Button>
            )}
            <Button appearance="secondary" onClick={close}>
              Close
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
