import { useEffect, useState } from 'react';
import { Button, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { PnxDismiss16 } from '../icons';
import { Square16Regular, SquareMultiple16Regular, Subtract16Regular } from '@fluentui/react-icons';

/* Fluent-styled port of the CRT `TitleBar` — same window-chrome logic, new
 * visuals. `decorations: false` in tauri.conf.json means the OS gives us
 * nothing here, so every piece below (drag region, minimise/maximise/close,
 * the maximise-state listener) is load-bearing, not decoration.
 *
 * Only in the packaged app. A browser window (a tab, or the Edge app window
 * Primnox opens in) has its own title bar, and this one under it read as a
 * second "Primnox" bar. The shell gives what the bar carries another place
 * there: the usage button sits in the sidebar header, Study's breadcrumb in
 * a row above the page.
 *
 * `data-tauri-drag-region` sits on the bar and the app-name span specifically
 * — not the header as a whole — so a control button inside the bar doesn't
 * inherit drag behaviour from its ancestor and become unclickable.
 *
 * The window API is imported dynamically inside each handler: a static
 * import evaluates in the browser too, and `getCurrentWindow()` throws
 * outside a real Tauri webview.
 */
const inTauri = () => typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window;

async function appWindow() {
  const { getCurrentWindow } = await import('@tauri-apps/api/window');
  return getCurrentWindow();
}

const useStyles = makeStyles({
  bar: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    height: '32px',
    flex: 'none',
    userSelect: 'none',
    paddingLeft: tokens.spacingHorizontalM,
    borderBottom: `1px solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
    position: 'relative',
  },
  /* Centred on the window, not on the space left between the title and the
     controls, and click-through so the bar still drags the window. */
  center: {
    position: 'absolute',
    left: '50%',
    top: 0,
    bottom: 0,
    transform: 'translateX(-50%)',
    display: 'flex',
    alignItems: 'center',
    pointerEvents: 'none',
    whiteSpace: 'nowrap',
  },
  title: {
    fontSize: tokens.fontSizeBase200,
    fontWeight: tokens.fontWeightMedium,
    color: tokens.colorNeutralForeground3,
  },
  controls: {
    display: 'flex',
    alignItems: 'center',
    // Outside the drag region: a control that inherited drag would move the
    // window instead of responding to the click.
  },
  taskSlot: {
    marginLeft: 'auto',
    marginRight: tokens.spacingHorizontalS,
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
  },
  control: {
    minWidth: '46px', // Windows' own control width — narrower reads as cramped
    height: '32px',
    borderRadius: 0,
  },
  closeControl: {
    ':hover': {
      backgroundColor: '#e81123',
      color: '#ffffff',
    },
  },
});

export function FluentTitleBar({
  taskIndicator,
  trailing,
  center,
}: {
  /** Middle of the bar: what the current screen is, e.g. Study's breadcrumb. */
  center?: React.ReactNode;
  taskIndicator?: React.ReactNode;
  /** Beside the window controls — e.g. the app's "update ready" button. */
  trailing?: React.ReactNode;
}) {
  const styles = useStyles();
  const [maximized, setMaximized] = useState(false);

  useEffect(() => {
    if (!inTauri()) return;
    let stop: (() => void) | undefined;
    let cancelled = false;

    (async () => {
      const win = await appWindow();
      const sync = async () => setMaximized(await win.isMaximized());
      await sync();
      // The window can be maximised without this component asking — a
      // double click on the drag region, the Windows snap gesture, Win+Up.
      const unlisten = await win.onResized(sync);
      if (cancelled) unlisten();
      else stop = unlisten;
    })().catch(() => {
      /* No window to ask (a test's stand-in shell): the button keeps its
         "Maximise" state, which is right for a fresh window. */
    });

    return () => {
      cancelled = true;
      stop?.();
    };
  }, []);

  if (!inTauri()) return null;

  return (
    <header data-tauri-drag-region className={styles.bar}>
      {/* `decorations: false` also removes the OS window title, so the app
          says its own name here. */}
      <span data-tauri-drag-region className={styles.title}>
        Primnox
      </span>

      {center && <div data-tauri-drag-region className={styles.center}>{center}</div>}

      {(taskIndicator || trailing) && (
        <div className={styles.taskSlot}>
          {taskIndicator}
          {trailing}
        </div>
      )}

      <div className={styles.controls}>
        <Tooltip content="Minimise" relationship="label">
          <Button
            appearance="subtle"
            shape="square"
            className={styles.control}
            icon={<Subtract16Regular />}
            onClick={async () => (await appWindow()).minimize()}
          />
        </Tooltip>
        <Tooltip content={maximized ? 'Restore' : 'Maximise'} relationship="label">
          <Button
            appearance="subtle"
            shape="square"
            className={styles.control}
            // Two glyphs, not one: a maximised window's button restores
            // it, and showing the same icon for both states hides which
            // way it will go.
            icon={maximized ? <SquareMultiple16Regular /> : <Square16Regular />}
            onClick={async () => (await appWindow()).toggleMaximize()}
          />
        </Tooltip>
        <Tooltip content="Close" relationship="label">
          <Button
            appearance="subtle"
            shape="square"
            className={`${styles.control} ${styles.closeControl}`}
            icon={<PnxDismiss16 />}
            onClick={async () => (await appWindow()).close()}
          />
        </Tooltip>
      </div>
    </header>
  );
}
