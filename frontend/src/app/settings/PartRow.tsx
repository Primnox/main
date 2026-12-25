/* One of the two optional downloads: the Privacy Mirror's model (Settings › Privacy & Security) and the
 * models that search memory (Settings › General). The installer asks about both (installer/); here one can
 * change one's mind (backend models/parts.py). */

import { useCallback, useEffect, useRef, useState } from 'react';
import { Badge, Button, Caption1, MessageBar, MessageBarBody, ProgressBar, Text } from '@fluentui/react-components';
import { api, friendlyError, type Part, type PartState } from '../../lib/crs';
import { useSettingsStyles } from './shared';

const mb = (bytes: number) => `${Math.round(bytes / 1_000_000)} MB`;

const TITLE: Record<Part, string> = { mirror: 'Detection model', memory: 'Memory search models' };

const LABEL: Record<PartState['status'], { color: 'success' | 'warning' | 'danger' | 'informative'; label: string }> = {
  ready: { color: 'success', label: 'Ready' },
  loading: { color: 'warning', label: 'Getting ready' },
  failed: { color: 'danger', label: 'Failed' },
  declined: { color: 'informative', label: 'Not installed' },
  not_started: { color: 'informative', label: 'Not loaded yet' },
};

/** What the row says under its title. */
export function partLine(part: Part, state: PartState): string {
  const size = mb(state.bytes);
  if (part === 'memory') {
    return {
      ready: 'Memory is searched by meaning, not only by the same words.',
      loading: 'Getting them. Until then memory is searched by its words.',
      failed: 'They could not be downloaded. Memory is searched by its words, and Primnox tries again by itself.',
      declined: `Memory is searched by its words only. With them (${size}) “what pets do I have” finds “my dog is called Biscuit”.`,
      not_started: `They load when they are needed. The first time they are downloaded, ${size}.`,
    }[state.status];
  }
  return {
    ready: 'It finds names and addresses, beside the emails, cards and keys that are found by their form.',
    loading: state.came
      ? `Downloaded ${mb(state.came)} of ${size}. Messages to cloud models wait until it is ready.`
      : 'Messages to cloud models wait until it is ready.',
    failed: 'It could not be downloaded or read, so messages to cloud models are not sent. Try again, or go on without it.',
    declined: `Names and addresses go to cloud models as you write them. Emails, phone numbers, cards and keys are still hidden. The model is ${size}.`,
    not_started: `It loads the first time a message goes to a cloud model. If it isn’t here yet it is downloaded, ${size}.`,
  }[state.status];
}

export function PartRow({ part }: { part: Part }) {
  const s = useSettingsStyles();
  const [state, setState] = useState<PartState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const timer = useRef<number>();

  const load = useCallback(() => {
    window.clearTimeout(timer.current);
    api.parts().then((all) => {
      setState(all[part]);
      setError(null);
      if (all[part].status === 'loading') timer.current = window.setTimeout(load, 1500);
    }).catch((e) => setError(friendlyError(e, 'Primnox couldn’t check this download.')));
  }, [part]);

  useEffect(() => {
    load();
    return () => window.clearTimeout(timer.current);
  }, [load]);

  const choose = async (wanted: boolean) => {
    setBusy(true);
    try {
      setState((await api.choosePart(part, wanted))[part]);
      load();
    } catch (e) {
      setError(friendlyError(e, 'Could not change that. Nothing is different.'));
    } finally {
      setBusy(false);
    }
  };

  const status = state?.status;
  const badge = status && LABEL[status];
  return (
    <>
      <div className={s.row}>
        <div className={s.rowText}>
          <Text weight="semibold">{TITLE[part]}</Text>
          {state && <Caption1 className={s.sub}>{partLine(part, state)}</Caption1>}
        </div>
        {badge && <Badge appearance="tint" color={badge.color}>{badge.label}</Badge>}
        {status && status !== 'declined' && (
          <Button size="small" appearance="subtle" disabled={busy} onClick={() => void choose(false)}>Go without it</Button>
        )}
        {(status === 'declined' || status === 'failed' || status === 'not_started') && (
          <Button size="small" appearance="primary" disabled={busy} onClick={() => void choose(true)}>
            {status === 'failed' ? 'Try again' : 'Get it'}
          </Button>
        )}
      </div>
      {status === 'loading' && !!state?.came && (
        <ProgressBar value={Math.min(state.came, state.bytes)} max={state.bytes} aria-label={`${TITLE[part]}: download`} />
      )}
      {error && (
        <MessageBar intent="error" layout="multiline"><MessageBarBody>{error}</MessageBarBody></MessageBar>
      )}
    </>
  );
}
