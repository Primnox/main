/* The first time the window is closed on Windows: whether Primnox goes on without it. Asked once; Settings › General has it
 * after that. The shell holds the window meanwhile, and lets it go if × is pressed again (src-tauri/src/background.rs). */
import { useEffect, useState } from 'react';
import { Body1, Button, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle } from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { answerClose } from '../lib/background';
import { notice } from '../lib/notice';
import { errorText } from '../lib/crs';

export function CloseChoice() {
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const ask = () => setOpen(true);
    window.addEventListener('primnox:close-asked', ask);
    return () => window.removeEventListener('primnox:close-asked', ask);
  }, []);
  const answer = (keep: boolean | null) => {
    setOpen(false);
    answerClose(keep).catch((e) => notice(errorText(e, 'That didn’t work. Press × again to quit.')));
  };
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && answer(null)}>
      <DialogSurface style={{ maxWidth: '460px' }}>
        <DialogBody>
          <DialogTitle>Keep Primnox running?</DialogTitle>
          <DialogContent>
            <Body1 block>
              Reminders, schedules and Code sessions go on while the window is closed. To open Primnox again or quit it, use its icon next to the clock.
            </Body1>
            <Body1 block style={{ marginTop: '12px' }}>You are asked once. Settings, under General, has this too.</Body1>
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={() => answer(false)}>Quit</Button>
            <Button appearance="primary" onClick={() => answer(true)}>Keep running</Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
