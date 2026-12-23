import { Dialog as FluentDialog, createPresenceComponent, type DialogProps } from '@fluentui/react-components';
import { useEffect } from 'react';
import { byShortcut } from '../lib/inputKind';
import { prefersReducedMotion } from '../lib/motionPrefs';

/* Every dialog in the app. Fluent's own takes 250 ms to open from 85% of its size and as long
 * to go, speeding up as it leaves. This one opens from close to full size and is gone in half
 * the time: going away is the app's turn to be quick, the person has finished with it. */
const DialogMotion = createPresenceComponent(() => {
  const plain = byShortcut() || prefersReducedMotion();
  const away = { opacity: 0, scale: plain ? '1' : '0.96' };
  const here = { opacity: 1, scale: '1' };
  return {
    enter: { keyframes: [away, here], duration: plain ? 80 : 220, easing: 'cubic-bezier(0.23, 1, 0.32, 1)' },
    exit: { keyframes: [here, { opacity: 0, scale: plain ? '1' : '0.98' }], duration: 120, easing: 'cubic-bezier(0.23, 1, 0.32, 1)' },
  };
});

/** Fluent puts the focus on the first thing there is to press. In a dialog of tabs or choices that is the first of
 *  them, and opened on another (/mcp opens Project setup at MCP servers) two of them looked chosen. */
export function toChosen(): void {
  const on = document.activeElement;
  for (const [role, group, chosen] of [['tab', 'tablist', 'aria-selected'], ['radio', 'radiogroup', 'aria-checked']] as const) {
    if (on?.getAttribute('role') !== role || on.getAttribute(chosen) === 'true') continue;
    on.closest(`[role="${group}"]`)?.querySelector<HTMLElement>(`[role="${role}"][${chosen}="true"]`)?.focus();
  }
}

export function Dialog(props: DialogProps) {
  const open = !!props.open;
  useEffect(() => {
    if (!open) return undefined;
    const t = window.setTimeout(toChosen, 0);
    return () => window.clearTimeout(t);
  }, [open]);
  return <FluentDialog surfaceMotion={{ children: (_, p) => <DialogMotion {...p}>{p.children}</DialogMotion> }} {...props} />;
}
