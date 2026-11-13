import { useEffect, useMemo, useState } from 'react';
import {
  Button,
  Caption1,
  Dropdown,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Option,
  Radio,
  RadioGroup,
  Spinner,
  Switch,
  Text,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { api, type SettingsDescription } from '../../lib/crs';
import { Section, useSettingsStyles } from './shared';

const useStyles = makeStyles({
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, maxWidth: '560px' },
  saveBar: {
    position: 'sticky',
    bottom: 0,
    display: 'flex',
    justifyContent: 'flex-end',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalM} 0`,
    backgroundColor: tokens.colorNeutralBackground3,
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  statusRow: { display: 'flex', justifyContent: 'space-between', gap: tokens.spacingHorizontalL, padding: `${tokens.spacingVerticalXS} 0` },
});

const APPROVAL: { value: string; label: string; hint: string }[] = [
  { value: 'off', label: 'Always ask', hint: 'Every tool that can change something asks first.' },
  { value: 'safe', label: 'Ask for shell only', hint: 'Sandboxed code runs on its own; shell commands ask.' },
  { value: 'all', label: 'Never ask', hint: 'Everything runs without a prompt. Each grant is still recorded in the turn.' },
];

/* The settings that aren't a model choice or a privacy switch.
 *
 * One draft and one Save for the whole tab, because these are read together
 * by the runtime and a half-saved form is how a base URL ends up pointing at
 * one provider with another provider's model name. Activating a profile under
 * Models overwrites the manual provider fields, and the tab says so.
 *
 * Environment variables outrank stored values (settings/service.py), so each
 * field shows the effective value when it differs from what's stored.
 */
export function AdvancedTab() {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [data, setData] = useState<SettingsDescription | null>(null);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [apiKey, setApiKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ intent: 'success' | 'warning' | 'error'; text: string } | null>(null);

  const load = () =>
    api
      .describeSettings()
      .then((d) => {
        setData(d);
        setDraft({});
      })
      .catch((e: Error) => setNote({ intent: 'error', text: e.message }));

  useEffect(() => {
    load();
  }, []);

  const value = (key: string) => draft[key] ?? String(data?.stored?.[key] ?? '');
  const set = (key: string, v: string) =>
    setDraft((d) => {
      const stored = String(data?.stored?.[key] ?? '');
      if (v === stored) {
        const { [key]: _drop, ...rest } = d;
        return rest;
      }
      return { ...d, [key]: v };
    });

  const overridden = (key: string) => {
    const eff = data?.effective?.[key];
    const stored = String(data?.stored?.[key] ?? '');
    return eff !== undefined && eff !== '' && eff !== stored ? eff : null;
  };

  const dirty = Object.keys(draft).length > 0 || apiKey.trim().length > 0;

  const save = async () => {
    setBusy(true);
    setNote(null);
    try {
      const res = await api.writeSettingsWithKey(draft, apiKey.trim() || undefined);
      setData(res);
      setDraft({});
      setApiKey('');
      const rejected = Object.entries(res.rejected ?? {});
      setNote(
        rejected.length
          ? { intent: 'warning', text: rejected.map(([k, v]) => `${k}: ${v}`).join(' · ') }
          : { intent: 'success', text: 'Saved. Applies from the next message.' },
      );
    } catch (e) {
      setNote({ intent: 'error', text: e instanceof Error ? e.message : 'Could not save.' });
    } finally {
      setBusy(false);
    }
  };

  // Unset means the backend's default, which the backend reports. This used
  // to assume "safe" — "Ask for shell only" was shown while shell commands
  // ran without asking.
  const approval = value('sandbox.auto_approve') || data?.defaults?.['sandbox.auto_approve'] || 'all';
  const approvalHint = useMemo(() => APPROVAL.find((a) => a.value === approval)?.hint, [approval]);

  if (!data) {
    return (
      <>
        <Title2>Advanced</Title2>
        {note ? (
          <MessageBar intent="error">
            <MessageBarBody>{note.text}</MessageBarBody>
          </MessageBar>
        ) : (
          <Spinner size="small" />
        )}
      </>
    );
  }

  const envNote = (key: string) => {
    const eff = overridden(key);
    return eff ? `An environment variable sets this to "${eff}", which wins over the saved value.` : undefined;
  };

  return (
    <>
      <Title2>Advanced</Title2>
      <Caption1 className={s.lead}>Permissions, reasoning, file history, diagnostics, and a manual provider override.</Caption1>
      <br />

      <Section title="Permissions" lead="When a tool wants to change something, whether Primnox asks you first.">
        <Field hint={envNote('sandbox.auto_approve') ?? approvalHint}>
          <RadioGroup value={approval} onChange={(_, d) => set('sandbox.auto_approve', d.value)}>
            {APPROVAL.map((a) => (
              <Radio key={a.value} value={a.value} label={a.label} />
            ))}
          </RadioGroup>
        </Field>
      </Section>

      <Section title="Model behaviour">
        <div className={s.row}>
          <div className={s.rowText}>
            <Text weight="semibold">Extended thinking</Text>
            <Caption1 className={s.sub}>
              Anthropic models only, and only ones that support it — a model that doesn't answers with an error rather than
              ignoring the request. Streamed reasoning shows above the reply in its own collapsed block.
            </Caption1>
          </div>
          <Switch
            checked={value('model.thinking_enabled') === 'on'}
            onChange={(_, d) => set('model.thinking_enabled', d.checked ? 'on' : 'off')}
            aria-label="Extended thinking"
          />
        </div>
        <div className={s.row}>
          <div className={s.rowText}>
            <Text weight="semibold">Keep old versions of regenerated files</Text>
            <Caption1 className={s.sub}>
              On keeps superseded files so a regeneration can be undone. Off keeps the record of what changed but lets the old
              bytes go.
            </Caption1>
          </div>
          <Switch
            checked={(value('assets.version_retention') || 'keep') === 'keep'}
            onChange={(_, d) => set('assets.version_retention', d.checked ? 'keep' : 'history')}
            aria-label="Keep old versions of regenerated files"
          />
        </div>
      </Section>

      <Section title="Using your computer">
        <div className={s.row}>
          <div className={s.rowText}>
            <Text weight="semibold">Let go when I use the mouse</Text>
            <Caption1 className={s.sub}>
              While Primnox controls a window, a click, the wheel or a real movement of your own mouse takes control back at
              once. Not while it is drawing, when your input is held: hold Esc then. Off leaves Esc and Take back control.
            </Caption1>
          </div>
          <Switch
            checked={(value('computer.let_go_on_mouse') || 'on') !== 'off'}
            onChange={(_, d) => set('computer.let_go_on_mouse', d.checked ? 'on' : 'off')}
            aria-label="Let go when I use the mouse"
          />
        </div>
        <div className={s.row}>
          <div className={s.rowText}>
            <Text weight="semibold">Record the screen while Primnox controls it</Text>
            <Caption1 className={s.sub}>
              The whole screen, for as long as a window is handed over, kept as a video with the reply. It stays on this
              computer. Everything on screen is recorded, not only that window.
            </Caption1>
          </div>
          <Switch
            checked={value('computer.record_footage') === 'on'}
            onChange={(_, d) => set('computer.record_footage', d.checked ? 'on' : 'off')}
            aria-label="Record the screen while Primnox controls it"
          />
        </div>
      </Section>

      <Section title="Diagnostics">
        <div className={s.row}>
          <div className={s.rowText}>
            <Text weight="semibold">Record a trace for every turn</Text>
            <Caption1 className={s.sub}>Lets a turn be replayed exactly. Each reply then has a Trace view.</Caption1>
          </div>
          <Switch
            checked={value('diagnostics.trace') === '1'}
            onChange={(_, d) => set('diagnostics.trace', d.checked ? '1' : '')}
            aria-label="Record a trace for every turn"
          />
        </div>
        <div className={s.row}>
          <div className={s.rowText}>
            <Text weight="semibold">Use the echo provider</Text>
            <Caption1 className={s.sub}>
              No network and no key: replies repeat your message. Tells a runtime problem apart from a provider problem.
            </Caption1>
          </div>
          <Switch
            checked={value('provider.force_echo') === 'echo'}
            onChange={(_, d) => set('provider.force_echo', d.checked ? 'echo' : '')}
            aria-label="Use the echo provider"
          />
        </div>
      </Section>

      <Section
        title="Manual provider"
        lead="Edited directly, for an endpoint you haven't saved as a profile. Activating a profile under Models overwrites these."
      >
        <div className={styles.form}>
          <Field label="Base URL" hint={envNote('provider.base_url')}>
            <Input value={value('provider.base_url')} onChange={(_, d) => set('provider.base_url', d.value)} placeholder="https://api.anthropic.com" />
          </Field>
          <Field label="Model" hint={envNote('provider.model')}>
            <Input value={value('provider.model')} onChange={(_, d) => set('provider.model', d.value)} placeholder="claude-sonnet-5" />
          </Field>
          <Field label="API style" hint={envNote('provider.api_type')}>
            <Dropdown
              value={value('provider.api_type') === 'anthropic' ? 'Anthropic' : 'OpenAI-compatible'}
              selectedOptions={[value('provider.api_type') || 'openai']}
              onOptionSelect={(_, d) => set('provider.api_type', d.optionValue ?? 'openai')}
            >
              <Option value="openai">OpenAI-compatible</Option>
              <Option value="anthropic">Anthropic</Option>
            </Dropdown>
          </Field>
          <Field
            label="API key"
            hint={`Written to ${data.env_file}, never to the database, and never shown back. Leave blank to keep the current one.`}
          >
            <Input
              type="password"
              value={apiKey}
              onChange={(_, d) => setApiKey(d.value)}
              placeholder={data.api_key_present ? '•••••••• stored' : 'not set'}
            />
          </Field>
        </div>
      </Section>

      <Section title="Status">
        {Object.entries(data.status).map(([k, v]) => (
          <div key={k} className={styles.statusRow}>
            <Caption1 className={s.sub}>{k.replace(/_/g, ' ')}</Caption1>
            <Caption1 className={s.mono}>{String(v)}</Caption1>
          </div>
        ))}
      </Section>

      {note && (
        <MessageBar intent={note.intent} layout="multiline">
          <MessageBarBody>{note.text}</MessageBarBody>
        </MessageBar>
      )}
      <div className={styles.saveBar}>
        <Button
          appearance="subtle"
          disabled={!dirty || busy}
          onClick={() => {
            setDraft({});
            setApiKey('');
          }}
        >
          Discard
        </Button>
        <Button appearance="primary" disabled={!dirty || busy} onClick={save}>
          Save
        </Button>
      </div>
    </>
  );
}
