import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Button,
  Caption1,
  Dropdown,
  Input,
  MessageBar,
  MessageBarBody,
  Option,
  OptionGroup,
  ToggleButton,
  Tooltip,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxFolderAdd, PnxRefresh } from '@primnox/ui';
import { EmptyState } from '../PageChrome';
import { api, type KnowledgeScope } from '../../lib/crs';
import { isComposing } from '../../lib/keys';

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalM, height: '100%', minHeight: '520px' },
  bar: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  picker: { minWidth: '280px' },
  push: { marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  frame: {
    flex: 1,
    minHeight: '480px',
    width: '100%',
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground1,
  },
  empty: {
    flex: 1,
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    gap: tokens.spacingVerticalS,
    textAlign: 'center',
    color: tokens.colorNeutralForeground3,
    padding: tokens.spacingHorizontalXXL,
  },
});

const plural = (word: string) => (/[^aeiou]y$/.test(word) ? `${word.slice(0, -1)}ies` : `${word}s`);

const GROUPS: [NonNullable<KnowledgeScope['kind']>, string][] = [
  ['facts', 'About you'],
  ['conversation', 'Conversations'],
  ['corpus', 'Indexed folders'],
];

/* The knowledge graph, drawn by Graphify's own viewer.
 *
 * The backend serves the viewer as a complete page and this frames it:
 * rebuilding community colouring and layout in React would land behind the
 * upstream it copies. Scopes are grouped because they are different kinds of
 * thing — an indexed repository is a view of a codebase, not something
 * Primnox knows about you, and a flat list implied they were comparable.
 *
 * Only a scope that exists is framed. A conversation with nothing established
 * has no scope row, and framing it anyway shows the backend's 404 body, which
 * reads as the feature being broken rather than as nothing to show yet.
 */
export function KnowledgeGraph({ initialScope, compact = false }: { initialScope?: string; compact?: boolean }) {
  const styles = useStyles();
  const [scopes, setScopes] = useState<KnowledgeScope[] | null>(null);
  const [scope, setScope] = useState<string | null>(initialScope ?? null);
  const [all, setAll] = useState(false);
  const [target, setTarget] = useState('');
  const [indexing, setIndexing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<number | null>(null);

  const load = useCallback(async () => {
    try {
      const d = await api.knowledgeScopes();
      const rows = d.scopes ?? [];
      setScopes(rows);
      setScope((s) => s ?? rows[0]?.scope ?? null);
      return rows;
    } catch {
      setScopes([]);
      return [];
    }
  }, []);

  useEffect(() => {
    load();
    return () => {
      if (pollRef.current) window.clearInterval(pollRef.current);
    };
  }, [load]);

  /* Indexing is a background job, so the scope appears when it finishes, not
     when the request returns. Poll until the new scope shows up, then stop. */
  const index = async () => {
    const path = target.trim();
    if (!path) return;
    setIndexing(true);
    setError(null);
    try {
      const { scope: newScope } = await api.indexFolder(path);
      const started = Date.now();
      pollRef.current = window.setInterval(async () => {
        const rows = await load();
        const done = rows.some((r) => r.scope === newScope);
        if (done || Date.now() - started > 120_000) {
          if (pollRef.current) window.clearInterval(pollRef.current);
          pollRef.current = null;
          setIndexing(false);
          if (done) {
            setScope(newScope);
            setTarget('');
          } else {
            setError('Indexing is still running. It will appear in the list when it finishes.');
          }
        }
      }, 2500);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Indexing failed.');
      setIndexing(false);
    }
  };

  const current = scopes?.find((s) => s.scope === scope);
  const shown = current?.scope;
  const [view, setView] = useState<string | null>(null);
  useEffect(() => {
    if (!shown) return undefined;
    let live = true;
    setView(null);
    api.knowledgeView(shown, all).then(
      (html) => live && setView(html),
      (e) => {
        if (!live) return;
        setView('');
        setError(e instanceof Error ? e.message : 'The graph couldn’t be drawn. Press Refresh to try again.');
      },
    );
    return () => {
      live = false;
    };
    // `scopes` too, so Refresh draws it again.
  }, [shown, all, scopes]);
  const labelOf = (s: KnowledgeScope) => `${s.label ?? s.scope} · ${s.nodes} node${s.nodes === 1 ? "" : "s"}`;

  return (
    <div className={styles.root}>
      <div className={styles.bar}>
        {!compact && (
          <Dropdown
            className={styles.picker}
            aria-label="Scope"
            placeholder={scopes?.length === 0 ? 'Nothing yet' : 'Choose a scope'}
            value={current ? labelOf(current) : ''}
            selectedOptions={scope ? [scope] : []}
            onOptionSelect={(_, d) => d.optionValue && setScope(d.optionValue)}
          >
            {GROUPS.map(([kind, heading]) => {
              const rows = (scopes ?? []).filter((s) => (s.kind ?? 'corpus') === kind);
              if (rows.length === 0) return null;
              return (
                <OptionGroup key={kind} label={heading}>
                  {rows.map((s) => (
                    <Option key={s.scope} value={s.scope} text={labelOf(s)}>
                      {labelOf(s)}
                    </Option>
                  ))}
                </OptionGroup>
              );
            })}
          </Dropdown>
        )}
        <Tooltip content="Every node instead of the community overview" relationship="description">
          <ToggleButton size="small" checked={all} onClick={() => setAll((a) => !a)}>
            {all ? 'All nodes' : 'Overview'}
          </ToggleButton>
        </Tooltip>
        {current?.by_kind && (
          <Caption1>
            {Object.entries(current.by_kind)
              .map(([k, n]) => `${n} ${n === 1 ? k : plural(k)}`)
              .join(' · ')}
          </Caption1>
        )}
        <div className={styles.push}>
          {!compact && (
            <>
              <Input
                size="small"
                placeholder="Folder to index, e.g. C:\notes"
                value={target}
                onChange={(_, d) => setTarget(d.value)}
                onKeyDown={(e) => e.key === 'Enter' && !isComposing(e) && index()}
                aria-label="Folder to index"
              />
              <Button size="small" icon={indexing ? <GooSpinner size="extra-tiny" /> : <PnxFolderAdd />} disabled={indexing || !target.trim()} onClick={index}>
                Index
              </Button>
            </>
          )}
          <Tooltip content="Refresh" relationship="label">
            <Button size="small" appearance="subtle" icon={<PnxRefresh />} onClick={load} />
          </Tooltip>
        </div>
      </div>

      {error && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {!compact && (
        <Caption1>
          Indexing reads a folder of code or documents locally, with no model calls, so Primnox can answer questions about it.
        </Caption1>
      )}

      {scopes === null ? (
        <GooSpinner size="small" />
      ) : current ? (
        view === null ? (
          <GooSpinner size="small" />
        ) : (
          // The sandbox the backend's own headers give this page: srcDoc arrives without them.
          <iframe key={`${current.scope}-${all}`} srcDoc={view} sandbox="allow-scripts allow-popups allow-downloads" title="Knowledge graph" className={styles.frame} />
        )
      ) : (
        <div className={styles.empty}>
          <EmptyState scene="graph" title="Nothing to draw yet">
            {initialScope?.startsWith('conv:')
              ? 'This conversation has not established anything yet. Entities, files and decisions appear here as you discuss them.'
              : 'Memories you keep, decisions made in chats and documents you share appear here as they accumulate.'}
          </EmptyState>
        </div>
      )}
    </div>
  );
}
