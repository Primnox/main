import { useRef, useState } from 'react';
import { Button, Caption1, MessageBar, MessageBarBody, MessageBarTitle } from '@fluentui/react-components';
import { ArrowImportRegular } from '@fluentui/react-icons';
import { busyButtonClass } from '@primnox/ui';
import { api, type ImportResult } from '../../lib/crs';
import { CONVERSATIONS_CHANGED } from '../data/useChat';
import { Section, useSettingsStyles } from './shared';

const NAMES = { chatgpt: 'ChatGPT', claude: 'Claude' } as const;

/* Bring your chats from ChatGPT or Claude. The file is read by the backend on
 * this machine; nothing about it is sent anywhere. The result says exactly
 * what happened, including what was skipped and why, because "Imported!"
 * after a second import that added nothing would be untrue. */
export function ImportSection() {
  const s = useSettingsStyles();
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  const choose = async (file: File | undefined) => {
    if (!file) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const r = await api.importConversations(file);
      setResult(r);
      if (r.imported > 0) window.dispatchEvent(new Event(CONVERSATIONS_CHANGED));
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That file could not be imported.');
    } finally {
      setBusy(false);
      if (input.current) input.current.value = '';
    }
  };

  const name = result ? NAMES[result.source] : '';
  return (
    <Section
      title="Import your chats"
      lead={
        <>
          Bring your history from ChatGPT (Settings › Data controls › Export data) or Claude (Settings › Privacy ›
          Export data). Choose the .zip they email you. It is read on this device and nothing is uploaded. Each chat
          lands in a project named after where it came from, ready to continue.
        </>
      }
    >
      <input
        ref={input}
        type="file"
        accept=".zip,.json,application/zip,application/json"
        hidden
        onChange={(e) => choose(e.target.files?.[0])}
      />
      <div>
        <Button
          icon={<ArrowImportRegular />}
          className={busyButtonClass('transfer', busy)}
          disabled={busy}
          onClick={() => input.current?.click()}
        >
          {busy ? 'Importing…' : 'Choose export file'}
        </Button>
      </div>
      {result && (
        <MessageBar intent={result.imported > 0 ? 'success' : 'info'} layout="multiline">
          <MessageBarBody>
            <MessageBarTitle>
              {result.imported > 0
                ? `${result.imported} ${result.imported === 1 ? 'chat' : 'chats'} imported from ${name}`
                : `Nothing new to import from ${name}`}
            </MessageBarTitle>
            {[
              result.already_imported > 0 &&
                `${result.already_imported} ${result.already_imported === 1 ? 'was' : 'were'} already here and left as they are.`,
              result.empty > 0 && `${result.empty} had no messages and were skipped.`,
              result.imported > 0 && `They are in the project “Imported from ${name}”.`,
            ]
              .filter(Boolean)
              .join(' ')}
          </MessageBarBody>
        </MessageBar>
      )}
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      <Caption1 className={s.sub}>
        What you said about yourself in those chats is added to memory in the background, the same way it is when you
        say it here, and shows on the Memory page. Text only: images, files and voice notes are not brought over.
      </Caption1>
    </Section>
  );
}
