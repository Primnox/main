/* Where files that chats ask for are made (python/where.ts): the question before the first, and the switch in Settings › Privacy & Security.
 * Shown only while Primnox's computer is there to be chosen (web/server/src/machine.ts). */
import { useEffect, useState, useSyncExternalStore } from 'react';
import { Body1, Button, Caption1, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Switch } from '@fluentui/react-components';
import { Dialog } from '../app/Dialog';
import { Section } from '../app/settings/shared';
import { API } from '../lib/crs';
import { hearAsking, nowAsking, type Where } from './python/where';

export function WhereFilesDialog() {
  const asking = useSyncExternalStore(hearAsking, nowAsking);
  return (
    <Dialog open={!!asking} modalType="alert">
      <DialogSurface aria-describedby="pnx-where-files">
        <DialogBody>
          <DialogTitle>Where should your files be made?</DialogTitle>
          <DialogContent id="pnx-where-files">
            <Body1 as="p" block>
              <b>On Primnox’s computer</b>, at Amazon in India: quicker, and the same on any phone or PC. What the file is made from goes there: the request and
              the files of this chat it uses. They are deleted when it’s done, and nothing is written down.
            </Body1>
            <Body1 as="p" block>
              <b>In this browser</b>: nothing leaves your device. It takes longer, and fetches 15 to 25 MB the first time.
            </Body1>
            <Caption1 as="p" block>You can change this in Settings, then Privacy & Security.</Caption1>
          </DialogContent>
          <DialogActions>
            <Button style={{ whiteSpace: 'nowrap' }} onClick={() => asking?.answer('browser')}>This browser</Button>
            <Button appearance="primary" style={{ whiteSpace: 'nowrap' }} onClick={() => asking?.answer('primnox')}>Primnox’s computer</Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

export function WhereFilesSection() {
  const [now, setNow] = useState<{ on: boolean; where: Where | null } | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    let live = true;
    fetch(`${API}/web/files/where`).then((r) => r.json()).then((j) => live && setNow(j), () => undefined);
    return () => void (live = false);
  }, []);
  if (!now) return null;
  if (!now.on) return <Section title="Files that chats make" lead="Your browser makes the files you ask for, and nothing leaves it for that.">{null}</Section>;
  const set = async (where: Where) => {
    const before = now;
    setNow({ ...now, where });
    setError('');
    const r = await fetch(`${API}/web/files/where`, { method: 'PUT', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ where }) }).catch(() => null);
    if (r?.ok) return;
    setNow(before);
    setError('That couldn’t be saved. Try again.');
  };
  return (
    <Section title="Files that chats make" lead="A PDF, a Word or Excel file or a chart you ask for can be made on Primnox’s computer, at Amazon in India: quicker, and the same on any device. The request and the files it uses go there, and are deleted when it’s done. Off, your browser makes them and nothing leaves it.">
      <Switch checked={now.where === 'primnox'} onChange={(_, v) => void set(v.checked ? 'primnox' : 'browser')} label="Make files on Primnox’s computer" />
      {error && <Caption1 block role="alert">{error}</Caption1>}
    </Section>
  );
}
