import { useEffect, useState } from 'react';
import { Caption1, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { ShieldCheckmarkFilled, ShieldProhibitedRegular, ShieldTaskRegular } from '@fluentui/react-icons';
import { api } from '../lib/crs';

const useStyles = makeStyles({
  badge: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalXXS },
  on: { color: tokens.colorPaletteGreenForeground1 },
  off: { color: tokens.colorPaletteRedForeground1 },
  local: { color: tokens.colorNeutralForeground3 },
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
    api
      .settings()
      .then((s) => {
        if (!live) return;
        const stored = s.stored ?? {};
        const active = String(stored['provider.active_profile'] ?? '');
        const profiles: { name: string; kind?: string }[] = stored['provider.profiles'] ?? [];
        const isLocal = profiles.find((p) => p.name === active)?.kind === 'local';
        const on = stored['privacy.mirror_enabled'] === 'on';
        setState(isLocal ? { kind: 'local', profile: active } : { kind: on ? 'on' : 'off', profile: active });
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
        <span className={`${styles.badge} ${styles.local}`}>
          <ShieldTaskRegular fontSize={14} />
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
          : `Privacy Mirror is off — messages reach ${state.profile} unchanged`
      }
      relationship="label"
    >
      <span className={`${styles.badge} ${on ? styles.on : styles.off}`}>
        {on ? <ShieldCheckmarkFilled fontSize={14} /> : <ShieldProhibitedRegular fontSize={14} />}
        <Caption1>{on ? 'Protected' : 'Not protected'}</Caption1>
      </span>
    </Tooltip>
  );
}
