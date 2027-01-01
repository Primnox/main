import { useEffect, useState } from 'react';
import { Switch } from '@fluentui/react-components';
import { Section } from './shared';
import { background, NONE, setBackground, type Background } from '../../lib/background';
import { errorText } from '../../lib/crs';
import { notice } from '../../lib/notice';

/* Closing the window without ending what runs, and opening with Windows. Nothing where the shell can't (lib/background.ts). */
export function BackgroundSection() {
  const [now, setNow] = useState<Background>(NONE);
  useEffect(() => {
    void background().then(setNow);
  }, []);
  if (!now.can) return null;
  const change = (to: { keep?: boolean; withWindows?: boolean }) => {
    const before = now;
    setNow({ ...now, ...to });
    setBackground(to).then(setNow, (e) => {
      setNow(before);
      notice(errorText(e, 'Could not change that.'));
    });
  };
  return (
    <>
      <Section
        title="Keep running when closed"
        lead="Closing the window leaves Primnox running, so reminders, schedules and Code sessions go on. Its icon next to the clock opens it or quits it."
        control={<Switch checked={now.keep} aria-label="Keep Primnox running when its window is closed" onChange={(_, d) => change({ keep: d.checked })} />}
      />
      <Section
        title="Open with Windows"
        lead={now.keep ? 'Primnox starts when you sign in to Windows, without its window.' : 'Primnox opens when you sign in to Windows.'}
        control={<Switch checked={now.withWindows} aria-label="Open Primnox when Windows starts" onChange={(_, d) => change({ withWindows: d.checked })} />}
      />
    </>
  );
}
