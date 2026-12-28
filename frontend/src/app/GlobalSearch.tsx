import { useEffect, useId, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import {
  Button,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from './Dialog';
import { PnxCalendar, PnxChat, PnxCode, PnxDismiss, PnxDocument, PnxFlash, PnxFolder, PnxMemory, PnxSearch, PnxSettings, PnxTaskList } from '@primnox/ui';
import { fileIconKey, fileKindLabel, GooSpinner, LiquidSelection, type FileIconKey } from '@primnox/ui';
import { toYou } from './memoryWords';
import { api, type AssetRow, type CalendarEvent, type CodeSearchHit, type CodeSessionRow, type MemoryRow, type SearchResults, type WorkspaceRow } from '../lib/crs';
import { FilePreviewDialog, type PreviewTarget } from './FilePreviewDialog';
import { marksIn, matcher, searchPhrase, searchTerms } from '../lib/searchWords';
import { fileIcon } from './fileIcons';
import { shownTitle } from './RecentsPanel';
import { IS_WEB } from '../lib/platform';
import { searchSettings, type SettingEntry } from './settings/settingsIndex';
import { isComposing } from '../lib/keys';
import { useAppStyle } from './appStyle';
import { COLOURS, knownColour, onColours } from './desk/colours';

const PER_GROUP = 5;

/** "Wed, 30 Dec, 6:00 PM": a day as a date alone is that day here, not midnight in London. */
const whenShort = (e: CalendarEvent) =>
  new Date(e.all_day ? `${e.start}T00:00` : e.start).toLocaleString(undefined, { weekday: 'short', day: 'numeric', month: 'short', ...(e.all_day ? {} : { hour: 'numeric', minute: '2-digit' }) });

const useStyles = makeStyles({
  /* A command bar: anchored near the top (centred, it jumped as results
     came and went), one borderless line to type in, results, and a footer
     that says what the keys do. */
  surface: {
    maxWidth: '640px',
    marginTop: '14vh',
    marginBottom: 'auto',
    padding: 0,
    borderRadius: '16px',
    overflow: 'hidden',
    boxShadow: `0 24px 80px -12px rgba(0,0,0,.6), inset 0 1px 0 rgba(255,255,255,.05)`,
  },
  inputRow: {
    flex: 1,
    minWidth: 0,
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: '14px 18px',
    color: tokens.colorNeutralForeground3,
  },
  input: {
    flex: 1,
    minWidth: 0,
    border: 0,
    outline: 'none',
    backgroundColor: 'transparent',
    color: tokens.colorNeutralForeground1,
    font: 'inherit',
    fontSize: '17px',
    lineHeight: '24px',
    '::placeholder': { color: tokens.colorNeutralForeground4 },
    '::-webkit-search-cancel-button': { display: 'none' },
  },
  kbd: {
    display: 'inline-grid',
    placeItems: 'center',
    minWidth: '20px',
    height: '20px',
    padding: '0 5px',
    boxSizing: 'border-box',
    borderRadius: '4px',
    fontSize: '11px',
    fontFamily: tokens.fontFamilyBase,
    color: tokens.colorNeutralForeground2,
    // A key cap: a soft tint of the text colour, raised off either theme.
    backgroundColor: 'color-mix(in srgb, currentColor 9%, transparent)',
    boxShadow: 'inset 0 -1px 0 color-mix(in srgb, currentColor 14%, transparent)',
  },
  // Where there is no keyboard: the way out of the box, as something to press.
  top: { display: 'flex', alignItems: 'center', borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}` },
  close: { display: 'none', '@media (pointer: coarse) and (hover: none)': { display: 'inline-flex', minWidth: '44px', height: '44px', marginRight: '4px' } },
  escape: { '@media (pointer: coarse) and (hover: none)': { display: 'none' } },
  footer: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalL,
    padding: '8px 14px',
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
  },
  footerAction: { flex: 1, minWidth: 0, color: tokens.colorNeutralForeground2, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  // Keys, for where there are some.
  hint: { display: 'inline-flex', alignItems: 'center', gap: '6px', '@media (pointer: coarse)': { display: 'none' } },
  // A match reads as lifted in the palette's tint, keeping its own colour.
  mark: {
    backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 34%, transparent)',
    color: 'inherit',
    borderRadius: tokens.borderRadiusSmall,
    padding: '0 1px',
  },
  body: { padding: 0, overflow: 'visible' },
  srOnly: { position: 'absolute', width: '1px', height: '1px', overflow: 'hidden', clip: 'rect(0 0 0 0)', whiteSpace: 'nowrap' },
  results: {
    padding: '6px 8px 8px',
    maxHeight: '420px',
    overflowY: 'auto',
    display: 'flex',
    flexDirection: 'column',
    gap: '2px',
  },
  groupLabel: {
    display: 'block',
    padding: `${tokens.spacingVerticalS} 10px ${tokens.spacingVerticalXS}`,
    fontSize: tokens.fontSizeBase200,
    fontWeight: tokens.fontWeightSemibold,
    color: tokens.colorNeutralForeground3,
  },
  row: {
    display: 'flex',
    width: '100%',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: '9px 10px',
    borderRadius: '12px',
    border: 0,
    backgroundColor: 'transparent',
    font: 'inherit',
    textAlign: 'left',
    color: tokens.colorNeutralForeground1,
    cursor: 'pointer',
    ':focus-visible': { outline: `2px solid var(--pnx-main, #8e95e1)` },
  },
  /* The row the keys act on, in the palette's tint, with the Enter key
     shown at its end. The mouse moves it too, so there is one highlight. */
  rowActive: {
    backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 14%, transparent)',
    // Drawn, not written: as text it became part of the option's name.
    '::after': {
      content: '"↵"',
      display: 'inline-grid',
      placeItems: 'center',
      width: '20px',
      height: '20px',
      flex: 'none',
      borderRadius: '4px',
      fontSize: '11px',
      color: tokens.colorNeutralForeground2,
      backgroundColor: 'color-mix(in srgb, currentColor 9%, transparent)',
      boxShadow: 'inset 0 -1px 0 color-mix(in srgb, currentColor 14%, transparent)',
    },
  },
  rowIcon: { display: 'inline-grid', placeItems: 'center', width: '18px', color: tokens.colorNeutralForeground2, flex: 'none' },
  rowBody: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  rowText: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  rowSnippet: {
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
  rowMeta: { color: tokens.colorNeutralForeground3, fontSize: tokens.fontSizeBase200, flex: 'none' },
  fileIcon: { width: '16px', height: '16px' },
  empty: {
    padding: tokens.spacingHorizontalM,
    color: tokens.colorNeutralForeground3,
    textAlign: 'center',
  },
});

/* The typed words, marked wherever they occur in a result, case ignored. */
export function Marked({ text, query, className }: { text: string; query: string; className?: string }) {
  const parts: React.ReactNode[] = [];
  let at = 0;
  for (const [from, to] of marksIn(text, query)) {
    if (from > at) parts.push(text.slice(at, from));
    parts.push(<mark key={from} className={className}>{text.slice(from, to)}</mark>);
    at = to;
  }
  if (at < text.length) parts.push(text.slice(at));
  return <>{parts}</>;
}

/* What a result sits on in Poured and Liquid: a bead of that thing's own colour, the one it has on the desk and in the
 * sidebar. A thing without one is grey, as it is there. Flat draws the icon alone. */
const [TEAL, PERI, BONE, AMBER, CLAY] = COLOURS;
/** The paper its icon is drawn on (public/filetypes). */
export const FILE_COLOUR: Record<FileIconKey, string> = { csv: TEAL, image: TEAL, file: BONE, markdown: BONE, pdf: CLAY, powerpoint: AMBER, python: PERI, word: PERI, zip: AMBER };
const VIOLET = '#b98cf0'; // what comes from memory (styles/desk.css)
type Colour = { of?: string; else?: string };
function Bead({ colour, className, children }: { colour?: Colour; className: string; children: React.ReactNode }) {
  const own = useSyncExternalStore(onColours, () => (colour?.of && knownColour(colour.of)) || colour?.else);
  return <span className={mergeClasses('pnx-find-bead', className)} style={own ? ({ '--pnx-own': own } as React.CSSProperties) : undefined} data-own={own ? '' : undefined}>{children}</span>;
}

/* What Enter does to the highlighted row, said in the footer. */
const ACTIONS: Record<string, string> = {
  'Recent chats': 'Open chat',
  Chats: 'Open chat',
  'Recent sessions': 'Open session',
  'Code sessions': 'Open session',
  Projects: 'Open project',
  Files: 'Preview file',
  Documents: 'Open in Notes',
  Calendar: 'Show in the calendar',
  'To do': 'Show on your list',
  Memory: 'Show in Memory',
  Settings: 'Open setting',
  Commands: 'Run command',
};
function actionFor(groups: Group[] | null, item: Item): string {
  const g = groups?.find((x) => x.items.includes(item));
  return (g && ACTIONS[g.label]) ?? 'Open';
}

export type PaletteCommand = { id: string; label: string; words?: string; run: () => void };

type Item = { key: string; icon: React.ReactNode; colour?: Colour; text: string; snippet?: string; meta?: string; run: () => void };
type Group = { label: string; items: Item[] };

/** What to look for inside a chat a search found: the words as typed if they are there
 *  together, else the longest one that is. */
export function wordsIn(snippet: string, query: string): string | undefined {
  const hay = snippet.toLowerCase();
  const phrase = searchPhrase(query);
  if (hay.includes(phrase)) return phrase;
  return searchTerms(query).filter((w) => hay.includes(w)).sort((a, b) => b.length - a.length)[0];
}

/* Ctrl+K — one box over everything Primnox holds.
 *
 * File and project names are matched here against lists read when the box
 * opens. Chats and documents are matched by what they SAY, through the
 * backend's /search: matching titles alone missed any word in a reply, in a
 * document's body, or past the sixty characters a chat's title keeps of its
 * first message. Memory uses the backend's own ranked search. A file opens
 * into its preview, a document into Notes, a memory into the Memory screen.
 *
 * Arrow keys move through the results and Enter opens one, as in any command
 * palette; the results were buttons only a Tab could reach.
 */
export function GlobalSearch({
  open,
  onClose,
  conversations,
  recent = [],
  folders,
  onOpenConversation,
  onOpenDocument,
  onNavigate,
  onOpenDay,
  onOpenSetting,
  onOpenCode,
  inCode = false,
  commands = [],
}: {
  open: boolean;
  onClose: () => void;
  conversations: { id: string; title: string }[];
  /** The newest chats, newest first: what an empty box offers. */
  recent?: { id: string; title: string }[];
  folders: { id: string; name: string }[];
  /** `words` are set when the match was inside the chat, to land on them there. */
  onOpenConversation: (id: string, words?: string) => void;
  onOpenDocument: (id: string) => void;
  onNavigate: (view: 'projects' | 'memory' | 'todo') => void;
  /** The calendar, at the day something starts. */
  onOpenDay?: (start: string) => void;
  /** A setting, by the tab it is on and its label (tracker 4.11). */
  onOpenSetting?: (entry: SettingEntry) => void;
  /** A Code session, by its id. Without it they aren't looked for. */
  onOpenCode?: (id: string) => void;
  /** Asked from Code: its sessions come first. */
  inCode?: boolean;
  /** Things to do, matched by what they are called: type what you want, the app does it. */
  commands?: PaletteCommand[];
}) {
  const styles = useStyles();
  const [query, setQuery] = useState('');
  const [assets, setAssets] = useState<AssetRow[]>([]);
  const [documents, setDocuments] = useState<WorkspaceRow[]>([]);
  const [memories, setMemories] = useState<MemoryRow[]>([]);
  const [searchingMemory, setSearchingMemory] = useState(false);
  const [content, setContent] = useState<SearchResults>({ conversations: [], documents: [], files: [] });
  const [sessions, setSessions] = useState<CodeSessionRow[]>([]);
  const [inSessions, setInSessions] = useState<CodeSearchHit[]>([]);
  const [preview, setPreview] = useState<PreviewTarget | null>(null);
  const [active, setActive] = useState(0);
  const listId = useId();

  useEffect(() => {
    if (!open) return;
    api.assets().then((d) => setAssets(d.assets ?? [])).catch(() => setAssets([]));
    api.workspaces().then((d) => setDocuments(d.workspaces ?? [])).catch(() => setDocuments([]));
    if (onOpenCode) api.codeSessions().then((d) => setSessions(d.sessions ?? [])).catch(() => setSessions([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    const q = query.trim();
    if (!open || !q) {
      setMemories([]);
      setInSessions([]);
      return;
    }
    let live = true;
    setSearchingMemory(true);
    const handle = setTimeout(() => {
      api
        .memories(q)
        .then((d) => live && setMemories(d.memories ?? []))
        .catch(() => live && setMemories([]))
        .finally(() => live && setSearchingMemory(false));
      api
        .search(q)
        .then((d) => live && setContent({ conversations: d.conversations ?? [], documents: d.documents ?? [], files: d.files ?? [], events: d.events ?? [], todos: d.todos ?? [] }))
        .catch(() => live && setContent({ conversations: [], documents: [], files: [] }));
      // What was asked and answered inside each session, past what the titles say.
      if (onOpenCode && q.length > 2)
        api.searchCodeSessions(q).then((d) => live && setInSessions(d.results ?? [])).catch(() => live && setInSessions([]));
    }, 200);
    return () => {
      live = false;
      clearTimeout(handle);
    };
  }, [query, open]);

  useEffect(() => setActive(0), [query]);

  const close = () => {
    setQuery('');
    setContent({ conversations: [], documents: [], files: [] });
    onClose();
  };

  const groups: Group[] | null = useMemo(() => {
    const session = (s: { id: string; title: string; folder: string }, snippet = ''): Item => ({
      key: `code:${s.id}`,
      icon: <PnxCode fontSize={16} />,
      colour: { of: s.id },
      text: s.title,
      snippet: snippet || undefined,
      meta: s.folder.split(/[\\/]/).filter(Boolean).pop(),
      run: () => {
        onOpenCode?.(s.id);
        close();
      },
    });
    const begun = sessions.filter((s) => s.turn_count);
    const q = query.trim().toLowerCase();
    // An empty box offers the newest chats, so the common case — going back
    // to something from today — is Ctrl+K, arrow, Enter.
    if (!q) {
      const code: Group[] = inCode && begun.length ? [{ label: 'Recent sessions', items: begun.slice(0, PER_GROUP).map((s) => session(s)) }] : [];
      return recent.length || code.length
        ? [
            ...code,
            {
              label: 'Recent chats',
              items: recent.map((c) => ({
                key: c.id,
                icon: <PnxChat fontSize={16} />,
                colour: { of: c.id },
                text: shownTitle(c.title),
                run: () => {
                  onOpenConversation(c.id);
                  close();
                },
              })),
            },
          ].filter((g) => g.items.length)
        : null;
    }
    const has = matcher(query);
    const found: Group = {
      label: 'Code sessions',
      items: [...begun.filter((s) => has(`${s.title} ${s.folder}`)).map((s) => session(s)), ...inSessions.filter((h) => !h.archived).map((h) => session(h, h.snippet))]
        .filter((s, i, all) => all.findIndex((x) => x.key === s.key) === i)
        .slice(0, PER_GROUP),
    };
    /* A command is first only when its own name is being typed. By any letter in it, or in the words it can also be found
       by, "b" had Export all chats under Enter, before the chats and the things to do that begin with one. */
    const named = commands
      .map((c) => ({ c, at: new RegExp(`(?:^|\\s)${q.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}`).test(c.label.toLowerCase()) ? 0 : has(c.label) ? 1 : q.length > 2 && has(c.words) ? 2 : 3 }))
      .filter(({ at }) => at < 3)
      .sort((x, y) => x.at - y.at);
    const first = q.length > 1 && named[0]?.at === 0;
    const does: Group = {
      label: 'Commands',
      items: named.slice(0, PER_GROUP).map(({ c }) => ({
        key: `cmd:${c.id}`,
        icon: <PnxFlash fontSize={16} />,
        text: c.label,
        meta: 'Command',
        run: () => {
          close();
          c.run();
        },
      })),
    };
    return [
      ...(first ? [does] : []),
      ...(inCode ? [found] : []),
      {
        label: 'Chats',
        items: [
          ...conversations.filter((c) => has(c.title)).map((c) => ({ id: c.id, title: c.title, snippet: '' })),
          ...content.conversations.filter((c) => !c.archived),
        ]
          .filter((c, i, all) => all.findIndex((x) => x.id === c.id) === i)
          .slice(0, PER_GROUP)
          .map((c) => ({
            key: c.id,
            icon: <PnxChat fontSize={16} />,
            colour: { of: c.id },
            text: shownTitle(c.title),
            snippet: c.snippet || undefined,
            run: () => {
              onOpenConversation(c.id, c.snippet ? wordsIn(c.snippet, query) : undefined);
              close();
            },
          })),
      },
      ...(inCode ? [] : [found]),
      {
        label: 'Projects',
        // Their page is the desktop's; on the web they are in the sidebar.
        items: (IS_WEB ? [] : folders)
          .filter((f) => has(f.name))
          .slice(0, PER_GROUP)
          .map((f) => ({
            key: f.id,
            icon: <PnxFolder fontSize={16} />,
            text: f.name,
            run: () => {
              onNavigate('projects');
              close();
            },
          })),
      },
      {
        label: 'Files',
        // By name at once, then by what is in them. Each once: a changed file's older versions are named the same.
        items: [
          ...assets.filter((a) => has(a.original_name)).map((a) => ({ ...a, snippet: '' })),
          ...content.files.map((f) => ({ ...f, original_name: f.name })),
        ]
          .filter((a, i, all) => all.findIndex((x) => x.id === a.id) === i)
          .slice(0, PER_GROUP)
          .map((a) => ({
            key: a.id,
            snippet: a.snippet || undefined,
            icon: <img src={fileIcon(a.kind, a.original_name)} alt="" aria-hidden="true" className={styles.fileIcon} />,
            colour: { else: FILE_COLOUR[fileIconKey(a.kind, a.original_name)] },
            text: a.original_name,
            // The date too: five decks all named deck.pptx read as five copies
            // of one file when the only line under each said "PowerPoint".
            meta: `${fileKindLabel(a.kind, a.original_name)} · ${new Date(a.created_at).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}`,
            run: () => setPreview({ id: a.id, name: a.original_name }),
          })),
      },
      {
        label: 'Documents',
        items: [
          ...documents.filter((w) => has(w.title)).map((w) => ({ id: w.id, title: w.title, snippet: '', meta: `v${w.current_version}` })),
          ...content.documents.map((w) => ({ id: w.id, title: w.title, snippet: w.snippet, meta: undefined as string | undefined })),
        ]
          .filter((w, i, all) => all.findIndex((x) => x.id === w.id) === i)
          .slice(0, PER_GROUP)
          .map((w) => ({
            key: w.id,
            icon: <PnxDocument fontSize={16} />,
            colour: { of: w.id, else: PERI },
            text: w.title,
            snippet: w.snippet || undefined,
            meta: w.meta,
            run: () => {
              onOpenDocument(w.id);
              close();
            },
          })),
      },
      {
        label: 'Calendar',
        items: (content.events ?? []).slice(0, PER_GROUP).map((e) => ({
          key: `event:${e.id}`,
          icon: <PnxCalendar fontSize={16} />,
          colour: { of: e.id, else: AMBER },
          text: e.title,
          snippet: e.location || undefined,
          meta: whenShort(e),
          run: () => {
            onOpenDay?.(e.start);
            close();
          },
        })),
      },
      {
        label: 'To do',
        items: (content.todos ?? []).slice(0, PER_GROUP).map((t) => ({
          key: `todo:${t.id}`,
          icon: <PnxTaskList fontSize={16} />,
          colour: { of: 'todos', else: TEAL },
          text: t.text,
          meta: t.state === 'open' ? undefined : t.state === 'done' ? 'Done' : 'Not needed',
          run: () => {
            onNavigate('todo');
            close();
          },
        })),
      },
      {
        label: 'Memory',
        items: memories.slice(0, PER_GROUP).map((m) => ({
          key: m.id,
          icon: <PnxMemory fontSize={16} />,
          colour: { else: VIOLET },
          text: toYou(m.text),
          run: () => {
            onNavigate('memory');
            close();
          },
        })),
      },
      ...(first ? [] : [does]),
      {
        // Matched here, from the settings index: settings live in the app,
        // not the backend, so nothing to wait for.
        label: 'Settings',
        items: onOpenSetting
          ? searchSettings(q, undefined, PER_GROUP).map((e) => ({
              key: `setting:${e.tab}:${e.label}`,
              icon: <PnxSettings fontSize={16} />,
              text: e.label === e.tab ? e.tab : e.label,
              meta: e.label === e.tab ? 'Settings' : `Settings · ${e.tab}`,
              run: () => {
                onOpenSetting(e);
                close();
              },
            }))
          : [],
      },
    ].filter((g) => g.items.length > 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, conversations, recent, folders, assets, documents, memories, content, sessions, inSessions, inCode, onOpenSetting, commands]);

  const flat = useMemo(() => (groups ?? []).flatMap((g) => g.items), [groups]);
  const activeItem = flat[Math.min(active, flat.length - 1)];
  const dressed = useAppStyle() !== 'flat';
  // The bead is measured again whenever the list is another list, not only when another row is chosen.
  const chosen = useMemo(() => ({ groups, activeItem }), [groups, activeItem]);
  /* The keys have it until the pointer moves. A list that scrolls, or arrives, under a pointer that is only resting
     there counts as pointing at whatever comes under it, and took the choice from the keys. */
  const byKeys = useRef(false);
  const list = useRef<HTMLDivElement>(null);
  const onKeyDown = (e: React.KeyboardEvent) => {
    byKeys.current = true;
    if (flat.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => (i + 1) % flat.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => (i - 1 + flat.length) % flat.length);
    } else if (e.key === 'Enter' && !isComposing(e) && activeItem) {
      e.preventDefault();
      activeItem.run();
    }
  };
  const optionId = (key: string) => `${listId}-${key}`;
  // Ten results fit; the eleventh was chosen out of sight.
  useEffect(() => {
    if (!byKeys.current || !list.current) return;
    if (active === 0) list.current.scrollTop = 0;
    else list.current.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
  }, [active]);

  return (
    <>
      <Dialog open={open} onOpenChange={(_, data) => !data.open && close()}>
        <DialogSurface className={mergeClasses('pnx-find', styles.surface)}>
          <DialogBody>
            {/* Named for assistive tech. The surface pointed its
                aria-labelledby at a title that was never rendered. */}
            <DialogTitle className={styles.srOnly}>Search</DialogTitle>
            <DialogContent className={styles.body}>
              <div className={styles.top}>
              <label className={mergeClasses('pnx-find-box', styles.inputRow)}>
                <PnxSearch fontSize={20} aria-hidden="true" />
                <input
                  autoFocus
                  type="search"
                  className={styles.input}
                  aria-label="Search chats, projects, files, documents, your calendar, your to-do list, memory and settings"
                  placeholder={IS_WEB ? 'Search chats, files and settings…' : 'Search chats, files, documents, memory, settings…'}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  onKeyDown={onKeyDown}
                  // What it is to a screen reader: a box with a list under it that the arrows go through.
                  role="combobox"
                  aria-expanded={flat.length > 0}
                  aria-haspopup="listbox"
                  aria-autocomplete="list"
                  aria-controls={flat.length ? listId : undefined}
                  aria-activedescendant={activeItem ? optionId(activeItem.key) : undefined}
                  spellCheck={false}
                  autoComplete="off"
                />
                <kbd className={mergeClasses(styles.kbd, styles.escape)}>Esc</kbd>
              </label>
              <Button className={styles.close} appearance="subtle" icon={<PnxDismiss />} aria-label="Close search" onClick={close} />
              </div>
              {groups && (
                <div ref={list} className={mergeClasses('pnx-find-results', styles.results)} id={listId} {...(groups.length ? { role: 'listbox', 'aria-label': 'Results' } : { role: 'status' })}>
                  {dressed && groups.length > 0 && <LiquidSelection selector={'[aria-selected="true"]'} watch={chosen} />}
                  {groups.length === 0 &&
                    (searchingMemory ? (
                      <GooSpinner size="tiny" />
                    ) : (
                      <Text className={styles.empty}>Nothing matches “{query}”. Try fewer or different words.</Text>
                    ))}
                  {groups.map((g) => (
                    <div key={g.label} role="group" aria-label={g.label}>
                      <Text className={mergeClasses('pnx-find-label', styles.groupLabel)} aria-hidden="true">
                        {g.label}
                      </Text>
                      {g.items.map((item) => (
                        <button
                          key={item.key}
                          id={optionId(item.key)}
                          type="button"
                          role="option"
                          aria-selected={item === activeItem}
                          tabIndex={-1}
                          className={mergeClasses('pnx-find-row', styles.row, item === activeItem && styles.rowActive)}
                          onClick={item.run}
                          onMouseEnter={() => !byKeys.current && setActive(flat.indexOf(item))}
                          onMouseMove={(e) => {
                            if (!byKeys.current || (!e.movementX && !e.movementY)) return;
                            byKeys.current = false;
                            setActive(flat.indexOf(item));
                          }}
                        >
                          <Bead colour={item.colour} className={styles.rowIcon}>{item.icon}</Bead>
                          <span className={mergeClasses('pnx-find-body', styles.rowBody)}>
                            <Text className={styles.rowText} dir="auto">
                              <Marked text={item.text} query={query} className={styles.mark} />
                            </Text>
                            {item.snippet && (
                              <span className={styles.rowSnippet} dir="auto">
                                <Marked text={item.snippet} query={query} className={styles.mark} />
                              </span>
                            )}
                          </span>
                          {item.meta && <span className={mergeClasses('pnx-find-meta', styles.rowMeta)}>{item.meta}</span>}
                        </button>
                      ))}
                    </div>
                  ))}
                </div>
              )}
              <div className={mergeClasses('pnx-find-foot', styles.footer)} aria-hidden="true">
                <span className={styles.footerAction}>{activeItem ? actionFor(groups, activeItem) : (IS_WEB ? 'Chats, files and settings' : 'Type to search everything Primnox keeps')}</span>
                <span className={styles.hint}><kbd className={styles.kbd}>↑</kbd><kbd className={styles.kbd}>↓</kbd> move</span>
                <span className={styles.hint}><kbd className={styles.kbd}>↵</kbd> open</span>
              </div>
            </DialogContent>
          </DialogBody>
        </DialogSurface>
      </Dialog>
      <FilePreviewDialog target={preview} onClose={() => setPreview(null)} />
    </>
  );
}
