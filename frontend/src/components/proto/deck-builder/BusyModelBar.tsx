import { useState } from 'react';
import {
  Button, Caption1, Link, Menu, MenuItem, MenuList, MenuPopover, MenuTrigger,
  MessageBar, MessageBarActions, MessageBarBody, MessageBarTitle, Spinner,
  makeStyles, tokens,
} from '@fluentui/react-components';
import { Cloud20Regular, ShieldCheckmark16Regular } from '@fluentui/react-icons';

/* The local model is answering something else. Say so at once, and offer the
 * cloud as a choice the person makes, never as a fallback that happens to
 * them: models/routing.py's trust boundary (a local session never falls back
 * off-device) is unchanged, and this click is the consent it requires.
 *
 * Neither button is primary on purpose. Waiting is what happens anyway, and
 * the cloud option moves the message off this PC — the product should not
 * lean on that choice with its accent colour.
 */
export interface CloudOption { profile: string; model: string }

const useStyles = makeStyles({
  privacy: {
    display: 'flex',
    alignItems: 'center',
    columnGap: tokens.spacingHorizontalXS,
    marginTop: tokens.spacingVerticalXS,
    color: tokens.colorNeutralForeground3,
  },
  after: {
    display: 'flex',
    alignItems: 'center',
    columnGap: tokens.spacingHorizontalS,
    color: tokens.colorNeutralForeground3,
  },
});

export function BusyModelBar({ busyWith, options }: {
  busyWith: string;
  options: CloudOption[];
}) {
  const s = useStyles();
  const [choice, setChoice] = useState<null | 'wait' | 'sending' | CloudOption>(null);

  if (choice === 'wait') {
    return (
      <Caption1 className={s.after} role="status">
        <Spinner size="extra-tiny" /> Waiting for your local model
      </Caption1>
    );
  }
  if (choice && typeof choice === 'object') {
    return (
      <Caption1 className={s.after} role="status">
        <Cloud20Regular /> Sent to {choice.profile} · {choice.model}. Personal details were scrubbed first.
      </Caption1>
    );
  }

  const send = (o: CloudOption) => {
    setChoice('sending');
    window.setTimeout(() => setChoice(o), 900);
  };

  return (
    <MessageBar intent="info" layout="multiline">
      <MessageBarBody>
        <MessageBarTitle>Your local model is busy</MessageBarTitle>
        It’s {busyWith}. This message will be answered when it’s free
        {options.length ? ', or you can send just this one to a cloud model.' : '.'}
        {options.length ? (
          <Caption1 className={s.privacy}>
            <ShieldCheckmark16Regular /> Names and personal details are scrubbed before anything leaves this PC.
          </Caption1>
        ) : (
          <Caption1 className={s.privacy}>
            No cloud model is set up. <Link href="#">Add one in Settings</Link>
          </Caption1>
        )}
      </MessageBarBody>
      <MessageBarActions>
        <Button onClick={() => setChoice('wait')} disabled={choice === 'sending'}>Keep waiting</Button>
        {options.length === 1 && (
          <Button icon={choice === 'sending' ? <Spinner size="tiny" /> : <Cloud20Regular />}
                  disabled={choice === 'sending'} onClick={() => send(options[0])}>
            {choice === 'sending' ? 'Sending…' : `Send to ${options[0].profile}`}
          </Button>
        )}
        {options.length > 1 && (
          <Menu>
            <MenuTrigger disableButtonEnhancement>
              <Button icon={<Cloud20Regular />} disabled={choice === 'sending'}>
                {choice === 'sending' ? 'Sending…' : 'Send to a cloud model'}
              </Button>
            </MenuTrigger>
            <MenuPopover>
              <MenuList>
                {options.map((o) => (
                  <MenuItem key={o.profile} secondaryContent={o.model} onClick={() => send(o)}>
                    {o.profile}
                  </MenuItem>
                ))}
              </MenuList>
            </MenuPopover>
          </Menu>
        )}
      </MessageBarActions>
    </MessageBar>
  );
}
