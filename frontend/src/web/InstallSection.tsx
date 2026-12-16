import { Button } from '@fluentui/react-components';
import { PnxDownload } from '@primnox/ui';
import { Section } from '../app/settings/shared';
import { install, useInstallWay } from './install';

/** Settings › About: Primnox Web as an app of its own. Nothing where it can't be one, or already is. */
export function InstallSection() {
  const way = useInstallWay();
  if (way === 'none') return null;
  return (
    <Section
      title="Install Primnox"
      lead={
        way === 'ready'
          ? 'Its own icon and its own window, without the browser around it.'
          : 'Press Share in Safari, then Add to Home Screen. Primnox opens from its own icon, without the browser around it.'
      }
      control={
        way === 'ready' ? (
          <Button icon={<PnxDownload />} onClick={() => void install().catch(() => undefined)}>
            Install
          </Button>
        ) : (
          <span />
        )
      }
    />
  );
}
