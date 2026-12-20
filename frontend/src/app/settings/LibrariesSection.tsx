/* Settings › General › Python libraries. The installed app runs code with the computer's own Python,
 * and a plain python.org install has none of the libraries PDFs, Word files, charts, data and video are
 * made with (measured 2026-12-20: all 13 missing). This installs them once into Primnox's own folder,
 * never into that Python (backend sandbox/pylibs.py). It downloads about 330 MB, so only on a click. */

import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, Caption1, MessageBar, MessageBarBody, Text, mergeClasses } from '@fluentui/react-components';
import { GooSpinner, PnxCheckCircleFilled } from '@primnox/ui';
import { api, type SandboxLibraries } from '../../lib/crs';
import { useSettingsStyles } from './shared';

/** "Pillow (image processing)" → "Pillow". */
export const shortName = (label: string) => label.replace(/\s*\(.*\)$/, '');

/** What the row says under its title. */
export function librariesLine(state: SandboxLibraries | null): string {
  if (!state) return 'For PDFs, Word and Excel files, charts, data and video made in a chat.';
  const missing = state.missing ?? [];
  const available = state.available ?? [];
  if (state.installing) return `Installing, about ${state.about_mb} MB. You can keep using Primnox.`;
  if (!missing.length && available.length) return 'All installed. PDFs, Word and Excel files, charts, data and video work.';
  if (!available.length) return 'None installed, so PDFs, Word and Excel files, charts, data and video made in a chat fail.';
  return `Missing: ${missing.map(shortName).join(', ')}.`;
}

export function LibrariesSection() {
  const s = useSettingsStyles();
  const [state, setState] = useState<SandboxLibraries | null>(null);
  const [failed, setFailed] = useState(false);
  const timer = useRef<number>();

  const load = useCallback(() => {
    api.sandboxLibraries().then((next) => {
      setState(next);
      setFailed(false);
      // Checked every few seconds while pip runs: it takes minutes.
      if (next.installing) timer.current = window.setTimeout(load, 4000);
    }).catch(() => setFailed(true));
  }, []);

  useEffect(() => {
    load();
    return () => window.clearTimeout(timer.current);
  }, [load]);

  const install = () => {
    api.installSandboxLibraries().then((next) => {
      setState((prev) => ({ ...prev, ...next }));
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(load, 4000);
    }).catch(() => setFailed(true));
  };

  const missing = state?.missing ?? [];
  const done = !!state && !state.installing && !missing.length && !!state.available?.length;

  return (
    <>
      <div className={s.row}>
        <div className={s.rowText}>
          <Text weight="semibold">Python libraries</Text>
          <Caption1 className={s.sub}>{failed ? 'Primnox couldn’t check them. Restart Primnox and look again.' : librariesLine(state)}</Caption1>
        </div>
        {!state && !failed ? (
          <GooSpinner size="tiny" />
        ) : done ? (
          <span className={mergeClasses(s.status, s.ok)}><PnxCheckCircleFilled fontSize={14} /> Ready</span>
        ) : state?.installing ? (
          <GooSpinner size="tiny" />
        ) : state && missing.length ? (
          <Button appearance="primary" size="small" onClick={install}>
            Install, about {state.about_mb} MB
          </Button>
        ) : null}
      </div>
      {state?.error && (
        <MessageBar intent="error">
          <MessageBarBody>{state.error}</MessageBarBody>
        </MessageBar>
      )}
    </>
  );
}
