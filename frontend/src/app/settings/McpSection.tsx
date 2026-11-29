import { useCallback, useEffect, useState } from 'react';
import {
  Button,
  Caption1,
  Card,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Radio,
  RadioGroup,
  Text,
  Textarea,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { busyButtonClass } from '@primnox/ui';
import { AddRegular, ArrowClockwiseRegular, DeleteRegular } from '@fluentui/react-icons';
import { api, type McpServer } from '../../lib/crs';
import { Section, StatusDot, useSettingsStyles } from './shared';

const useStyles = makeStyles({
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  tools: { color: tokens.colorNeutralForeground3, overflowWrap: 'anywhere' },
  form: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM },
});

/* MCP servers: the connector ecosystem ChatGPT and Claude use, here.
 *
 * Unlike the integrations above these are not read-only and not checked by
 * Primnox: a server is someone else's program, run with your rights. So the
 * section says that, and every call one of its tools makes asks first. */
export function McpSection() {
  const s = useSettingsStyles();
  const styles = useStyles();
  const [servers, setServers] = useState<McpServer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setServers((await api.mcpServers())?.servers ?? []);
      setError(null);
    } catch (e) {
      setServers([]);
      setError(e instanceof Error ? e.message : 'Could not load MCP servers.');
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const act = async (id: string, run: () => Promise<unknown>) => {
    setBusy(id);
    try {
      await run();
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'That did not work.');
    } finally {
      setBusy(null);
    }
  };

  return (
    <Section
      title="MCP servers"
      lead="Add tools from any Model Context Protocol server: a program on this computer, or a remote URL. A server is software Primnox did not write, running with your rights, so Primnox asks you before every call one of its tools makes."
      actions={
        <Button icon={<AddRegular />} onClick={() => setAdding(true)}>
          Add server
        </Button>
      }
    >
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {servers?.length === 0 && <Caption1 className={s.sub}>No MCP servers yet.</Caption1>}
      <div className={styles.list}>
        {servers?.map((m) => (
          <Card key={m.id} orientation="horizontal" className={s.cardRow}>
            <div className={s.cardMain}>
              <div className={s.titleLine}>
                <Text weight="semibold">{m.name}</Text>
                <span className={s.status}>
                  <StatusDot tone={m.status === 'connected' ? 'ok' : m.status === 'error' ? 'bad' : m.status === 'connecting' ? 'warn' : 'idle'} />
                  {m.status === 'connected'
                    ? `${m.tools.length} ${m.tools.length === 1 ? 'tool' : 'tools'}`
                    : m.status === 'connecting'
                      ? 'Starting…'
                      : m.status === 'error'
                        ? 'Not working'
                        : 'Off'}
                </span>
              </div>
              <Caption1 className={s.mono}>{m.url || [m.command, ...m.args].join(' ')}</Caption1>
              {m.env_names.length > 0 && (
                <Caption1 className={s.sub}>Environment: {m.env_names.join(', ')}</Caption1>
              )}
              {m.error && <Caption1 className={s.bad}>{m.error}</Caption1>}
              {m.tools.length > 0 && <Caption1 className={styles.tools}>{m.tools.join(' · ')}</Caption1>}
            </div>
            <div className={s.cardActions}>
              <Button
                size="small"
                appearance="subtle"
                icon={<ArrowClockwiseRegular />}
                className={busyButtonClass('retry', busy === m.id)}
                disabled={busy === m.id}
                onClick={() => act(m.id, () => api.reconnectMcpServer(m.id))}
              >
                Restart
              </Button>
              <Button
                size="small"
                appearance="subtle"
                icon={<DeleteRegular />}
                aria-label={`Remove ${m.name}`}
                disabled={busy === m.id}
                onClick={() => act(m.id, () => api.removeMcpServer(m.id))}
              />
            </div>
          </Card>
        ))}
      </div>
      {adding && (
        <AddDialog
          onClose={() => setAdding(false)}
          onAdded={async () => {
            setAdding(false);
            await load();
          }}
        />
      )}
    </Section>
  );
}

function parseEnv(text: string): Record<string, string> {
  const env: Record<string, string> = {};
  for (const line of text.split('\n')) {
    const i = line.indexOf('=');
    if (i > 0) env[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  }
  return env;
}

function AddDialog({ onClose, onAdded }: { onClose: () => void; onAdded: () => Promise<void> }) {
  const styles = useStyles();
  const s = useSettingsStyles();
  const [kind, setKind] = useState<'local' | 'remote'>('local');
  const [name, setName] = useState('');
  const [command, setCommand] = useState('');
  const [args, setArgs] = useState('');
  const [url, setUrl] = useState('');
  const [env, setEnv] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const ready = name.trim() && (kind === 'local' ? command.trim() : url.trim());
  const submit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      const server = await api.addMcpServer(
        kind === 'local'
          ? { name: name.trim(), command: command.trim(), args, env: parseEnv(env) }
          : { name: name.trim(), url: url.trim() },
      );
      if (server?.status === 'error') {
        setError(`Added, but it is not working: ${server.error}`);
        setSubmitting(false);
        return;
      }
      await onAdded();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not add that server.');
      setSubmitting(false);
    }
  };

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <DialogBody>
          <DialogTitle>Add an MCP server</DialogTitle>
          <DialogContent>
            <div className={styles.form}>
              <RadioGroup layout="horizontal" value={kind} onChange={(_, d) => setKind(d.value as 'local' | 'remote')}>
                <Radio value="local" label="A program on this computer" />
                <Radio value="remote" label="A remote URL" />
              </RadioGroup>
              <Field label="Name" required>
                <Input value={name} onChange={(_, d) => setName(d.value)} placeholder="Notes folder" />
              </Field>
              {kind === 'local' ? (
                <>
                  <Field label="Command" required hint="The program that runs the server, e.g. npx, uvx or python.">
                    <Input className={s.mono} value={command} onChange={(_, d) => setCommand(d.value)} placeholder="npx" />
                  </Field>
                  <Field label="Arguments" hint="As you would type them after the command.">
                    <Input
                      className={s.mono}
                      value={args}
                      onChange={(_, d) => setArgs(d.value)}
                      placeholder="-y @modelcontextprotocol/server-filesystem C:\Users\you\Notes"
                    />
                  </Field>
                  <Field
                    label="Environment variables"
                    hint="One NAME=value per line, for a key the server needs. Stored in Primnox's database on this device and given only to this server."
                  >
                    <Textarea className={s.mono} value={env} onChange={(_, d) => setEnv(d.value)} placeholder="API_TOKEN=…" />
                  </Field>
                </>
              ) : (
                <Field label="URL" required hint="A streamable HTTP endpoint. Servers that need you to sign in are not supported yet.">
                  <Input className={s.mono} value={url} onChange={(_, d) => setUrl(d.value)} placeholder="https://example.com/mcp" />
                </Field>
              )}
              {error && (
                <MessageBar intent="error" layout="multiline">
                  <MessageBarBody>{error}</MessageBarBody>
                </MessageBar>
              )}
            </div>
          </DialogContent>
          <DialogActions>
            <Button appearance="secondary" onClick={onClose} disabled={submitting}>
              {error?.startsWith('Added') ? 'Close' : 'Cancel'}
            </Button>
            <Button
              appearance="primary"
              className={mergeClasses(busyButtonClass('long', submitting))}
              disabled={!ready || submitting || !!error?.startsWith('Added')}
              onClick={submit}
            >
              {submitting ? 'Starting it…' : 'Add'}
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
