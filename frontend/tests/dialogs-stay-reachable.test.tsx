import { useState } from 'react';
import { expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Button, Dialog, DialogActions, DialogBody, DialogSurface, DialogTitle } from '@fluentui/react-components';
import { PrimnoxFluentProvider } from '@primnox/ui';

/* Fluent's focus library hides whatever isn't the dialog a quarter of a second after it opens, and hid the dialog too when it hadn't seen the focus go
   in. A quick test was over by then and a slow one failed, a different one each time (tests/setup.ts). */
function Ask() {
  const [open, setOpen] = useState(false);
  return (
    <PrimnoxFluentProvider>
      <Button onClick={() => setOpen(true)}>Ask</Button>
      <Dialog open={open} onOpenChange={(_, d) => setOpen(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Sure?</DialogTitle>
            <DialogActions><Button>Yes</Button></DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </PrimnoxFluentProvider>
  );
}

it('an open dialog can still be reached after a while', async () => {
  render(<Ask />);
  await userEvent.click(screen.getByRole('button', { name: 'Ask' }));
  await new Promise((r) => setTimeout(r, 400));
  expect(document.activeElement?.textContent).toBe('Yes');
  expect(screen.getByRole('button', { name: 'Yes' })).toBeVisible();
});
