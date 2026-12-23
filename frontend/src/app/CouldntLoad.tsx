import { Button, MessageBar, MessageBarActions, MessageBarBody } from '@fluentui/react-components';
import { PnxRefresh } from '@primnox/ui';

/* A list that couldn't be fetched, said as that, with a way to ask again. Several screens showed
 * their empty state instead: "No guides were found", "No tool matches", "Nothing written yet" are
 * all untrue while the service is down, and read as if everything had been lost (2026-12-23). */
export function CouldntLoad({ what, error, retry, className }: { what: string; error: string; retry: () => void; className?: string }) {
  return (
    <MessageBar intent="error" layout="multiline" role="alert" className={className}>
      <MessageBarBody>{`Couldn't load ${what}. ${error}`}</MessageBarBody>
      <MessageBarActions>
        <Button size="small" icon={<PnxRefresh />} onClick={retry}>
          Try again
        </Button>
      </MessageBarActions>
    </MessageBar>
  );
}
