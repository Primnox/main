import { useCallback, useEffect, useRef, useState } from 'react';
import {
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
import { memoriesAsMarkdown } from '../../lib/exportChat';
import { saveArtifact } from '../artifactMeta';
import { api, type MemoryList, type MemoryRow as Row, type OrganisedAction, errorText } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { EmptyState, Page, PageHeader } from '../PageChrome';
import { KnowledgeGraph } from '../knowledge/KnowledgeGraph';
import { Forgotten } from './Forgotten';
import { KnowsYou } from './KnowsYou';
import { isComposing } from '../../lib/keys';
import { IS_WEB } from '../../lib/platform';
import { useDressed } from '../liquid/Painted';
import { Circles } from '../memory/Circles';
import { MemoryRow, type RowDeeds } from '../memory/MemoryRow';
import { categoryLabel, dateFormat } from '../memory/words';

/* Circles or the list, in Poured and Liquid; kept on this computer. */
const AS = 'primnox.memoryAs';
const readAs = (): 'circles' | 'list' => { try { return localStorage.getItem(AS) === 'list' ? 'list' : 'circles'; } catch { return 'circles'; } };

type MemoryTab = 'memories' | 'graph';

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
  // The third ran off the side of a phone.
  tabs: { marginBottom: tokens.spacingVerticalL, maxWidth: '100%', overflowX: 'auto', scrollbarWidth: 'none' },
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

/* What Primnox permanently remembers about you, from /memories.
 *
 * Forgetting is a soft delete on the server for a month, then the row is erased
 * (memory/erasing.py). The header counts those separately, and the card at the
 * foot (Forgotten.tsx) puts them back or erases them at once.
 *
 * "Forget all" under an active search forgets only what the search shows.
 * DELETE /memories takes no filter, so a filtered wipe goes row by row:
 * confirming a wipe while looking at a search for one thing must not clear
 * everything else.
 */
export { categoryLabel };

export function MemoryView() {
  const styles = useStyles();
  const [data, setData] = useState<MemoryList | null>(null);
  // What `data` was searched for: the circles stay until the first matches are here.
  const [dataFor, setDataFor] = useState('');
  const [as, setAs] = useState(readAs);
  const dressed = useDressed();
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
  const [wiped, setWiped] = useState(0);
  const [tab, setTab] = useState<MemoryTab>('memories');
  // Paused: what is remembered is kept, but not used and not added to.
  const [paused, setPaused] = useState(false);
  // Health, religion, politics and the like are not saved unless this is on.
  const [sensitive, setSensitive] = useState(false);
  // Whether what you mention in passing is kept, or only what you ask for (backend memory/lasting.py).
  const [notices, setNotices] = useState(true);
  // Whether Primnox may look through earlier chats when you refer back to them.
  const [searchChats, setSearchChats] = useState(true);
  useEffect(() => {
    api
      .tunables()
      .then((d) => {
        const on = (key: string) => Number(d.tunables.find((t) => t.key === key)?.value ?? 0) === 1;
        setPaused(on('memory.paused'));
        setSensitive(on('memory.sensitive'));
        const notice = d.tunables.find((t) => t.key === 'memory.notice');
        setNotices(notice ? Number(notice.value) === 1 : true);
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
      if (q === queryRef.current) { setData(d); setDataFor(q); }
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
  // Something was learned or forgotten on the web, and has just arrived here (useChat's `chats.synced`).
  useEffect(() => {
    const again = () => void load(queryRef.current);
    window.addEventListener('pnx:memories', again);
    return () => window.removeEventListener('pnx:memories', again);
  }, [load]);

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
  // The button that was pressed goes with its row, and the keyboard was left nowhere: at the top of the window.
  const undoButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (note?.undo && !busy && (document.activeElement === document.body || !document.activeElement)) undoButton.current?.focus({ preventScroll: true });
  }, [note, busy, data]);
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
        setWiped((n) => n + 1);                       // what it picked up by itself went with them
        setNote({ intent: 'success', text: `Forgot ${res.forgotten ?? 'every'} ${res.forgotten === 1 ? 'memory' : 'memories'}.` });
      }
    });

  const memories: Row[] = data?.memories ?? [];

  const deeds: RowDeeds = {
    busy, editId, editText, setEditText,
    change: (m) => { setEditId(m.id); setEditText(m.text); },
    cancel: () => setEditId(null),
    save: saveEdit, forget, putBack,
    replacedBy: (m) => memories.find((r) => r.id === m.superseded_by)?.text,
  };
  const inCircles = dressed !== null && as === 'circles' && tab === 'memories';
  const circles = inCircles && !dataFor.trim() && memories.length > 0;
  const show = (next: 'circles' | 'list') => {
    setAs(next);
    try { localStorage.setItem(AS, next); } catch { /* until the window closes */ }
  };
  const tidied = !query.trim() && organised.length > 0 && (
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
  );
  const knows = <KnowsYou key={wiped} hidden={!!query.trim() || paused} />;
  // The web has no map of what connects: its memory is a list (web/memory/).
  const tabs = !IS_WEB && (
    <TabList selectedValue={tab} onTabSelect={(_, d) => setTab(d.value as MemoryTab)} className={mergeClasses('pnx-fade-x', styles.tabs)}>
      <Tab value="memories">About you</Tab>
      <Tab value="graph">How it connects</Tab>
    </TabList>
  );

  return (
    <Page width={tab === 'graph' || inCircles ? 'wide' : 'narrow'}>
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

      {dressed && tab === 'memories' && memories.length > 0 ? (
        <div className="pnx-memory-top">
          {tabs}
          <div className="pnx-memory-as" role="group" aria-label="Show as" data-away={!!query.trim() || undefined}>
            <button type="button" aria-pressed={as === 'circles'} onClick={() => show('circles')}>Circles</button>
            <button type="button" aria-pressed={as === 'list'} onClick={() => show('list')}>List</button>
          </div>
        </div>
      ) : tabs}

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
        <MessageBar intent={note.intent} layout={note.undo ? 'singleline' : 'multiline'} className={circles ? mergeClasses('pnx-memory-note', styles.message) : styles.message}>
          <MessageBarBody>{note.text}</MessageBarBody>
          {note.undo && (
            <MessageBarActions>
              <Button ref={undoButton} size="small" onClick={() => undoForget(note.undo!)}>Undo</Button>
            </MessageBarActions>
          )}
        </MessageBar>
      )}

      {!circles && knows}
      {!circles && tidied}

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
      ) : circles ? (
        <>
          <Circles rows={memories} total={data.stats.total} deeds={deeds} paused={paused} />
          {knows}
          {tidied && <div className="pnx-memory-tidied">{tidied}</div>}
        </>
      ) : (
        <div className="pnx-stagger">
        {memories.map((m) => (
          <MemoryRow key={m.id} m={m} deeds={deeds} />
        ))}
        </div>
      )}
      {!query.trim() && <Forgotten count={data?.stats.forgotten ?? 0} onChanged={() => void load(query)} />}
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
            checked={notices}
            label="Remember what I mention, without being asked"
            onChange={(_, d) => {
              const next = d.checked;
              setNotices(next);
              api.setTunables({ 'memory.notice': next ? 1 : 0 }).catch((e) => {
                setNotices(!next);
                setNote({ intent: 'error', text: errorText(e, 'Could not change that.') });
              });
            }}
          />
          {!IS_WEB && <Switch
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
          />}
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
                : 'Primnox will no longer remember anything about you from past conversations, how you like your answers and what is going on with you included.'}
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
