import { Component, type ReactNode } from 'react';
import { Body1, Button, Caption1, tokens } from '@fluentui/react-components';
import { PnxRefresh, PnxWarning } from '@primnox/ui';
import { EmptyState } from './PageChrome';

type Props = {
  /** What is being shown. When it becomes something else, that is given a fresh try. */
  of?: unknown;
  /** What stands here when the children can't be drawn. */
  instead: (retry: () => void, error: unknown) => ReactNode;
  children: ReactNode;
};

/* What goes wrong in here stays in here.
 *
 * React takes the whole window away when anything in it throws while it is drawn, and there
 * was nothing to catch it: one reply of 2,000 ">" (a model going round in circles) left a blank
 * window, again every time that chat was opened (found 2026-12-23). A class, because React
 * offers this no other way. */
export class SafetyNet extends Component<Props, { failed: boolean; error?: unknown; of?: unknown }> {
  state = { failed: false, error: undefined, of: this.props.of };

  static getDerivedStateFromError(error: unknown) {
    return { failed: true, error };
  }

  static getDerivedStateFromProps(props: Props, state: { of?: unknown }) {
    return Object.is(props.of, state.of) ? null : { failed: false, error: undefined, of: props.of };
  }

  render() {
    return this.state.failed ? this.props.instead(() => this.setState({ failed: false, error: undefined }), this.state.error) : this.props.children;
  }
}

/** A screen's code that never arrived: offline, or a new version replaced it while this one was open. */
const didntArrive = (error: unknown) =>
  /dynamically imported module|importing a module script|unable to preload|loading (?:css )?chunk/i.test(String((error as Error)?.message ?? error));

/** What a page, or the window, shows in place of what couldn't be drawn. */
export function Trouble({ what, error, retry, close }: { what: 'page' | 'window' | 'artifact'; error: unknown; retry: () => void; close?: () => void }) {
  const missing = didntArrive(error);
  const reload = missing || what === 'window';
  return (
    <div role="alert" style={{ display: 'grid', placeItems: 'center', flex: 1, minHeight: what === 'window' ? '100vh' : 240, padding: 24 }}>
      <EmptyState
        icon={<PnxWarning />}
        title={missing ? "This page didn't load" : what === 'window' ? 'Primnox ran into a problem' : `This ${what} ran into a problem`}
        action={
          <span style={{ display: 'inline-flex', gap: 8 }}>
            <Button appearance="primary" icon={<PnxRefresh />} onClick={reload ? () => window.location.reload() : retry}>
              {reload ? 'Reload' : 'Try again'}
            </Button>
            {close && <Button onClick={close}>Close</Button>}
          </span>
        }
      >
        {missing
          ? 'You may be offline, or Primnox was updated while it was open. Reload to get it again.'
          : what === 'window'
            ? 'Nothing you saved was changed. Reload to carry on.'
            : `Nothing you saved was changed, and the rest of Primnox still works. Try again${close ? ', or close it' : ', or open another page'}.`}
      </EmptyState>
    </div>
  );
}

/** A message that can't be drawn: the words of both sides, so nothing said is out of reach. */
export function PlainTurn({ asked, answered, retry }: { asked: string; answered: string; retry: () => void }) {
  const words = { whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' } as const;
  return (
    <div role="group" aria-label="Message shown as plain text" style={{ display: 'grid', gap: 12, padding: '12px 0', minWidth: 0 }}>
      {asked && <Body1 block dir="auto" style={{ ...words, color: tokens.colorNeutralForeground2 }}>{asked}</Body1>}
      {answered && <Body1 block dir="auto" style={words}>{answered}</Body1>}
      <span style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <Caption1 style={{ color: tokens.colorNeutralForeground3 }}>Something in this message couldn't be shown, so it is shown as plain text.</Caption1>
        <Button size="small" appearance="subtle" icon={<PnxRefresh />} onClick={retry}>Try again</Button>
      </span>
    </div>
  );
}
