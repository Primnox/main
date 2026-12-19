import { useCallback, useEffect, useState } from 'react';
import {
  Badge,
  Body1,
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Radio,
  RadioGroup,
  Switch,
  Tab,
  TabList,
  Textarea,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { DeskTitle } from '../desk/DeskTitle';
import { Dialog } from '../Dialog';
import { GooSpinner, PnxDelete16, PnxPlay16, PnxRefresh16 } from '@primnox/ui';
import {
  api,
  type CodeAgent,
  type CodeHooks,
  type CodeMcp,
  type CodeMemory,
  type CodePlugin,
  type CodeSchedule,
  type CodeUsage,
  type CodeWorktree,
  type CodeHookRow,
} from '../../lib/crs';
import { codeError } from './errors';

/* Deleting a schedule (a prompt you wrote) or removing a plugin went on one
   press, with no undo. The first press asks; the second does it; moving away
   puts the button back. */
function ConfirmDelete({ label, onConfirm, disabled }: { label: string; onConfirm: () => void; disabled?: boolean }) {
  const [asking, setAsking] = useState(false);
  return asking ? (
    <Button
      appearance="primary"
      size="small"
      className="pnx-danger"
      autoFocus
      disabled={disabled}
      onBlur={() => setAsking(false)}
      onClick={() => {
        setAsking(false);
        onConfirm();
      }}
    >
      Delete?
    </Button>
  ) : (
    <Tooltip content="Delete" relationship="description">
      <Button appearance="subtle" size="small" icon={<PnxDelete16 />} disabled={disabled} aria-label={label} onClick={() => setAsking(true)} />
    </Tooltip>
  );
}

// A request's status in words: "last: completed" was the database's.
const LAST: Record<string, string> = { completed: 'finished', failed: 'failed', cancelled: 'stopped', awaiting_input: 'waiting for you' };

/* One place for what a project brings and what runs by itself: permission
   rules and hooks, MCP servers, named agents, schedules, plugins, the
   instructions files, and (for a worktree session) merging back. */

export type SetupTab = 'rules' | 'mcp' | 'agents' | 'schedules' | 'plugins' | 'memory' | 'session';

const TABS: { value: SetupTab; label: string }[] = [
  { value: 'rules', label: 'Rules & hooks' },
  { value: 'mcp', label: 'MCP servers' },
  { value: 'agents', label: 'Agents' },
  { value: 'schedules', label: 'Schedules' },
  { value: 'plugins', label: 'Plugins' },
  { value: 'memory', label: 'Memory' },
  { value: 'session', label: 'Session' },
];

const useStyles = makeStyles({
  surface: { maxWidth: '760px', width: 'min(760px, 96vw)' },
  body: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, minHeight: 'min(520px, 60vh)', maxHeight: '70vh', overflowY: 'auto' },
  muted: { color: tokens.colorNeutralForeground3, display: 'block' },
  section: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  heading: { fontWeight: tokens.fontWeightSemibold, marginTop: tokens.spacingVerticalS },
  list: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground3,
    minWidth: 0,
  },
  grow: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: '2px' },
  mono: { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, overflowWrap: 'anywhere' },
  form: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: tokens.spacingHorizontalM },
  wide: { gridColumn: '1 / -1' },
  actions: { display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'center', flexWrap: 'wrap' },
  editor: { '& textarea': { fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, minHeight: '260px' } },
  stats: { display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: tokens.spacingHorizontalM },
  stat: { display: 'flex', flexDirection: 'column', padding: tokens.spacingHorizontalS, borderRadius: tokens.borderRadiusMedium, backgroundColor: tokens.colorNeutralBackground3 },
  statValue: { fontSize: tokens.fontSizeBase500, fontWeight: tokens.fontWeightSemibold },
});

function Empty({ children }: { children: React.ReactNode }) {
  const s = useStyles();
  return <Body1 className={s.muted}>{children}</Body1>;
}

function ErrorBar({ error }: { error: string | null }) {
  return error ? (
    <MessageBar intent="error" layout="multiline">
      <MessageBarBody>{error}</MessageBarBody>
    </MessageBar>
  ) : null;
}

/* ── Rules & hooks ───────────────────────────────────────────────────── */

function RulesTab({ sessionId }: { sessionId: string }) {
  const s = useStyles();
  const [data, setData] = useState<CodeHooks | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.codeHooks(sessionId).then(setData).catch((e) => setError(codeError(e)));
  }, [sessionId]);
  const act = (p: Promise<CodeHooks>) => p.then(setData).catch((e) => setError(codeError(e)));
  if (!data) return error ? <ErrorBar error={error} /> : <GooSpinner size="small" />;
  return (
    <div className={s.section}>
      <Body1 className={s.muted}>
        From <span className={s.mono}>.primnox/settings.json</span> or <span className={s.mono}>.claude/settings.json</span> in the project, and
        your own <span className={s.mono}>code_settings.json</span>. Deny and ask rules always apply. A project’s allow rules and hooks run programs or skip
        questions, so they wait for you.
      </Body1>
      <ErrorBar error={error} />
      {data.waiting && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>
            This project asks for {data.waiting.allow.length} allow rule{data.waiting.allow.length === 1 ? '' : 's'} and{' '}
            {data.waiting.hooks.length} hook{data.waiting.hooks.length === 1 ? '' : 's'}. Read them below before approving.
          </MessageBarBody>
        </MessageBar>
      )}
      {data.waiting && (
        <div className={s.list}>
          {data.waiting.allow.map((r) => (
            <div key={`wa-${r}`} className={s.row}>
              <Badge appearance="tint" color="warning">allow</Badge>
              <span className={s.mono}>{r}</span>
            </div>
          ))}
          {data.waiting.hooks.map((h, i) => (
            <div key={`wh-${i}`} className={s.row}>
              <Badge appearance="tint" color="warning">{h.event}</Badge>
              <div className={s.grow}>
                <span className={s.mono}>{h.command}</span>
                <Caption1 className={s.muted}>{h.matcher ? `on ${h.matcher}` : /ToolUse/.test(h.event) ? 'on every tool' : HOOK_WHEN[h.event] ?? 'every time'}{hookKind(h)} · {h.source}</Caption1>
              </div>
            </div>
          ))}
          <div className={s.actions}>
            <Button appearance="primary" onClick={() => act(api.trustCodeHooks(sessionId))}>
              Approve these
            </Button>
          </div>
        </div>
      )}
      <Body1 className={s.heading}>Deny</Body1>
      {data.deny.length ? (
        <div className={s.list}>{data.deny.map((r) => <div key={r} className={s.row}><span className={s.mono}>{r}</span></div>)}</div>
      ) : (
        <Empty>No deny rules.</Empty>
      )}
      <Body1 className={s.heading}>Always ask</Body1>
      {data.ask?.length ? (
        <div className={s.list}>{data.ask.map((r) => <div key={r} className={s.row}><span className={s.mono}>{r}</span></div>)}</div>
      ) : (
        <Empty>No ask rules.</Empty>
      )}
      <Body1 className={s.heading}>Allow without asking</Body1>
      {data.allow.length ? (
        <div className={s.list}>{data.allow.map((r) => <div key={r} className={s.row}><span className={s.mono}>{r}</span></div>)}</div>
      ) : (
        <Empty>No allow rules in force.</Empty>
      )}
      <Body1 className={s.heading}>Hooks</Body1>
      {data.hooks.length ? (
        <div className={s.list}>
          {data.hooks.map((h, i) => (
            <div key={i} className={s.row}>
              <Badge appearance="tint">{h.event}</Badge>
              <div className={s.grow}>
                <span className={s.mono}>{h.command}</span>
                <Caption1 className={s.muted}>{h.matcher ? `on ${h.matcher}` : /ToolUse/.test(h.event) ? 'on every tool' : HOOK_WHEN[h.event] ?? 'every time'}{hookKind(h)} · {h.source}</Caption1>
              </div>
            </div>
          ))}
        </div>
      ) : (
        <Empty>No hooks in force.</Empty>
      )}
      {!data.waiting && (data.allow.length > 0 || data.hooks.length > 0) && (
        <div className={s.actions}>
          <Button appearance="subtle" onClick={() => act(api.revokeCodeHooks(sessionId))}>
            Withdraw approval of the project’s rules and hooks
          </Button>
        </div>
      )}
    </div>
  );
}

/* ── MCP servers ─────────────────────────────────────────────────────── */

const STATE_COLOR = { ready: 'success', failed: 'danger', starting: 'informative', stopped: 'subtle', off: 'subtle' } as const;

function McpTab({ sessionId }: { sessionId: string }) {
  const s = useStyles();
  const [data, setData] = useState<CodeMcp | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.codeMcp(sessionId).then(setData).catch((e) => setError(codeError(e))), [sessionId]);
  useEffect(() => {
    void load();
  }, [load]);
  const act = (p: Promise<CodeMcp>) => {
    setBusy(true);
    p.then(setData).catch((e) => setError(codeError(e))).finally(() => setBusy(false));
  };
  if (!data) return error ? <ErrorBar error={error} /> : <GooSpinner size="small" />;
  return (
    <div className={s.section}>
      <Body1 className={s.muted}>
        From the project’s <span className={s.mono}>.mcp.json</span> and your own <span className={s.mono}>mcp.json</span>. Their tools are named
        mcp__server__tool and ask like any other in Ask mode.
      </Body1>
      <ErrorBar error={error} />
      {data.waiting && (
        <>
          <MessageBar intent="warning" layout="multiline">
            <MessageBarBody>
              The project names {data.waiting.length} server{data.waiting.length === 1 ? '' : 's'}. A server is a program on this PC, or a service that
              gets whatever the model sends it.
            </MessageBarBody>
          </MessageBar>
          <div className={s.list}>
            {data.waiting.map((w) => (
              <div key={w.name} className={s.row}>
                <Badge appearance="tint" color="warning">{w.type}</Badge>
                <div className={s.grow}>
                  <span>{w.name}</span>
                  <Caption1 className={s.mono}>{w.target}</Caption1>
                </div>
              </div>
            ))}
          </div>
          <div className={s.actions}>
            <Button appearance="primary" disabled={busy} onClick={() => act(api.trustCodeMcp(sessionId))}>
              Approve and start
            </Button>
          </div>
        </>
      )}
      {data.servers.length ? (
        <div className={s.list}>
          {data.servers.map((m) => (
            <div key={m.name} className={s.row}>
              <Badge appearance="tint" color={STATE_COLOR[m.state] ?? 'subtle'}>{m.state}</Badge>
              <div className={s.grow}>
                <span>
                  {m.name} <Caption1 className={s.muted} style={{ display: 'inline' }}>· {m.source}</Caption1>
                </span>
                <Caption1 className={s.mono}>{m.target}</Caption1>
                {m.error && <Caption1 style={{ color: tokens.colorPaletteRedForeground1 }}>{m.error}</Caption1>}
                {m.tools.length > 0 && <Caption1 className={s.muted}>{m.tools.length} tools: {m.tools.slice(0, 8).join(', ')}{m.tools.length > 8 ? '…' : ''}</Caption1>}
              </div>
              <Tooltip content="Restart" relationship="description">
                <Button appearance="subtle" size="small" icon={<PnxRefresh16 />} disabled={busy} aria-label={`Restart ${m.name}`}
                  onClick={() => act(api.restartCodeMcp(sessionId, m.name))} />
              </Tooltip>
            </div>
          ))}
        </div>
      ) : (
        !data.waiting && <Empty>No MCP servers. Add one to the project’s .mcp.json, or to mcp.json in Primnox’s data folder for every project.</Empty>
      )}
    </div>
  );
}

/* ── Agents ──────────────────────────────────────────────────────────── */

function AgentsTab({ sessionId }: { sessionId: string }) {
  const s = useStyles();
  const [agents, setAgents] = useState<CodeAgent[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    // Another session's answer, landing after this one's, showed its agents here;
    // and the last session's list stayed up until the new one came.
    let live = true;
    setAgents(null);
    setError(null);
    api.codeAgents(sessionId).then(
      (r) => live && setAgents(r.agents),
      (e) => live && setError(codeError(e)),
    );
    return () => {
      live = false;
    };
  }, [sessionId]);
  if (!agents) return error ? <ErrorBar error={error} /> : <GooSpinner size="small" />;
  return (
    <div className={s.section}>
      <Body1 className={s.muted}>
        One Markdown file each in <span className={s.mono}>.primnox/agents</span> or <span className={s.mono}>.claude/agents</span>: a description, the
        tools it may use, then its instructions. Primnox hands one a task when it fits; ask for one by name too (“have the reviewer look at this”).
      </Body1>
      {agents.length ? (
        <div className={s.list}>
          {agents.map((a) => (
            <div key={a.name} className={s.row}>
              <Badge appearance="tint" color={a.acts ? 'warning' : 'informative'}>{a.acts ? 'acts' : 'looks'}</Badge>
              <div className={s.grow}>
                <span>{a.name}</span>
                <Caption1 className={s.muted}>{a.description}</Caption1>
                <Caption1 className={s.mono}>{a.tools.join(', ')} · {a.source}</Caption1>
                {a.unknown_tools.length > 0 && (
                  <Caption1 style={{ color: tokens.colorPaletteMarigoldForeground1 }}>Not available here: {a.unknown_tools.join(', ')}</Caption1>
                )}
              </div>
            </div>
          ))}
        </div>
      ) : (
        <Empty>No named agents yet. Primnox still uses plain helpers that only look.</Empty>
      )}
    </div>
  );
}

/* ── Schedules ───────────────────────────────────────────────────────── */

export const describeSchedule = (t: CodeSchedule) => {
  const when = t.kind === 'watch' ? `when ${t.watch} changes` : `every ${fmtSecs(t.every_s ?? 0)}`;
  const stop = [t.until ? `until “${t.until}”` : '', t.times_left != null ? `${t.times_left} run${t.times_left === 1 ? '' : 's'} left` : '']
    .filter(Boolean)
    .join(', ');
  return stop ? `${when}, ${stop}` : when;
};

export const fmtSecs = (secs: number) => {
  if (secs % 86400 === 0) return `${secs / 86400} day${secs === 86400 ? '' : 's'}`;
  if (secs % 3600 === 0) return `${secs / 3600} hour${secs === 3600 ? '' : 's'}`;
  if (secs % 60 === 0) return `${secs / 60} minute${secs === 60 ? '' : 's'}`;
  return `${secs} s`;
};

/* "/loop 10m run the tests until they pass" → the schedule it asks for. */
/** When the hooks that aren't about a tool run. */
const HOOK_WHEN: Record<string, string> = {
  SessionStart: 'when a session begins', SessionEnd: 'when a session is archived or deleted', UserPromptSubmit: 'before each message is read',
  SubagentStart: 'when a helper starts', SubagentStop: 'when a helper is done', Notification: 'when Primnox waits for an answer',
  Stop: 'before Primnox finishes', StopFailure: 'when a reply fails',
};

export function parseLoop(text: string): { every: string; prompt: string; until?: string } | null {
  const unit = String.raw`\d+(?:\.\d+)?\s*(?:days?|d|hours?|hrs?|h|minutes?|mins?|m|seconds?|secs?|s)`;
  const m = new RegExp(String.raw`^\s*((?:${unit})(?:\s*${unit})*)\s+([\s\S]+)$`, 'i').exec(text);
  if (!m) return null;
  let prompt = m[2].trim();
  let until: string | undefined;
  const u = /\s+until\s+["“]([^"”]+)["”]\s*$/i.exec(prompt);
  if (u) {
    until = u[1];
    prompt = prompt.slice(0, u.index).trim();
  }
  return prompt ? { every: m[1].replace(/\s+/g, ''), prompt, until } : null;
}

function SchedulesTab({ sessionId, initialPrompt }: { sessionId: string; initialPrompt?: string }) {
  const s = useStyles();
  const [rows, setRows] = useState<CodeSchedule[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [kind, setKind] = useState<'every' | 'watch'>('every');
  const [prompt, setPrompt] = useState(initialPrompt ?? '');
  const [every, setEvery] = useState('15m');
  const [watch, setWatch] = useState('src/**');
  const [until, setUntil] = useState('');
  const [times, setTimes] = useState('');
  const load = useCallback(() => api.codeSchedules(sessionId).then((r) => setRows(r.schedules)).catch((e) => setError(codeError(e))), [sessionId]);
  useEffect(() => {
    void load();
  }, [load]);
  const create = () => {
    setError(null);
    api
      .createCodeSchedule(sessionId, {
        prompt,
        ...(kind === 'every' ? { every } : { watch }),
        until: until.trim() || undefined,
        times: times.trim() ? Number(times) : undefined,
      })
      .then(() => {
        setPrompt('');
        setUntil('');
        setTimes('');
        return load();
      })
      .catch((e) => setError(codeError(e)));
  };
  const act = (p: Promise<unknown>) => p.then(load).catch((e) => setError(codeError(e)));
  return (
    <div className={s.section}>
      <Body1 className={s.muted}>
        A prompt that runs again by itself in this session while Primnox is open: every so often, or when files change. It waits for the session to
        be free, and asks for approval like any request. In the composer: <span className={s.mono}>/loop 15m run the tests until “ALL PASS”</span>.
      </Body1>
      <ErrorBar error={error} />
      {rows == null ? (
        <GooSpinner size="small" />
      ) : rows.length ? (
        <div className={s.list}>
          {rows.map((t) => (
            <div key={t.id} className={s.row}>
              <Switch checked={t.enabled} onChange={(_, d) => act(api.updateCodeSchedule(t.id, { enabled: d.checked }))}
                aria-label={`Run “${t.prompt}” on its schedule`} />
              <div className={s.grow}>
                <span>{t.prompt}</span>
                <Caption1 className={s.muted}>
                  {describeSchedule(t)} · ran {t.runs}×{t.last_status ? ` · last: ${LAST[t.last_status] ?? t.last_status}` : ''}
                  {t.ended ? ` · stopped: ${t.ended}` : ''}
                </Caption1>
              </div>
              <Tooltip content="Run now" relationship="description">
                <Button appearance="subtle" size="small" icon={<PnxPlay16 />} aria-label={`Run “${t.prompt}” now`}
                  onClick={() => act(api.updateCodeSchedule(t.id, { run_now: true }))} />
              </Tooltip>
              <ConfirmDelete label={`Delete the schedule “${t.prompt}”`} onConfirm={() => act(api.deleteCodeSchedule(t.id))} />
            </div>
          ))}
        </div>
      ) : (
        <Empty>Nothing scheduled in this session.</Empty>
      )}
      <Body1 className={s.heading}>New</Body1>
      <div className={s.form}>
        <Field label="What to do each time" className={s.wide}>
          <Textarea value={prompt} onChange={(_, d) => setPrompt(d.value)} placeholder="Run the tests and fix what fails" />
        </Field>
        <RadioGroup layout="horizontal" value={kind} onChange={(_, d) => setKind(d.value as 'every' | 'watch')} className={s.wide}>
          <Radio value="every" label="Every" />
          <Radio value="watch" label="When files change" />
        </RadioGroup>
        {kind === 'every' ? (
          <Field label="Interval" hint="e.g. 10m, 2h, 1h30m (at least 1m)">
            <Input value={every} onChange={(_, d) => setEvery(d.value)} />
          </Field>
        ) : (
          <Field label="Files" hint="A pattern inside the project, e.g. src/** or *.py">
            <Input value={watch} onChange={(_, d) => setWatch(d.value)} />
          </Field>
        )}
        <Field label="Stop when a reply says" hint="Optional">
          <Input value={until} onChange={(_, d) => setUntil(d.value)} placeholder="ALL TESTS PASS" />
        </Field>
        <Field label="At most this many runs" hint="Optional">
          <Input type="number" min={1} max={1000} value={times} onChange={(_, d) => setTimes(d.value)} />
        </Field>
      </div>
      <div className={s.actions}>
        <Button appearance="primary" disabled={!prompt.trim()} onClick={create}>
          Schedule
        </Button>
      </div>
    </div>
  );
}

/* ── Plugins ─────────────────────────────────────────────────────────── */

function PluginsTab() {
  const s = useStyles();
  const [rows, setRows] = useState<CodePlugin[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState('');
  const [subdir, setSubdir] = useState('');
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => api.codePlugins().then((r) => setRows(r.plugins)).catch((e) => setError(codeError(e))), []);
  useEffect(() => {
    void load();
  }, [load]);
  const act = (p: Promise<unknown>) => {
    setBusy(true);
    setError(null);
    return p.then(load).catch((e) => setError(codeError(e))).finally(() => setBusy(false));
  };
  return (
    <div className={s.section}>
      <Body1 className={s.muted}>
        A plugin brings slash commands, agents, skills, hooks and MCP servers together (Claude Code’s plugin layout works). It arrives turned off; read
        what it brings, then turn it on for every Code session. If an update changes its hooks or servers, it is off again until you turn it back on.
      </Body1>
      <ErrorBar error={error} />
      <div className={s.form}>
        <Field label="Git URL or folder" className={s.wide}>
          <Input value={source} onChange={(_, d) => setSource(d.value)} placeholder="https://github.com/owner/plugin  (…#branch)" />
        </Field>
        <Field label="Sub-folder" hint="Only when the repository holds several plugins">
          <Input value={subdir} onChange={(_, d) => setSubdir(d.value)} />
        </Field>
      </div>
      <div className={s.actions}>
        <Button appearance="primary" disabled={!source.trim() || busy}
          onClick={() => act(api.installCodePlugin(source.trim(), subdir.trim() || undefined)).then(() => setSource(''))}>
          {busy ? 'Installing…' : 'Install'}
        </Button>
      </div>
      {rows == null ? (
        <GooSpinner size="small" />
      ) : rows.length ? (
        <div className={s.list}>
          {rows.map((p) => {
            const c = p.contents;
            return (
              <div key={p.name} className={s.row} style={{ alignItems: 'flex-start' }}>
                <Switch checked={p.enabled} disabled={busy} onChange={(_, d) => act(api.setCodePlugin(p.name, { enabled: d.checked }))}
                  aria-label={p.enabled ? 'Turn off' : 'Turn on'} />
                <div className={s.grow}>
                  <span>
                    {p.name}
                    {p.version && <Caption1 className={s.muted} style={{ display: 'inline' }}> {p.version}</Caption1>}
                  </span>
                  {p.description && <Caption1 className={s.muted}>{p.description}</Caption1>}
                  {c && (
                    <Caption1 className={s.muted}>
                      {[
                        c.commands.length && `${c.commands.length} commands`,
                        c.agents.length && `${c.agents.length} agents`,
                        c.skills.length && `${c.skills.length} skills`,
                      ]
                        .filter(Boolean)
                        .join(' · ') || 'No commands, agents or skills'}
                    </Caption1>
                  )}
                  {c?.hooks.map((h, i) => (
                    <Caption1 key={`h${i}`} className={s.mono}>hook {h.event}: {h.command}</Caption1>
                  ))}
                  {c?.servers.map((m) => (
                    <Caption1 key={`m${m.name}`} className={s.mono}>server {m.name}: {m.target}</Caption1>
                  ))}
                </div>
                <Tooltip content="Update" relationship="description">
                  <Button appearance="subtle" size="small" icon={<PnxRefresh16 />} disabled={busy} aria-label={`Update ${p.name}`}
                    onClick={() => act(api.setCodePlugin(p.name, { update: true }))} />
                </Tooltip>
                <ConfirmDelete label={`Remove ${p.name}`} disabled={busy} onConfirm={() => act(api.removeCodePlugin(p.name))} />
              </div>
            );
          })}
        </div>
      ) : (
        <Empty>No plugins installed.</Empty>
      )}
    </div>
  );
}

/* ── Memory ──────────────────────────────────────────────────────────── */

function MemoryTab({ sessionId }: { sessionId: string }) {
  const s = useStyles();
  const [scope, setScope] = useState<'project' | 'user'>('project');
  const [mem, setMem] = useState<CodeMemory | null>(null);
  const [text, setText] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    setMem(null);
    setSaved(false);
    api
      .codeMemory(sessionId, scope)
      .then((m) => {
        setMem(m);
        setText(m.text);
      })
      .catch((e) => setError(codeError(e)));
  }, [sessionId, scope]);
  const save = () =>
    api
      .saveCodeMemory(sessionId, scope, text)
      .then((m) => {
        setMem(m);
        setSaved(true);
      })
      .catch((e) => setError(codeError(e)));
  return (
    <div className={s.section}>
      <RadioGroup layout="horizontal" value={scope} onChange={(_, d) => setScope(d.value as 'project' | 'user')}>
        <Radio value="project" label="This project" />
        <Radio value="user" label="Every project (yours)" />
      </RadioGroup>
      <Body1 className={s.muted}>
        {scope === 'project'
          ? 'The instructions file Primnox reads for this project. “# a line” in the composer adds to it.'
          : 'Your own instructions, read in every project before the project’s own.'}
      </Body1>
      <ErrorBar error={error} />
      {mem == null ? (
        <GooSpinner size="small" />
      ) : (
        <>
          <Caption1 className={s.mono}>{mem.exists ? mem.path : `${mem.path} (new)`}</Caption1>
          <Textarea className={s.editor} value={text} resize="vertical" onChange={(_, d) => {
            setText(d.value);
            setSaved(false);
          }} />
          <div className={s.actions}>
            <Button appearance="primary" disabled={text === mem.text} onClick={save}>
              Save
            </Button>
            {saved && <Caption1 className={s.muted}>Saved. It applies from the next request.</Caption1>}
          </div>
        </>
      )}
    </div>
  );
}

/* ── Session: worktree and cost ──────────────────────────────────────── */

function SessionTab({ sessionId, onClosed }: { sessionId: string; onClosed?: (mainFolder: string) => void }) {
  const s = useStyles();
  const [wt, setWt] = useState<CodeWorktree | null | undefined>(undefined);
  const [usage, setUsage] = useState<CodeUsage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [deleteBranch, setDeleteBranch] = useState(true);
  const load = useCallback(() => {
    api.codeWorktree(sessionId).then((r) => setWt(r.worktree)).catch(() => setWt(null));
    api.codeUsage(sessionId).then(setUsage).catch(() => setUsage(null));
  }, [sessionId]);
  useEffect(() => {
    load();
  }, [load]);
  const n = (v: number) => v.toLocaleString();
  return (
    <div className={s.section}>
      <ErrorBar error={error} />
      {note && (
        <MessageBar intent="success" layout="multiline">
          <MessageBarBody>{note}</MessageBarBody>
        </MessageBar>
      )}
      <Body1 className={s.heading}>Cost so far</Body1>
      {usage ? (
        <div className={s.stats}>
          <div className={s.stat}><span className={s.statValue}>{n(usage.input_tokens)}</span><Caption1>tokens in</Caption1></div>
          <div className={s.stat}><span className={s.statValue}>{n(usage.output_tokens)}</span><Caption1>tokens out</Caption1></div>
          <div className={s.stat}><span className={s.statValue}>{n(usage.requests)}</span><Caption1>requests · {n(usage.model_calls)} model calls · {n(usage.tool_calls)} tools</Caption1></div>
          {Object.keys(usage.models).length > 0 && (
            <Caption1 className={s.muted} style={{ gridColumn: '1 / -1' }}>
              Models: {Object.entries(usage.models).map(([m, c]) => `${m} (${c})`).join(', ')}
            </Caption1>
          )}
        </div>
      ) : (
        <GooSpinner size="small" />
      )}
      <Body1 className={s.heading}>Worktree</Body1>
      {wt === undefined ? (
        <GooSpinner size="small" />
      ) : wt === null ? (
        <Empty>This session works in the folder itself, not a worktree of its own.</Empty>
      ) : (
        <>
          <Body1>
            On <span className={s.mono}>{wt.branch}</span>, {wt.ahead} commit{wt.ahead === 1 ? '' : 's'} ahead of{' '}
            <span className={s.mono}>{wt.main_branch ?? '(no branch)'}</span>
            {wt.behind ? ` and ${wt.behind} behind` : ''}
            {wt.dirty ? ', with uncommitted changes' : ''}.
          </Body1>
          <Caption1 className={s.mono}>Merges into {wt.main_folder}</Caption1>
          <div className={s.actions}>
            <Button appearance="primary" disabled={wt.dirty || !wt.ahead}
              onClick={() =>
                api.mergeCodeWorktree(sessionId).then((r) => {
                  setNote(r.merged ? `Merged into ${r.main_branch}.` : r.output);
                  load();
                }).catch((e) => setError(codeError(e)))
              }>
              Merge into {wt.main_branch ?? 'main folder'}
            </Button>
            <Switch checked={deleteBranch} onChange={(_, d) => setDeleteBranch(d.checked)} label="Delete the branch too" />
            <Button
              appearance="subtle"
              onClick={() =>
                api.removeCodeWorktree(sessionId, deleteBranch).then(() => {
                  setNote('Worktree removed. This session is archived with it.');
                  onClosed?.(wt.main_folder);
                }).catch((e) => setError(codeError(e)))
              }>
              Remove worktree
            </Button>
          </div>
          {wt.dirty && <Caption1 className={s.muted}>Commit the changes first (the Changes panel, or ask Primnox to commit).</Caption1>}
        </>
      )}
    </div>
  );
}

/* ── The dialog ──────────────────────────────────────────────────────── */

export function ProjectSetupDialog({
  sessionId,
  open,
  tab,
  onTab,
  onClose,
  loopPrompt,
  onSessionClosed,
}: {
  sessionId: string;
  open: boolean;
  tab: SetupTab;
  onTab: (t: SetupTab) => void;
  onClose: () => void;
  loopPrompt?: string;
  onSessionClosed?: (mainFolder: string) => void;
}) {
  const s = useStyles();
  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className={mergeClasses('pnx-window', s.surface)}>
        <DialogBody>
          <DeskTitle small hue={1} drawn={2}>Project setup</DeskTitle>
          <DialogContent className={s.body}>
            <TabList size="small" selectedValue={tab} onTabSelect={(_, d) => onTab(d.value as SetupTab)}>
              {TABS.map((t) => (
                <Tab key={t.value} value={t.value}>
                  {t.label}
                </Tab>
              ))}
            </TabList>
            {open && tab === 'rules' && <RulesTab sessionId={sessionId} />}
            {open && tab === 'mcp' && <McpTab sessionId={sessionId} />}
            {open && tab === 'agents' && <AgentsTab sessionId={sessionId} />}
            {open && tab === 'schedules' && <SchedulesTab sessionId={sessionId} initialPrompt={loopPrompt} />}
            {open && tab === 'plugins' && <PluginsTab />}
            {open && tab === 'memory' && <MemoryTab sessionId={sessionId} />}
            {open && tab === 'session' && <SessionTab sessionId={sessionId} onClosed={onSessionClosed} />}
          </DialogContent>
          <DialogActions>
            <Button appearance="primary" onClick={onClose}>
              Done
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}

/* Whether this project has rules, hooks or servers waiting for the person:
   a banner says so when the session opens. */
const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;
/** What a hook is beyond a command that Primnox waits for. */
export const hookKind = (h: CodeHookRow) =>
  `${h.if ? `, if ${h.if}` : ''}${h.type === 'http' ? ' · sent to this address' : h.type === 'prompt' ? ' · answered by the model' : h.async ? ' · runs alongside' : ''}`;
export function waitingText(w: { rules: number; hooks: number; servers: number }): string {
  const parts = [
    w.rules && plural(w.rules, 'allow rule'),
    w.hooks && plural(w.hooks, 'hook'),
    w.servers && plural(w.servers, 'MCP server'),
  ].filter(Boolean) as string[];
  return parts.length > 1 ? `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}` : parts[0] ?? '';
}
export function useWaitingApproval(sessionId: string) {
  const [waiting, setWaiting] = useState<{ rules: number; hooks: number; servers: number }>({ rules: 0, hooks: 0, servers: 0 });
  const refresh = useCallback(() => {
    Promise.all([api.codeHooks(sessionId).catch(() => null), api.codeMcp(sessionId).catch(() => null)]).then(([h, m]) =>
      setWaiting({
        rules: h?.waiting ? h.waiting.allow.length : 0,
        hooks: h?.waiting ? h.waiting.hooks.length : 0,
        servers: m?.waiting ? m.waiting.length : 0,
      }),
    );
  }, [sessionId]);
  useEffect(() => {
    refresh();
  }, [refresh]);
  return { ...waiting, refresh };
}
