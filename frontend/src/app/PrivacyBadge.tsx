import { useEffect, useState } from 'react';
import { Caption1, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { onDeviceFor, PnxShield, PnxShieldFilled, PnxShieldProhibited } from '@primnox/ui';
import { api } from '../lib/crs';
import { onModelChange } from '../lib/modelLabel';

const useStyles = makeStyles({
  badge: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS, whiteSpace: 'nowrap', flexShrink: 0 },
  on: { color: tokens.colorPaletteGreenForeground1 },
  off: { color: tokens.colorPaletteRedForeground1 },
  local: { color: tokens.colorNeutralForeground3 },
});

type State =
  | { kind: 'loading' }
  | { kind: 'local'; profile: string }
  | { kind: 'on'; profile: string }
  | { kind: 'partly'; profile: string }
  | { kind: 'off'; profile: string };

/* Whether anything is protecting this turn, next to the thing that sends it.
 *
 * PrivacyMirror reports what was replaced after the fact, and says nothing
 * when nothing matched. But "nothing matched" and "the mirror was off" look
 * identical in a transcript, and only one of them is safe. This carries that
 * distinction, which is why it belongs in the composer rather than the
 * transcript: it is a property of the next message, not the last one.
 *
 * A local provider is its own third state. Scrubbing a turn that never leaves
 * the machine would be theatre, so the mirror correctly does nothing there —
 * reporting that as "off" would read as a warning about a situation that is
 * strictly safer than the one it warns about.
 */
/* `compact` drops the word and keeps the shield: in a narrow composer the
 * label pushed the model name off the edge. The tooltip still says it, and
 * labels the shield for a screen reader. */
export function PrivacyBadge({ compact = false }: { compact?: boolean } = {}) {
  const styles = useStyles();
  const [state, setState] = useState<State>({ kind: 'loading' });

  useEffect(() => {
    let live = true;
    /* Which profile is actually serving turns comes from /models' `active`
       flag, not from settings' provider.active_profile — that key goes stale
       (it read the name of a hosted one here while Ollama was serving every turn) and a
       badge built on it reported protection for unscrubbed turns. */
    // Again whenever the model changes: it went on saying "On device" after a switch to a hosted one.
    const look = () => {
      Promise.all([api.models(), api.describeSettings()])
        .then(([m, s]) => {
          if (!live) return;
          const active = (m.profiles ?? []).find((p: any) => p.active);
          const name = String(active?.name ?? 'the current model');
          if (onDeviceFor(active?.kind, active?.base_url)) {
            setState({ kind: 'local', profile: name });
            return;
          }
          // An absent value is on — the gateway's own default, and Settings →
          // Privacy reads it the same way. Requiring a stored 'on' told every
          // fresh install "Not protected" while each turn was being scrubbed.
          const mirror = s.stored?.['privacy.mirror_enabled'] ?? 'on';
          // Without its model (the person's choice) the Mirror knows no names: “Protected” would say too much.
          const partly = s.status?.privacy_model === 'declined';
          setState({ kind: mirror === 'off' ? 'off' : partly ? 'partly' : 'on', profile: name });
        })
        .catch(() => {
          // Unknown is not "off". Saying nothing is honest; claiming protection
          // that could not be confirmed is not.
          if (live) setState({ kind: 'loading' });
        });
    };
    look();
    const stop = onModelChange(look);
    return () => {
      live = false;
      stop();
    };
  }, []);

  if (state.kind === 'loading') return null;

  if (state.kind === 'local') {
    return (
      <Tooltip content={`${state.profile} runs on this device — nothing is sent out`} relationship="label">
        <span className={mergeClasses(styles.badge, styles.local)}>
          <PnxShield fontSize={14} />
          {!compact && <Caption1>On device</Caption1>}
        </span>
      </Tooltip>
    );
  }

  const on = state.kind !== 'off';
  const partly = state.kind === 'partly';
  return (
    <Tooltip
      content={
        on
          ? partly
            ? `Emails, phone numbers, cards and keys are replaced before anything reaches ${state.profile}. Names and addresses are not: the detection model isn’t installed`
            : `Personal details are replaced before anything reaches ${state.profile}`
          : `Privacy Mirror is off — messages reach ${state.profile} unchanged`
      }
      relationship="label"
    >
      <span className={mergeClasses(styles.badge, on ? styles.on : styles.off)}>
        {on ? <PnxShieldFilled fontSize={14} /> : <PnxShieldProhibited fontSize={14} />}
        {!compact && <Caption1>{partly ? 'Partly protected' : on ? 'Protected' : 'Not protected'}</Caption1>}
      </span>
    </Tooltip>
  );
}
