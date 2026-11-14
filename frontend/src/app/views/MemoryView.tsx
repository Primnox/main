import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Badge,
  Body1,
  Button,
  Caption1,
  Card,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Dropdown,
  MessageBar,
  MessageBarBody,
  Option,
  SearchBox,
  Spinner,
  Tab,
  TabList,
  Text,
  Textarea,
  Title2,
  Tooltip,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { AddRegular, CheckmarkRegular, DeleteRegular, DismissRegular, EditRegular } from '@fluentui/react-icons';
import { api, type MemoryList, type MemoryRow } from '../../lib/crs';
import { FactList } from '../knowledge/FactList';
import { motion } from 'motion/react';
import { swap } from '../motionKit';
import { KnowledgeGraph } from '../knowledge/KnowledgeGraph';

type MemoryTab = 'memories' | 'observed' | 'graph';

const useStyles = makeStyles({
  root: { padding: tokens.spacingHorizontalXXL, overflowY: 'auto', height: '100%', maxWidth: '880px' },
  header: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalM },
  headerSpacer: { flex: 1 },
  intro: {
    color: tokens.colorNeutralForeground3,
    display: 'block',
    marginTop: tokens.spacingVerticalXS,
    marginBottom: tokens.spacingVerticalL,
  },
  add: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalM,
    marginBottom: tokens.spacingVerticalL,
  },
  addRow: { display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'center' },
  tabs: { marginBottom: tokens.spacingVerticalL },
  superseded: { textDecorationLine: 'line-through', color: tokens.colorNeutralForeground3 },
  memoryCard: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: tokens.spacingHorizontalM,
    padding: tokens.spacingHorizontalM,
    marginBottom: tokens.spacingVerticalS,
  },
  memoryBody: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  meta: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
  actions: { display: 'flex', gap: tokens.spacingHorizontalXXS, flex: 'none' },
  message: { marginBottom: tokens.spacingVerticalM },
  empty: { color: tokens.colorNeutralForeground3, padding: tokens.spacingVerticalXL, textAlign: 'center' },
});

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

const PROVENANCE_LABEL: Record<string, string> = {
  explicit: 'You told it',
  inferred_chat: 'Learned in conversation',
  imported: 'Imported',
  learned_in_study: 'Learned in a lesson',
};

/* What Primnox permanently remembers about you, from /memories.
 *
 * Forgetting is a soft delete on the server — the row keeps a deleted_at so
 * that a later import cannot resurrect something you chose to forget — which
 * is why the header counts forgotten memories separately rather than showing
 * them.
 *
 * "Forget all" under an active search forgets only what the search shows.
 * DELETE /memories takes no filter, so a filtered wipe goes row by row:
 * confirming a wipe while looking at a search for one thing must not clear
 * everything else.
 */
export function MemoryView() {
  const styles = useStyles();
  const [data, setData] = useState<MemoryList | null>(null);
  const [query, setQuery] = useState('');
  const [draft, setDraft] = useState('');
  const [category, setCategory] = useState('personal');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ intent: 'success' | 'info' | 'error'; text: string } | null>(null);
  const [editId, setEditId] = useState<string | null>(null);
  const [editText, setEditText] = useState('');
  const [confirmWipe, setConfirmWipe] = useState(false);
  const [tab, setTab] = useState<MemoryTab>('memories');
  const queryRef = useRef(query);
  queryRef.current = query;

  const load = useCallback(async (q: string) => {
    try {
      const d = await api.memories(q);
      // A slow response for an older keystroke must not overwrite a newer one.
      if (q === queryRef.current) setData(d);
    } catch (e) {
      setData({ memories: [], stats: { total: 0, forgotten: 0, by_category: {} }, categories: [] });
      setNote({ intent: 'error', text: e instanceof Error ? e.message : 'Could not read memory.' });
    }
  }, []);

  useEffect(() => {
    const handle = setTimeout(() => load(query), query ? 200 : 0);
    return () => clearTimeout(handle);
  }, [query, load]);

  const run = async (work: () => Promise<void>) => {
    setBusy(true);
    setNote(null);
    try {
      await work();
    } catch (e) {
      setNote({ intent: 'error', text: e instanceof Error ? e.message : 'That did not work.' });
    } finally {
      setBusy(false);
      await load(queryRef.current);
    }
  };

  const add = () =>
    run(async () => {
      const text = draft.trim();
      if (!text) return;
      const res = await api.createMemory(text, category);
      setDraft('');
      // Saying so matters: a silent no-op on a near-duplicate looks like the
      // save failed, and the user writes it again.
      setNote(res?.stored === false ? { intent: 'info', text: 'Already known — nothing added.' } : { intent: 'success', text: 'Remembered.' });
    });

  const saveEdit = (id: string) =>
    run(async () => {
      const text = editText.trim();
      if (!text) return;
      await api.editMemory(id, text);
      setEditId(null);
      setEditText('');
    });

  const forget = (id: string) => run(async () => void (await api.forgetMemory(id)));

  const wipe = () =>
    run(async () => {
      setConfirmWipe(false);
      const shown = data?.memories ?? [];
      if (query.trim()) {
        for (const m of shown) await api.forgetMemory(m.id);
        setNote({ intent: 'success', text: `Forgot ${shown.length} matching ${shown.length === 1 ? 'memory' : 'memories'}.` });
      } else {
        const res = await api.forgetAllMemories();
        setNote({ intent: 'success', text: `Forgot ${res.forgotten ?? 'every'} ${res.forgotten === 1 ? 'memory' : 'memories'}.` });
      }
    });

  const categories = data?.categories?.length ? data.categories : ['personal'];
  const memories: MemoryRow[] = data?.memories ?? [];

  return (
    <div className={styles.root}>
      <div className={styles.header}>
        <Title2>Memory</Title2>
        {data && (
          <Caption1 className={styles.meta}>
            {data.stats.total} kept{data.stats.forgotten ? ` · ${data.stats.forgotten} forgotten` : ''}
          </Caption1>
        )}
        <div className={styles.headerSpacer} />
        {tab === 'memories' && (
          <>
            <SearchBox placeholder="Search memories…" value={query} onChange={(_, d) => setQuery(d.value)} />
            <Button appearance="subtle" icon={<DeleteRegular />} disabled={busy || memories.length === 0} onClick={() => setConfirmWipe(true)}>
              {query.trim() ? 'Forget these' : 'Forget all'}
            </Button>
          </>
        )}
      </div>
      <Body1 className={styles.intro}>
        {tab === 'memories'
          ? "What Primnox remembers about you across conversations. Edit anything that's wrong; forget anything you'd rather it didn't keep."
          : tab === 'observed'
            ? "Recorded from files, tools and repositories rather than from you — each with where it came from, so a guess isn't mistaken for something seen."
            : 'How what Primnox knows connects: memories, decisions, documents, and any folders you have indexed.'}
      </Body1>

      <TabList selectedValue={tab} onTabSelect={(_, d) => setTab(d.value as MemoryTab)} className={styles.tabs}>
        <Tab value="memories">Memories</Tab>
        <Tab value="observed">Observed</Tab>
        <Tab value="graph">Knowledge graph</Tab>
      </TabList>

      {/* Each tab's page cross-fades in rather than swapping at once. */}
      <motion.div key={tab} {...swap}>
      {tab === 'observed' && <FactList />}
      {tab === 'graph' && <KnowledgeGraph />}

      {tab === 'memories' && (
      <>
      <Card className={styles.add}>
        <Textarea
          placeholder="Tell Primnox something to remember…"
          value={draft}
          onChange={(_, d) => setDraft(d.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              add();
            }
          }}
          resize="vertical"
        />
        <div className={styles.addRow}>
          <Dropdown
            aria-label="Category"
            value={category}
            selectedOptions={[category]}
            onOptionSelect={(_, d) => d.optionValue && setCategory(d.optionValue)}
          >
            {categories.map((c) => (
              <Option key={c} value={c}>
                {c}
              </Option>
            ))}
          </Dropdown>
          <div className={styles.headerSpacer} />
          <Button appearance="primary" icon={<AddRegular />} disabled={busy || !draft.trim()} onClick={add}>
            Remember
          </Button>
        </div>
      </Card>

      {note && (
        <MessageBar intent={note.intent} layout="multiline" className={styles.message}>
          <MessageBarBody>{note.text}</MessageBarBody>
        </MessageBar>
      )}

      {data === null ? (
        <div className={styles.empty}>
          <Spinner size="small" label="Reading memory…" />
        </div>
      ) : memories.length === 0 ? (
        <div className={styles.empty}>{query.trim() ? `Nothing remembered matches "${query}".` : 'Nothing remembered yet.'}</div>
      ) : (
        memories.map((m) => (
          <Card key={m.id} className={styles.memoryCard}>
            <div className={styles.memoryBody}>
              {editId === m.id ? (
                <Textarea
                  value={editText}
                  onChange={(_, d) => setEditText(d.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      saveEdit(m.id);
                    }
                    if (e.key === 'Escape') setEditId(null);
                  }}
                  autoFocus
                  resize="vertical"
                />
              ) : (
                <Text className={m.superseded_by ? styles.superseded : undefined}>{m.text}</Text>
              )}
              <div className={styles.meta}>
                <Badge appearance="tint" color="brand" size="small">
                  {m.category}
                </Badge>
                {/* A memory a later, similar one replaced stays findable and
                    forgettable but is no longer what Primnox believes. Shown
                    identically to a live one, two contradictory memories read
                    as Primnox believing both. */}
                {m.superseded_by && (
                  <Tooltip
                    content={`Replaced by a more recent memory${memories.find((r) => r.id === m.superseded_by) ? `: "${memories.find((r) => r.id === m.superseded_by)!.text}"` : ''}. Kept here, not shown to Primnox.`}
                    relationship="description"
                  >
                    <Badge appearance="outline" size="small">
                      superseded
                    </Badge>
                  </Tooltip>
                )}
                <Caption1>
                  {PROVENANCE_LABEL[m.provenance] ?? m.provenance} · {dateFormat.format(new Date(m.updated_at ?? m.created_at))}
                </Caption1>
              </div>
            </div>
            <div className={styles.actions}>
              {editId === m.id ? (
                <>
                  <Tooltip content="Save" relationship="label">
                    <Button appearance="subtle" size="small" icon={<CheckmarkRegular />} disabled={busy} onClick={() => saveEdit(m.id)} />
                  </Tooltip>
                  <Tooltip content="Cancel" relationship="label">
                    <Button appearance="subtle" size="small" icon={<DismissRegular />} onClick={() => setEditId(null)} />
                  </Tooltip>
                </>
              ) : (
                <>
                  <Tooltip content="Edit" relationship="label">
                    <Button
                      appearance="subtle"
                      size="small"
                      icon={<EditRegular />}
                      onClick={() => {
                        setEditId(m.id);
                        setEditText(m.text);
                      }}
                    />
                  </Tooltip>
                  <Tooltip content="Forget" relationship="label">
                    <Button appearance="subtle" size="small" icon={<DeleteRegular />} disabled={busy} onClick={() => forget(m.id)} />
                  </Tooltip>
                </>
              )}
            </div>
          </Card>
        ))
      )}
      </>
      )}
      </motion.div>

      <Dialog open={confirmWipe} onOpenChange={(_, d) => setConfirmWipe(d.open)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>{query.trim() ? `Forget ${memories.length} matching?` : 'Forget everything?'}</DialogTitle>
            <DialogContent>
              {query.trim()
                ? `Only the ${memories.length} ${memories.length === 1 ? 'memory' : 'memories'} matching "${query}" will be forgotten.`
                : 'Primnox will no longer remember anything about you from past conversations.'}
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setConfirmWipe(false)}>
                Keep
              </Button>
              <Button appearance="primary" onClick={wipe}>
                Forget
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </div>
  );
}
