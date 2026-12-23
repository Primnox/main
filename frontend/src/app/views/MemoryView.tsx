import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Badge,
  Button,
  Caption1,
  Card,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  Switch,
  SearchBox,
  Tab,
  TabList,
  Text,
  Textarea,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { PnxDelete, PnxDownload, PnxMore, PnxUndo, SkeletonRows } from '@primnox/ui';
import { toYou } from '../memoryWords';
import { memoriesAsMarkdown } from '../../lib/exportChat';
import { saveArtifact } from '../artifactMeta';
import { api, type MemoryList, type MemoryRow, type OrganisedAction, errorText } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { EmptyState, Page, PageHeader } from '../PageChrome';
import { FactList } from '../knowledge/FactList';
import { KnowledgeGraph } from '../knowledge/KnowledgeGraph';
import { isComposing } from '../../lib/keys';

type MemoryTab = 'memories' | 'observed' | 'graph';

const useStyles = makeStyles({
  choices: {
    display: 'flex',
    flexDirection: 'column',
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalXL}`,
    marginTop: tokens.spacingVerticalXXL,
    marginBottom: tokens.spacingVerticalL,
    borderRadius: tokens.borderRadiusXLarge,
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    backgroundColor: tokens.colorNeutralBackground1,
    backgroundImage: 'var(--pnx-glass)',
    boxShadow: 'var(--pnx-lit)',
  },
  /* The words on the left, the switch across from them: side by side they wrapped two and one. */
  choice: {
    justifyContent: 'space-between',
    marginRight: '-8px',
    '& .fui-Switch__label': { paddingLeft: 0 },
  },
  add: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: '8px 8px 8px 12px',
    marginBottom: tokens.spacingVerticalL,
    borderRadius: '24px',
    backgroundColor: 'var(--pnx-desk)',
    ':focus-within': { boxShadow: 'inset 0 0 0 2px var(--pnx-desk-up)' },
  },
  addBox: { flex: 1, minWidth: 0, '& textarea': { fontSize: '16px', lineHeight: '22px', minHeight: '22px', padding: '9px 8px' } },
  tabs: { marginBottom: tokens.spacingVerticalL },
  superseded: { textDecorationLine: 'line-through', color: tokens.colorNeutralForeground3 },
  /* One line about you and what you can do with it. Each was a card 110px high with a pencil and a bin. */
  memoryCard: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: '8px 16px',
    padding: '14px 12px 14px 20px',
    marginBottom: tokens.spacingVerticalS,
    borderRadius: '16px',
    backgroundColor: 'var(--pnx-desk)',
  },
  memoryBody: { flex: '1 1 260px', minWidth: 0, display: 'flex', flexDirection: 'column', gap: '2px' },
  memoryText: { fontSize: '18px', lineHeight: '25px', fontWeight: tokens.fontWeightSemibold, letterSpacing: '-0.01em', overflowWrap: 'anywhere' },
  meta: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
  actions: { display: 'flex', gap: '6px', flex: 'none' },
  message: { marginBottom: tokens.spacingVerticalM },
  organised: {
    display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS,
    padding: tokens.spacingHorizontalM, marginBottom: tokens.spacingVerticalL,
  },
  organisedHead: { display: 'flex', alignItems: 'baseline', gap: tokens.spacingHorizontalS },
  organisedRow: {
    display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS,
    minHeight: '32px',
  },
  organisedText: { flex: 1, minWidth: 0 },
  organisedUndone: { color: tokens.colorNeutralForeground3, textDecorationLine: 'line-through' },
  muted: { color: tokens.colorNeutralForeground3 },
  loading: { padding: tokens.spacingVerticalXL, display: 'flex', justifyContent: 'center' },
});

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

const PROVENANCE_LABEL: Record<string, string> = {
  explicit: 'You told me',
  inferred_chat: 'From a chat',
  imported: 'Brought in from elsewhere',
  learned_in_study: 'From a lesson',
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
/** A category as a label: the backend's keys are lower-case words
 *  ("personal", "work", "project", "session"). */
export const categoryLabel = (c: string) => (c ? c.charAt(0).toUpperCase() + c.slice(1).replace(/_/g, ' ') : c);

export function MemoryView() {
  const styles = useStyles();
  const [data, setData] = useState<MemoryList | null>(null);
  /* What the memory organiser changed lately, so a wrong filing or replacement
     can be seen and undone. Empty when nothing changed or the route fails. */
  const [organised, setOrganised] = useState<OrganisedAction[]>([]);
  const [showAllOrganised, setShowAllOrganised] = useState(false);
  const [query, setQuery] = useState('');
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ intent: 'success' | 'info' | 'error'; text: string; undo?: string } | null>(null);
  const [unread, setUnread] = useState<string | null>(null);
  const [editId, setEditId] = useState<string | null>(null);
  const [editText, setEditText] = useState('');
  const [confirmWipe, setConfirmWipe] = useState(false);
  const [tab, setTab] = useState<MemoryTab>('memories');
  // Paused: what is remembered is kept, but not used and not added to.
  const [paused, setPaused] = useState(false);
  // Health, religion, politics and the like are not saved unless this is on.
  const [sensitive, setSensitive] = useState(false);
  // Whether Primnox may look through earlier chats when you refer back to them.
  const [searchChats, setSearchChats] = useState(true);
  useEffect(() => {
    api
      .tunables()
      .then((d) => {
        const on = (key: string) => Number(d.tunables.find((t) => t.key === key)?.value ?? 0) === 1;
        setPaused(on('memory.paused'));
        setSensitive(on('memory.sensitive'));
        const found = d.tunables.find((t) => t.key === 'chats.search_past');
        setSearchChats(found ? Number(found.value) === 1 : true);
      })
      .catch(() => undefined);
  }, []);
  const queryRef = useRef(query);
  queryRef.current = query;

  const load = useCallback(async (q: string) => {
    try {
      const d = await api.memories(q);
      // A slow response for an older keystroke must not overwrite a newer one.
      if (q === queryRef.current) setData(d);
      setUnread(null);
      if (!q) api.organisedMemory().then((r) => setOrganised(r.actions ?? []), () => setOrganised([]));
    } catch (e) {
      // Not an empty list: "0 kept" and "Nothing remembered yet" read as if it had all been lost.
      setUnread(errorText(e));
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
      setNote({ intent: 'error', text: errorText(e, 'That did not work.') });
    } finally {
      setBusy(false);
      await load(queryRef.current);
    }
  };

  const add = () =>
    run(async () => {
      const text = draft.trim();
      if (!text) return;
      const res = await api.createMemory(text);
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

  // One press, so one press back: it used to be gone with a tap on a small bin.
  const forget = (id: string) =>
    run(async () => {
      await api.forgetMemory(id);
      setNote({ intent: 'info', text: 'Forgotten.', undo: id });
    });
  const undoForget = (id: string) =>
    run(async () => {
      await api.restoreMemory(id);
      setNote({ intent: 'success', text: 'It is remembered again.' });
    });
  const putBack = (id: string) =>
    run(async () => {
      await api.restoreMemory(id);
      setNote({ intent: 'success', text: 'Put back. Primnox uses this memory again.' });
    });
  const undoOrganised = (id: number) =>
    run(async () => {
      await api.undoOrganised(id);
      setNote({ intent: 'success', text: 'Undone.' });
    });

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

  const memories: MemoryRow[] = data?.memories ?? [];

  return (
    <Page width={tab === 'graph' ? 'wide' : 'narrow'}>
      <PageHeader
        title="Memory"
        meta={
          data
            ? `${data.stats.total} kept${data.stats.forgotten ? ` · ${data.stats.forgotten} forgotten` : ''}`
            : undefined
        }
        actions={
          tab === 'memories' && (
            <>
              <SearchBox input={{ 'aria-label': 'Search memories' }} placeholder="Search memories…" value={query} onChange={(_, d) => setQuery(d.value)} />
              {/* Hidden rather than greyed out while there is nothing to
                  forget: a disabled destructive button is just noise. */}
              {memories.length > 0 && (
                <Menu positioning="below-end">
                  <MenuTrigger disableButtonEnhancement>
                    <Tooltip content="More" relationship="label">
                      <Button appearance="subtle" icon={<PnxMore />} />
                    </Tooltip>
                  </MenuTrigger>
                  <MenuPopover>
                    <MenuList>
                      <MenuItem icon={<PnxDownload />} onClick={() => saveArtifact('Primnox memory', 'markdown', null, memoriesAsMarkdown(memories))}>
                        {query.trim() ? 'Export these' : 'Export'}
                      </MenuItem>
                      <MenuItem icon={<PnxDelete />} disabled={busy} onClick={() => setConfirmWipe(true)}>
                        {query.trim() ? 'Forget these' : 'Forget all'}
                      </MenuItem>
                    </MenuList>
                  </MenuPopover>
                </Menu>
              )}
            </>
          )
        }
        description={
          tab === 'memories'
            ? 'What Primnox remembers about you. Change what is wrong, and forget what you like.'
            : tab === 'observed'
              ? "Recorded from files, tools and repositories rather than from you — each with where it came from, so a guess isn't mistaken for something seen."
              : 'How what Primnox knows connects: memories, decisions, documents, and any folders you have indexed.'
        }
      />

      {paused && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>
            Memory is paused. What is remembered is kept, but it is not used in replies and nothing new is added until you turn this off.
          </MessageBarBody>
        </MessageBar>
      )}

      <TabList selectedValue={tab} onTabSelect={(_, d) => setTab(d.value as MemoryTab)} className={styles.tabs}>
        <Tab value="memories">About you</Tab>
        <Tab value="observed">Seen in your files</Tab>
        <Tab value="graph">How it connects</Tab>
      </TabList>

      {tab === 'observed' && <FactList />}
      {tab === 'graph' && <KnowledgeGraph />}

      {tab === 'memories' && (
      <>
      <div className={mergeClasses('pnx-remember', styles.add)}>
        <Textarea
          className={styles.addBox}
          aria-label="Something to remember"
          placeholder="Tell me something to remember"
          rows={1}
          value={draft}
          onChange={(_, d) => setDraft(d.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !isComposing(e) && !e.shiftKey) {
              e.preventDefault();
              add();
            }
          }}
          resize="none"
        />
        <Button className="pnx-jelly pnx-drop" appearance="primary" disabled={busy || !draft.trim()} onClick={add}>
          Remember
        </Button>
      </div>

      {note && (
        <MessageBar intent={note.intent} layout={note.undo ? 'singleline' : 'multiline'} className={styles.message}>
          <MessageBarBody>{note.text}</MessageBarBody>
          {note.undo && (
            <MessageBarActions>
              <Button size="small" onClick={() => undoForget(note.undo!)}>Undo</Button>
            </MessageBarActions>
          )}
        </MessageBar>
      )}

      {!query.trim() && organised.length > 0 && (
        <Card className={styles.organised} aria-labelledby="pnx-organised-title">
          <div className={styles.organisedHead}>
            <Text id="pnx-organised-title" weight="semibold">Recently organised</Text>
            <Caption1 className={styles.muted}>What Primnox filed or replaced in the last 7 days. Undo anything that looks wrong.</Caption1>
          </div>
          {(showAllOrganised ? organised : organised.slice(0, 5)).map((a) => (
            <div key={a.id} className={styles.organisedRow}>
              <Text className={a.undone ? mergeClasses(styles.organisedText, styles.organisedUndone) : styles.organisedText}>{a.text}</Text>
              <Caption1 className={styles.muted}>{dateFormat.format(new Date(a.at))}</Caption1>
              {a.undone ? (
                <Caption1 className={styles.muted}>Undone</Caption1>
              ) : a.can_undo ? (
                <Button size="small" appearance="subtle" icon={<PnxUndo />} disabled={busy} onClick={() => undoOrganised(a.id)}>
                  Undo
                </Button>
              ) : null}
            </div>
          ))}
          {organised.length > 5 && (
            <Button size="small" appearance="transparent" onClick={() => setShowAllOrganised((v) => !v)}>
              {showAllOrganised ? 'Show fewer' : `Show all ${organised.length}`}
            </Button>
          )}
        </Card>
      )}

      {unread && <CouldntLoad what="what Primnox remembers" error={unread} retry={() => void load(query)} />}
      {data === null ? unread ? null : (
        <div className={styles.loading}>
          <SkeletonRows rows={3} flat label="Reading memory…" />
        </div>
      ) : memories.length === 0 ? (
        query.trim() ? (
          <EmptyState scene="nothing" compact title="Nothing matches">{`Nothing remembered matches "${query.trim()}".`}</EmptyState>
        ) : (
          <EmptyState scene="memory" title="Nothing remembered yet">
            Tell Primnox something above, or just chat. What it learns about you shows up here, and you can edit or forget any of it.
          </EmptyState>
        )
      ) : (
        <div className="pnx-stagger">
        {memories.map((m) => (
          <article key={m.id} className={styles.memoryCard}>
            <div className={styles.memoryBody}>
              {editId === m.id ? (
                <Textarea
                  value={editText}
                  onChange={(_, d) => setEditText(d.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !isComposing(e) && !e.shiftKey) {
                      e.preventDefault();
                      saveEdit(m.id);
                    }
                    if (e.key === 'Escape') setEditId(null);
                  }}
                  autoFocus
                  resize="vertical"
                />
              ) : (
                <span className={mergeClasses(styles.memoryText, !!m.superseded_by && styles.superseded)}>{toYou(m.text)}</span>
              )}
              <div className={styles.meta}>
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
                      Replaced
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
                  <Button appearance="primary" disabled={busy} onClick={() => saveEdit(m.id)}>Save</Button>
                  <Button onClick={() => setEditId(null)}>Cancel</Button>
                </>
              ) : (
                <>
                  {m.superseded_by && (
                    <Button disabled={busy} onClick={() => putBack(m.id)}>Use it again</Button>
                  )}
                  <Button
                    aria-label={`Change: ${toYou(m.text)}`}
                    onClick={() => {
                      setEditId(m.id);
                      setEditText(m.text);
                    }}
                  >
                    Change
                  </Button>
                  <Button aria-label={`Forget: ${toYou(m.text)}`} disabled={busy} onClick={() => forget(m.id)}>Forget</Button>
                </>
              )}
            </div>
          </article>
        ))}
        </div>
      )}
        <div className={styles.choices} role="group" aria-label="How memory works">
          <Switch
            labelPosition="before"
            className={styles.choice}
            checked={paused}
            label="Pause: keep what is here, use none of it, add nothing"
            onChange={(_, d) => {
              const next = d.checked;
              setPaused(next);
              api.setTunables({ 'memory.paused': next ? 1 : 0 }).catch((e) => {
                setPaused(!next);
                setNote({ intent: 'error', text: errorText(e, 'Could not change that.') });
              });
            }}
          />
          <Switch
            labelPosition="before"
            className={styles.choice}
            checked={searchChats}
            label="Look things up in earlier chats"
            onChange={(_, d) => {
              const next = d.checked;
              setSearchChats(next);
              api.setTunables({ 'chats.search_past': next ? 1 : 0 }).catch((e) => {
                setSearchChats(!next);
                setNote({ intent: 'error', text: errorText(e, 'Could not change that.') });
              });
            }}
          />
          <Switch
            labelPosition="before"
            className={styles.choice}
            checked={sensitive}
            label="Also remember sensitive things (health, religion, politics)"
            onChange={(_, d) => {
              const next = d.checked;
              setSensitive(next);
              api.setTunables({ 'memory.sensitive': next ? 1 : 0 }).catch((e) => {
                setSensitive(!next);
                setNote({ intent: 'error', text: errorText(e, 'Could not change that.') });
              });
            }}
          />
        </div>
      </>
      )}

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
    </Page>
  );
}
