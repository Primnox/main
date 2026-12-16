import { Dialog as FluentDialog, createPresenceComponent, type DialogProps } from '@fluentui/react-components';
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

export const Dialog = (props: DialogProps) => (
  <FluentDialog surfaceMotion={{ children: (_, p) => <DialogMotion {...p}>{p.children}</DialogMotion> }} {...props} />
);
