import { useEffect, useState } from 'react';
import {
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Dropdown,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Option,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { GooSpinner } from '@primnox/ui';
import { api, type ConnectionTest, type ModelProfileRow, type ModelProfiles } from '../../lib/crs';
import { IS_WEB } from '../../lib/platform';
import { sameHost } from '../../lib/sameHost';

const useStyles = makeStyles({
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
  // Top-aligned: the hint under one stretched the other's box to match. One column on a phone.
  two: { display: 'grid', gridTemplateColumns: IS_WEB ? 'minmax(0, 1fr)' : 'repeat(2, minmax(0, 1fr))', alignItems: 'start', gap: tokens.spacingHorizontalM, '@media (max-width: 480px)': { gridTemplateColumns: 'minmax(0, 1fr)' }, '& .fui-Dropdown': { minWidth: 0 } },
  actions: { '& .fui-Button': { whiteSpace: 'nowrap', flexShrink: 0 } },
});

const ALL_KINDS: { value: string; label: string; hint: string }[] = [
  { value: 'ollama', label: 'Ollama (this device)', hint: 'Runs locally. Never scrubbed, because nothing leaves the device.' },
  { value: 'local', label: 'Other local server', hint: 'An OpenAI-compatible server on this machine.' },
  { value: 'gateway', label: 'Gateway', hint: 'A router such as OmniRoute that forwards to hosted providers.' },
  { value: 'cloud', label: 'Cloud provider', hint: 'A hosted API. Turns sent here are scrubbed when Privacy Mirror is on.' },
];

/* Primnox Web reaches hosted providers only, straight from the browser, and has
   no Privacy Mirror (docs/ARCHITECTURE_WEB.md D7): its one kind says so. */
const KINDS = IS_WEB
  ? [{ value: 'cloud', label: 'Cloud provider', hint: 'A hosted API. Your browser calls it directly; Primnox doesn\u2019t relay your messages.' }]
  : ALL_KINDS;

const DEFAULT_URL: Record<string, string> = {
  ollama: 'http://127.0.0.1:11434/v1',
  local: 'http://127.0.0.1:8080/v1',
  gateway: 'http://127.0.0.1:20128/v1',
  cloud: 'https://api.anthropic.com',
};

/* Adding or editing a provider.
 *
 * Test before save: finding out a key is wrong should not cost a saved
 * profile and a failed conversation. The key is write-only — an edit that
 * leaves the field blank keeps the stored key, because the backend reads an
 * empty string as "forget the credential", and a form round-trip must never
 * do that silently.
 */
export function ProfileDialog({
  open,
  editing,
  onClose,
  onSaved,
}: {
  open: boolean;
  editing: ModelProfileRow | null;
  onClose: () => void;
  onSaved: (next: ModelProfiles) => void;
}) {
  const styles = useStyles();
  const [name, setName] = useState('');
  const [kind, setKind] = useState('cloud');
  const [apiType, setApiType] = useState<'anthropic' | 'openai'>('openai');
  const [baseUrl, setBaseUrl] = useState('');
  const [model, setModel] = useState('');
  const [key, setKey] = useState('');
  const [test, setTest] = useState<ConnectionTest | 'running' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setName(editing?.name ?? '');
    setKind(editing?.kind ?? 'cloud');
    setApiType(editing?.api_type ?? 'openai');
    setBaseUrl(editing?.base_url ?? '');
    setModel(editing?.model ?? '');
    setKey('');
    setTest(null);
    setError(null);
  }, [open, editing]);

  const runTest = async () => {
    setTest('running');
    try {
      // Probing a saved profile uses its stored key when none was typed.
      const result = editing && !key.trim() && !keyGoes ? await api.testProfile(editing.name) : await api.testConnection(baseUrl.trim(), key.trim());
      setTest(result);
      if (result.ok && !model && result.models.length) setModel(result.models[0]);
    } catch (e) {
      setTest({ ok: false, reason: 'error', error: e instanceof Error ? e.message : 'failed', latency_ms: 0, models: [], status: null });
    }
  };

  const save = async (activate: boolean) => {
    setError(null);
    if (!name.trim() || !baseUrl.trim()) {
      setError('A name and a base URL are required.');
      return;
    }
    setBusy(true);
    try {
      const next = await api.saveProfile({
        name: name.trim(),
        base_url: baseUrl.trim(),
        api_type: apiType,
        kind,
        model: model.trim() || undefined,
        ...(key.trim() ? { api_key: key.trim() } : {}),
        activate,
      });
      onSaved(next);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save that provider.');
    } finally {
      setBusy(false);
    }
  };

  // A saved key stays with the host it was given for (settings/models.py `save`), so say so before it goes.
  const keyGoes = !!editing?.has_key && !sameHost(editing.base_url, baseUrl);
  const models = test && test !== 'running' && test.ok ? test.models : editing?.models ?? [];
  const kindHint = KINDS.find((k) => k.value === kind)?.hint;

  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>{editing ? `Edit ${editing.name}` : 'Add a provider'}</DialogTitle>
          <DialogContent className={styles.form}>
            <Field label="Name" required>
              <Input value={name} disabled={!!editing} onChange={(_, d) => setName(d.value)} placeholder="My Anthropic account" />
            </Field>
            <div className={styles.two}>
              {KINDS.length > 1 && <Field label="Kind" hint={kindHint}>
                <Dropdown
                  value={KINDS.find((k) => k.value === kind)?.label}
                  selectedOptions={[kind]}
                  onOptionSelect={(_, d) => {
                    const next = d.optionValue ?? 'cloud';
                    setKind(next);
                    if (!baseUrl) setBaseUrl(DEFAULT_URL[next] ?? '');
                  }}
                >
                  {KINDS.map((k) => (
                    <Option key={k.value} value={k.value}>
                      {k.label}
                    </Option>
                  ))}
                </Dropdown>
              </Field>}
              <Field label="API style" hint={KINDS.length > 1 ? undefined : kindHint}>
                <Dropdown
                  value={apiType === 'anthropic' ? 'Anthropic' : 'OpenAI-compatible'}
                  selectedOptions={[apiType]}
                  onOptionSelect={(_, d) => setApiType((d.optionValue as 'anthropic' | 'openai') ?? 'openai')}
                >
                  <Option value="openai">OpenAI-compatible</Option>
                  <Option value="anthropic">Anthropic</Option>
                </Dropdown>
              </Field>
            </div>
            <Field label="Base URL" required>
              <Input value={baseUrl} onChange={(_, d) => setBaseUrl(d.value)} placeholder={DEFAULT_URL[kind]} />
            </Field>
            <Field
              label="API key"
              hint={
                keyGoes
                  ? 'The saved key was for the old address and won’t be sent to this one. Enter the key for this address, if it needs one.'
                  : editing?.has_key
                  ? 'A key is stored. Leave this blank to keep it.'
                  : IS_WEB
                    ? 'Kept in this browser, and never shown again.'
                    : 'Kept in the OS keyring, never in the database, and never shown again.'
              }
            >
              <Input type="password" value={key} onChange={(_, d) => setKey(d.value)} placeholder={editing?.has_key && !keyGoes ? '•••••••• stored' : ''} />
            </Field>
            <Field label="Model" hint={models.length ? `${models.length} offered by this endpoint` : 'Test the connection to list what it offers.'}>
              {models.length ? (
                <Dropdown value={model} selectedOptions={[model]} onOptionSelect={(_, d) => setModel(d.optionValue ?? '')}>
                  {models.map((m) => (
                    <Option key={m} value={m}>
                      {m}
                    </Option>
                  ))}
                </Dropdown>
              ) : (
                <Input value={model} onChange={(_, d) => setModel(d.value)} placeholder="claude-sonnet-5" />
              )}
            </Field>

            {test === 'running' && <GooSpinner size="tiny" label="Testing…" />}
            {test && test !== 'running' && (
              <MessageBar intent={test.ok ? 'success' : 'error'} layout="multiline">
                <MessageBarBody>
                  {test.ok
                    ? `Reachable in ${Math.round(test.latency_ms)} ms. A model list is not proof completions work — some endpoints list models and still refuse them.`
                    : `${test.reason.replace(/_/g, ' ')}: ${test.error}`}
                </MessageBarBody>
              </MessageBar>
            )}
            {error && (
              <MessageBar intent="error" layout="multiline">
                <MessageBarBody>{error}</MessageBarBody>
              </MessageBar>
            )}
            {!editing && !IS_WEB && (
              <Caption1>
                Hosted models are usually easier through OmniRoute, which keeps the keys on its side and falls back
                between providers.
              </Caption1>
            )}
          </DialogContent>
          <DialogActions className={styles.actions}>
            <Button appearance="subtle" onClick={runTest} disabled={!baseUrl.trim() || test === 'running'}>
              Test connection
            </Button>
            <Button appearance="secondary" onClick={() => save(false)} disabled={busy}>
              Save
            </Button>
            <Button appearance="primary" onClick={() => save(true)} disabled={busy}>
              Save and use
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
