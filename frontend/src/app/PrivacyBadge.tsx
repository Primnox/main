import { useEffect, useState } from 'react';
import { Caption1, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { ShieldCheckmarkFilled, ShieldDismissRegular, ShieldTaskRegular } from '@fluentui/react-icons';
import { onDeviceFor } from '@primnox/ui';
import { api } from '../lib/crs';

const useStyles = makeStyles({
  /* Quiet in every state: the words carry the meaning and the icon's colour
     confirms it. "Not protected" in red sat in the composer of every new
     install (the mirror starts off), reading as an error before anything had
     been typed. Off is a setting, not a fault. */
  badge: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS, color: tokens.colorNeutralForeground3 },
  onIcon: { display: 'flex', color: tokens.colorPaletteGreenForeground1 },
  icon: { display: 'flex' },
});

type State =
  | { kind: 'loading' }
  | { kind: 'local'; profile: string }
  | { kind: 'on'; profile: string }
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
export function PrivacyBadge() {
  const styles = useStyles();
  const [state, setState] = useState<State>({ kind: 'loading' });

  useEffect(() => {
    let live = true;
    /* Which profile is actually serving turns comes from /models' `active`
       flag, not from settings' provider.active_profile — that key goes stale
       (it read "OmniRoute" here while Ollama was serving every turn) and a
       badge built on it reported protection for unscrubbed turns. */
    Promise.all([api.models(), api.describeSettings()])
      .then(([m, s]) => {
        if (!live) return;
        const active = (m.profiles ?? []).find((p: any) => p.active);
        const name = String(active?.name ?? 'the current model');
        if (onDeviceFor(active?.kind, active?.base_url)) {
          setState({ kind: 'local', profile: name });
          return;
        }
        /* What is in force: a stored choice, else its variable, else the
           default (on). Reading only the stored value reported "off" on every
           install that had never touched the setting, while the mirror ran. */
        const mirror = s.stored?.['privacy.mirror_enabled'] || s.effective?.['privacy.mirror_enabled'] || s.defaults?.['privacy.mirror_enabled'] || 'on';
        setState({ kind: mirror === 'on' ? 'on' : 'off', profile: name });
      })
      .catch(() => {
        // Unknown is not "off". Saying nothing is honest; claiming protection
        // that could not be confirmed is not.
        if (live) setState({ kind: 'loading' });
      });
    return () => {
      live = false;
    };
  }, []);

  if (state.kind === 'loading') return null;

  if (state.kind === 'local') {
    return (
      <Tooltip content={`${state.profile} runs on this device — nothing is sent out`} relationship="label">
        <span className={styles.badge}>
          <span className={styles.icon}>
            <ShieldTaskRegular fontSize={14} />
          </span>
          <Caption1>On device</Caption1>
        </span>
      </Tooltip>
    );
  }

  const on = state.kind === 'on';
  return (
    <Tooltip
      content={
        on
          ? `Personal details are replaced before anything reaches ${state.profile}`
          : `Privacy Mirror is off: messages reach ${state.profile} unchanged. Turn it on in Settings, Privacy.`
      }
      relationship="label"
    >
      <span className={styles.badge}>
        <span className={on ? styles.onIcon : styles.icon}>
          {on ? <ShieldCheckmarkFilled fontSize={14} /> : <ShieldDismissRegular fontSize={14} />}
        </span>
        <Caption1>{on ? 'Protected' : 'Mirror off'}</Caption1>
      </span>
    </Tooltip>
  );
}
