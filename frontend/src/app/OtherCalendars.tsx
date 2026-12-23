/* Your Google, Outlook or Apple calendar, by the private link each gives out (backend agenda/links.py).
 *
 * Connecting Google's own way asks for a client id and secret from its developer console. The link takes a minute and
 * needs no account with anybody. It is a key, though: it goes to the keyring and is never shown again. */
import { useRef, useState } from 'react';
import { Accordion, AccordionHeader, AccordionItem, AccordionPanel, Button, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Input, Link, MessageBar, MessageBarBody, makeStyles, tokens } from '@fluentui/react-components';
import { api, errorText, type CalendarLink } from '../lib/crs';
import { isComposing } from '../lib/keys';
import { Dialog } from './Dialog';

const useStyles = makeStyles({
  body: { display: 'flex', flexDirection: 'column', gap: '14px' },
  lead: { fontSize: '15px', lineHeight: '21px', color: tokens.colorNeutralForeground2 },
  add: { display: 'flex', gap: '8px', alignItems: 'center' },
  link: { flex: 1, minWidth: 0 },
  steps: { margin: 0, paddingLeft: '20px', display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '14px', lineHeight: '20px' },
  careful: { margin: '8px 0 0', fontSize: '13px', lineHeight: '18px', color: tokens.colorNeutralForeground3 },
  row: { display: 'flex', alignItems: 'center', gap: '12px', padding: '10px 10px 10px 16px', borderRadius: '16px', backgroundColor: 'var(--pnx-desk)' },
  words: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  name: { fontSize: '16px', lineHeight: '22px', fontWeight: tokens.fontWeightSemibold, overflowWrap: 'anywhere' },
  from: { fontSize: '13px', lineHeight: '18px', color: tokens.colorNeutralForeground3, overflowWrap: 'anywhere' },
  bad: { color: tokens.colorPaletteRedForeground1 },
  list: { display: 'flex', flexDirection: 'column', gap: '8px' },
  hidden: { display: 'none' },
});

const HOW: { who: string; steps: string[]; careful?: string }[] = [
  { who: 'Google', steps: ['Open Google Calendar on a computer, and its Settings.', 'On the left, press the name of your calendar.', 'Under “Integrate calendar”, copy the “Secret address in iCal format”.'] },
  { who: 'Outlook', steps: ['Open Outlook in a browser, then Settings, Calendar, Shared calendars.', 'Under “Publish a calendar”, choose yours and “Can view all details”, and press Publish.', 'Copy the link that ends in .ics.'], careful: 'Work and school accounts may not allow this.' },
  { who: 'Apple', steps: ['On an iPhone, open Calendar and press Calendars.', 'Press the ⓘ beside the calendar and switch on Public Calendar.', 'Press Share Link, and copy it.'], careful: 'Anyone who gets that link can see the calendar.' },
];

export function OtherCalendars({ links, onChanged, onClose, onConnectGoogle }: { links: CalendarLink[]; onChanged: () => void; onClose: () => void; onConnectGoogle?: () => void }) {
  const styles = useStyles();
  const [url, setUrl] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const run = async (work: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await work();
      setUrl('');
      onChanged();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  const add = () => void (url.trim() && !busy && run(() => api.addCalendar({ url: url.trim() })));

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>Your other calendars</DialogTitle>
          <DialogContent className={styles.body}>
            <span className={styles.lead}>Paste your calendar’s private link and its events show here too. Primnox only reads it, and can’t change anything there.</span>
            <div className={styles.add}>
              <Input
                className={styles.link}
                aria-label="Your calendar's link"
                placeholder="https://…"
                value={url}
                autoFocus
                onChange={(_, d) => setUrl(d.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !isComposing(e)) {
                    e.preventDefault();
                    add();
                  }
                }}
              />
              <Button appearance="primary" disabled={busy || !url.trim()} onClick={add}>{busy ? 'Looking…' : 'Add'}</Button>
            </div>
            {error && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{error}</MessageBarBody>
              </MessageBar>
            )}
            {links.length > 0 && (
              <div className={styles.list}>
                {links.map((l) => (
                  <div key={l.id} className={styles.row}>
                    <span className={styles.words}>
                      <span className={styles.name}>{l.name}</span>
                      <span className={styles.from}>{l.host ? `Read from ${l.host}` : 'From a file, as it was that day'}</span>
                      {l.error && <span className={`${styles.from} ${styles.bad}`}>{l.error}</span>}
                    </span>
                    <Button disabled={busy} aria-label={`Remove ${l.name}`} onClick={() => void run(() => api.removeCalendar(l.id))}>Remove</Button>
                  </div>
                ))}
              </div>
            )}
            <div>
              <span className={styles.from}>Where the link is</span>
              <Accordion collapsible>
                {HOW.map((h) => (
                  <AccordionItem key={h.who} value={h.who}>
                    <AccordionHeader>{h.who}</AccordionHeader>
                    <AccordionPanel>
                      <ol className={styles.steps}>{h.steps.map((s) => <li key={s}>{s}</li>)}</ol>
                      {h.careful && <p className={styles.careful}>{h.careful}</p>}
                    </AccordionPanel>
                  </AccordionItem>
                ))}
              </Accordion>
            </div>
            <span className={styles.from}>
              Have a calendar file instead? <Link onClick={() => file.current?.click()}>Choose the .ics file</Link>.
              {onConnectGoogle && <> Or <Link onClick={onConnectGoogle}>connect Google with your own keys</Link>.</>}
            </span>
            <input
              ref={file}
              type="file"
              accept=".ics,text/calendar"
              className={styles.hidden}
              aria-label="Calendar file"
              onChange={(e) => {
                const chosen = e.target.files?.[0];
                e.target.value = '';
                if (chosen) void run(async () => api.addCalendar({ text: await chosen.text(), name: chosen.name.replace(/\.ics$/i, '') }));
              }}
            />
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose}>Done</Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
