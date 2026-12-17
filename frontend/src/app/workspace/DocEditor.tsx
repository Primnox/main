/* A document you type on. The page is the document: docPage.ts does the work on it, docMarkdown.ts
 * turns it back into Markdown, and useLive.ts saves it as you go. */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type MutableRefObject, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import {
  Button, Caption1, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Input, Menu, MenuDivider, MenuItem, MenuItemCheckbox, MenuList, MenuPopover, MenuTrigger, MessageBar, MessageBarActions, MessageBarBody,
  Popover, PopoverSurface, Textarea, ToggleButton, Tooltip, makeStyles, mergeClasses, tokens,
} from '@fluentui/react-components';
import {
  PnxAdd, PnxAlignCenter, PnxAlignLeft, PnxAlignRight, PnxBold, PnxBranch, PnxCalendar, PnxChevronDown, PnxCode, PnxDelete, PnxImage, PnxItalic, PnxList, PnxListNumber,
  PnxMinus, PnxMore, PnxOpen, PnxQuote, PnxRedo, PnxStrike, PnxTable, PnxTaskList, PnxTextT, PnxUndo,
} from '@primnox/ui';
import { openDoc, settle, writeDoc, type Source } from '../../lib/docMarkdown';
import { Dialog } from '../Dialog';
import { MarkdownMessage } from '../MarkdownMessage';
import { keyHint } from '../shortcuts';
import { DocPage, isEmpty, type BlockKind } from './docPage';
import { useLive, type LiveState } from './useLive';
import { pictureFor } from './picture';
import './doc.css';

const useStyles = makeStyles({
  wrap: { flex: 1, display: 'flex', flexDirection: 'column', width: '100%', maxWidth: '760px', boxSizing: 'border-box', margin: '0 auto', padding: '32px 32px 0', '@media (max-width: 600px)': { padding: '20px 18px 0' } },
  kind: { minWidth: 0, fontWeight: 400, paddingInline: '8px' },
  // On a phone there is no room to say that all is well; only trouble is said.
  roomy: { '@media (max-width: 600px)': { position: 'absolute', width: '1px', height: '1px', overflow: 'hidden', clip: 'rect(0 0 0 0)' } },
  state: { color: tokens.colorNeutralForeground3, whiteSpace: 'nowrap', paddingInline: '6px' },
  slash: {
    position: 'fixed', zIndex: 1000, width: '232px', maxHeight: '320px', overflowY: 'auto', padding: '6px', boxSizing: 'border-box', borderRadius: '12px',
    backgroundColor: tokens.colorNeutralBackground1, border: `1px solid ${tokens.colorNeutralStroke2}`, boxShadow: tokens.shadow16,
  },
  pick: { display: 'flex', alignItems: 'center', gap: '10px', width: '100%', height: '36px', padding: '0 10px', border: 'none', borderRadius: '8px', backgroundColor: 'transparent', color: 'inherit', font: 'inherit', textAlign: 'start', cursor: 'pointer' },
  picked: { backgroundColor: tokens.colorNeutralBackground1Hover },
  hint: { marginInlineStart: 'auto', color: tokens.colorNeutralForeground4 },
  linkBox: { display: 'flex', gap: '6px', padding: '8px' },
  area: { width: '100%', '& textarea': { fontFamily: tokens.fontFamilyMonospace, fontSize: '13px', minHeight: '200px' } },
});

const KINDS: { kind: BlockKind; label: string }[] = [
  { kind: 'p', label: 'Text' }, { kind: 'h1', label: 'Heading 1' }, { kind: 'h2', label: 'Heading 2' }, { kind: 'h3', label: 'Heading 3' },
  { kind: 'blockquote', label: 'Quote' }, { kind: 'pre', label: 'Code' },
];
const LISTS: Partial<Record<BlockKind, string>> = { ul: 'Bulleted list', ol: 'Numbered list', task: 'Checklist' };
type Here = { kind: BlockKind | null; bold: boolean; italic: boolean; strike: boolean; link: string | null; cell: boolean; undo: boolean; redo: boolean; picked: boolean };
const NOWHERE: Here = { kind: null, bold: false, italic: false, strike: false, link: null, cell: false, undo: false, redo: false, picked: false };
const DIAGRAM = '```mermaid\nflowchart LR\n  A[Start] --> B[Next] --> C[Done]\n```';

/** Says what saving is doing, quietly. Only a problem speaks up. */
export function SavedNote({ state }: { state: LiveState }) {
  const s = useStyles();
  return <Caption1 className={mergeClasses(s.state, state !== 'failed' && state !== 'moved' && s.roomy)} role="status">{state === 'failed' ? 'Not saved' : state === 'moved' ? 'Waiting for you' : state === 'saved' ? 'Saved' : 'Saving…'}</Caption1>;
}

/** What to say, and offer, when a file could not be saved as it is. */
export function LiveProblem({ state, why, onRetry, onMine, onTheirs }: { state: LiveState; why: string; onRetry: () => void; onMine: () => void; onTheirs: () => void }) {
  if (state === 'failed') return (
    <MessageBar intent="error" layout="multiline" role="alert">
      <MessageBarBody>{why}</MessageBarBody>
      <MessageBarActions><Button size="small" onClick={onRetry}>Try again</Button></MessageBarActions>
    </MessageBar>
  );
  if (state !== 'moved') return null;
  return (
    <MessageBar intent="warning" layout="multiline" role="alert">
      <MessageBarBody>This was changed somewhere else while you were working. The other version stays in the history either way.</MessageBarBody>
      <MessageBarActions>
        <Button size="small" onClick={onMine}>Keep mine</Button>
        <Button size="small" onClick={onTheirs}>Use the other</Button>
      </MessageBarActions>
    </MessageBar>
  );
}

export function DocEditor({ id, title, content, version, newest, bar, note, problems, docRef, onSaved, onNamed, onTyping, keep, flush }: {
  id: string;
  title: string;
  content: string;
  version: number;
  /** The newest version as it stands, when this page has been overtaken. */
  newest: () => Promise<{ version: number; content: string }>;
  /** Where the tools go: the bar at the foot of the panel. */
  bar: HTMLElement | null;
  /** Where it says whether the work is saved. */
  note: HTMLElement | null;
  problems: HTMLElement | null;
  docRef?: MutableRefObject<HTMLDivElement | null>;
  onSaved: (version: number, content: string) => void;
  /** A page called Untitled takes the name written at its top. */
  onNamed?: (title: string) => void;
  onTyping?: () => void;
  /** Set when what is typed is only suggested. */
  keep?: (text: string) => Promise<void>;
  /** Saves what is still waiting, for something about to read it. */
  flush?: MutableRefObject<(() => Promise<void>) | null>;
}) {
  const s = useStyles();
  const root = useRef<HTMLDivElement>(null);
  const page = useRef<DocPage | null>(null);
  const source = useRef<Source | null>(null);
  const last = useRef<Range | null>(null);
  const [islands, setIslands] = useState<{ el: HTMLElement; md: string }[]>([]);
  const [here, setHere] = useState<Here>(NOWHERE);
  const [slash, setSlash] = useState<{ x: number; y: number; up: boolean; query: string; at: number } | null>(null);
  const [linking, setLinking] = useState<{ x: number; y: number; url: string } | null>(null);
  const [drawing, setDrawing] = useState<{ md: string; was: HTMLElement | null } | null>(null);
  const [trouble, setTrouble] = useState('');
  const files = useRef<HTMLInputElement>(null);

  const read = useCallback(() => (root.current && source.current ? writeDoc(root.current, source.current) : content), [content]);
  const live = useLive({
    id, content, version, read, keep,
    onSaved: (v, text) => {
      onSaved(v, text);
      const first = root.current?.firstElementChild;
      const name = first?.tagName === 'H1' ? first.textContent?.replace(/\s+/g, ' ').trim() : '';
      if (name && /^Untitled( \d+)?$/.test(title)) onNamed?.(name.slice(0, 120));
    },
  });

  if (flush) flush.current = live.save;

  // ── the page ─────────────────────────────────────────────────────────────
  /** What only shows on the screen: pieces drawn by Primnox, and the words that hold an empty page open. */
  const dress = useCallback(() => {
    const el = root.current;
    if (!el) return;
    const found = Array.from(el.querySelectorAll<HTMLElement>('[data-island]')).map((x) => ({ el: x, md: x.dataset.island ?? '' }));
    setIslands((was) => (was.length === found.length && was.every((w, i) => w.el === found[i]!.el && w.md === found[i]!.md) ? was : found));
    const kids = Array.from(el.children);
    const blank = kids.length <= 2 && kids.every(isEmpty);
    kids.forEach((k, i) => {
      const say = !isEmpty(k) ? null : k.tagName === 'H1' && i === 0 ? 'Title' : blank && k.tagName === 'P' ? 'Start typing' : /^H[1-3]$/.test(k.tagName) ? `Heading ${k.tagName[1]}` : null;
      if (say) k.setAttribute('data-empty', say);
      else if (k.hasAttribute('data-empty')) k.removeAttribute('data-empty');
    });
  }, []);
  const look = useCallback(() => {
    const p = page.current;
    if (!p) return;
    const r = p.range();
    if (r) last.current = r.cloneRange();
    const cell = !!p.cell();
    setHere({
      kind: p.kindOf(), bold: p.has('bold'), italic: p.has('italic'), strike: p.has('strikeThrough'), link: p.linkAt()?.getAttribute('href') ?? null,
      cell, undo: p.canUndo, redo: p.canRedo, picked: !!r && !r.collapsed,
    });
  }, []);
  const changed = useCallback(() => {
    dress();
    look();
    live.touch();
    onTyping?.();
  }, [dress, look, live, onTyping]);
  const whenChanged = useRef(changed);
  whenChanged.current = changed;

  const open = useCallback((md: string) => {
    const el = root.current!;
    const made = openDoc(md);
    // A new page starts with its title, as a person would.
    el.innerHTML = md.trim() ? made.html : '<h1><br></h1><p><br></p>';
    source.current = made.source;
    settle(el, made.source);
    page.current = new DocPage(el, () => whenChanged.current());
    last.current = null;
    dress();
    if (!md.trim()) {
      el.focus({ preventScroll: true });
      page.current.caretIn(el.firstElementChild!);
    }
    look();
  }, [dress, look]);

  useLayoutEffect(() => {
    if (docRef) docRef.current = root.current;
    document.execCommand?.('defaultParagraphSeparator', false, 'p');
    open(content);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once; later versions come through the effect below
  }, []);

  // A version from somewhere else (the chat, another window, an old one restored).
  useEffect(() => {
    if (!live.isNews(version, content)) return;
    if (live.busy()) {
      live.setMoved();
      return;
    }
    live.follow(version, content);
    open(content);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version, content]);

  const settleIt = async (mine: boolean) => {
    try {
      const n = await newest();
      live.follow(n.version, n.content, mine);
      if (!mine) {
        open(n.content);
        onSaved(n.version, n.content);
      }
    } catch {
      setTrouble('Could not read the other version. Try again in a moment.');
    }
  };

  useEffect(() => {
    const move = () => root.current && document.activeElement === root.current && look();
    document.addEventListener('selectionchange', move);
    return () => document.removeEventListener('selectionchange', move);
  }, [look]);

  // ── the "/" menu ─────────────────────────────────────────────────────────
  const run = (go: (p: DocPage) => void) => {
    const p = page.current;
    if (!p) return;
    root.current!.focus({ preventScroll: true });
    if (last.current && root.current!.contains(last.current.startContainer)) p.select(last.current);
    else p.caretIn(root.current!.lastElementChild!, true);
    go(p);
    look();
  };
  const act = (go: (p: DocPage) => void) => run((p) => p.act(() => go(p)));
  const date = () => new Date().toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' });
  const things: { label: string; words: string; icon: ReactNode; hint?: string; go: () => void }[] = [
    { label: 'Text', words: 'text paragraph plain', icon: <PnxTextT />, go: () => act((p) => p.kindOf() !== 'p' && p.setKind('p')) },
    { label: 'Heading 1', words: 'heading title h1', icon: <PnxTextT />, hint: '#', go: () => act((p) => p.setKind('h1')) },
    { label: 'Heading 2', words: 'heading h2', icon: <PnxTextT />, hint: '##', go: () => act((p) => p.setKind('h2')) },
    { label: 'Heading 3', words: 'heading h3', icon: <PnxTextT />, hint: '###', go: () => act((p) => p.setKind('h3')) },
    { label: 'Bulleted list', words: 'bullet bulleted list', icon: <PnxList />, hint: '-', go: () => act((p) => p.setKind('ul')) },
    { label: 'Numbered list', words: 'number numbered ordered list', icon: <PnxListNumber />, hint: '1.', go: () => act((p) => p.setKind('ol')) },
    { label: 'Checklist', words: 'checklist task todo checkbox', icon: <PnxTaskList />, hint: '[]', go: () => act((p) => p.setKind('task')) },
    { label: 'Table', words: 'table grid', icon: <PnxTable />, go: () => act((p) => p.table()) },
    { label: 'Quote', words: 'quote blockquote', icon: <PnxQuote />, hint: '>', go: () => act((p) => p.setKind('blockquote')) },
    { label: 'Code', words: 'code block', icon: <PnxCode />, hint: '```', go: () => act((p) => p.setKind('pre')) },
    { label: 'Divider', words: 'divider line rule', icon: <PnxMinus />, hint: '---', go: () => act((p) => void p.put('<hr>')) },
    { label: 'Picture', words: 'picture image photo', icon: <PnxImage />, go: () => files.current?.click() },
    { label: 'Diagram', words: 'diagram flowchart mermaid chart', icon: <PnxBranch />, go: () => setDrawing({ md: DIAGRAM, was: null }) },
    { label: 'Today’s date', words: 'date today', icon: <PnxCalendar />, go: () => act((p) => p.words(date())) },
  ];
  const shown = slash ? things.filter((t) => !slash.query || t.words.split(' ').some((w) => w.startsWith(slash.query.toLowerCase()))) : [];
  const readSlash = () => {
    const p = page.current;
    const line = p?.line();
    const m = line && line.tagName === 'P' && /^\/([\w ]{0,20})$/.exec(p!.before(line));
    if (!m) return setSlash(null);
    const r = p!.range()!.getBoundingClientRect();
    const box = r.height ? r : line!.getBoundingClientRect();
    const up = box.bottom + 330 > window.innerHeight;
    setSlash((was) => ({ x: Math.min(box.left, window.innerWidth - 244), y: up ? window.innerHeight - box.top + 6 : box.bottom + 6, up, query: m[1]!, at: was?.query === m[1] ? was.at : 0 }));
  };
  const choose = (n: number) => {
    const t = shown[n];
    const p = page.current;
    setSlash(null);
    if (!t || !p) return;
    run(() => {
      const line = p.line();
      if (!line) return;
      p.mark();
      line.replaceChildren(document.createElement('br'));
      p.caretIn(line);
      last.current = p.range()!.cloneRange();
    });
    t.go();
  };

  const askLink = () => {
    const r = last.current;
    const box = r?.getBoundingClientRect();
    setLinking({ x: box?.left ?? 200, y: (box?.bottom ?? 200) + 4, url: page.current?.linkAt()?.getAttribute('href') ?? '' });
  };
  const addPicture = async (f: File | undefined) => {
    if (!f) return;
    try {
      const url = await pictureFor(f);
      const name = f.name.replace(/\.[^.]*$/, '').replace(/[[\]\\]/g, ' ').trim();
      act((p) => void p.island(`![${name}](${url})`));
    } catch {
      setTrouble('That picture could not be read. Try a PNG or a JPEG.');
    }
  };

  // ── typing ───────────────────────────────────────────────────────────────
  useEffect(() => {
    const el = root.current!;
    const before = (e: InputEvent) => {
      const p = page.current!;
      const did = (done: boolean) => { if (done) e.preventDefault(); };
      switch (e.inputType) {
        case 'historyUndo': e.preventDefault(); p.undo(); return;
        case 'historyRedo': e.preventDefault(); p.redo(); return;
        case 'formatBold': e.preventDefault(); p.look('bold'); return;
        case 'formatItalic': e.preventDefault(); p.look('italic'); return;
        case 'formatUnderline': e.preventDefault(); return;
        // A phone's keyboard sends these and no key that can be read.
        case 'insertParagraph': did(p.enter(false)); if (!e.defaultPrevented) p.mark(); return;
        case 'insertLineBreak': did(p.enter(true)); if (!e.defaultPrevented) p.mark(); return;
        case 'deleteContentBackward': did(p.backspace()); if (!e.defaultPrevented) p.mark('delete'); return;
        case 'insertText': case 'insertCompositionText': p.mark('type'); return;
        default: p.mark(e.inputType.startsWith('delete') ? 'delete' : '');
      }
    };
    el.addEventListener('beforeinput', before);
    return () => el.removeEventListener('beforeinput', before);
  }, []);

  const onKey = (e: React.KeyboardEvent) => {
    const p = page.current!;
    const ctrl = e.ctrlKey || e.metaKey;
    const k = e.key.toLowerCase();
    const stop = () => { e.preventDefault(); e.stopPropagation(); };
    if (slash && shown.length) {
      if (k === 'arrowdown' || k === 'arrowup') { stop(); setSlash({ ...slash, at: (slash.at + (k === 'arrowdown' ? 1 : -1) + shown.length) % shown.length }); return; }
      if (k === 'enter' || k === 'tab') { stop(); choose(slash.at); return; }
    }
    if (k === 'escape' && slash) { stop(); setSlash(null); return; }
    if (e.nativeEvent.isComposing) return;
    if (ctrl && k === 'z') { stop(); if (e.shiftKey) p.redo(); else p.undo(); return; }
    if (ctrl && k === 'y') { stop(); p.redo(); return; }
    if (ctrl && k === 's') { stop(); void live.save(); return; }
    if (ctrl && !e.shiftKey && !e.altKey && (k === 'b' || k === 'i')) { stop(); p.look(k === 'b' ? 'bold' : 'italic'); return; }
    if (ctrl && !e.altKey && k === 'e' && !p.range()?.collapsed) { stop(); p.code(); return; }
    if (ctrl && k === 'k' && (!p.range()?.collapsed || p.linkAt())) { stop(); askLink(); return; }
    if (ctrl && e.altKey && /^Digit[0-3]$/.test(e.code)) { stop(); p.act(() => p.setKind((['p', 'h1', 'h2', 'h3'] as const)[Number(e.code[5])]!)); return; }
    if (ctrl && e.shiftKey && /^Digit[789]$/.test(e.code)) { stop(); p.act(() => p.setKind((['ol', 'ul', 'task'] as const)[Number(e.code[5]) - 7]!)); return; }
    if (ctrl && k === 'enter') {
      const li = p.line();
      if (li?.hasAttribute('data-task')) { stop(); p.act(() => { li.dataset.task = String(li.dataset.task !== 'true'); }); }
      return;
    }
    if (ctrl || e.altKey) return;
    if (k === 'enter' && p.enter(e.shiftKey)) { stop(); return; }
    if (k === 'backspace' && p.range()?.collapsed && p.backspace()) { stop(); return; }
    if (k === 'tab') {
      const line = p.line();
      if (p.tab(e.shiftKey)) stop();
      else if (line?.tagName === 'LI') { stop(); p.act(() => void p.indent(e.shiftKey)); }
      else if (line?.tagName === 'PRE' && !e.shiftKey) { stop(); p.act(() => p.words('  ')); }
    }
  };

  const onClick = (e: React.MouseEvent) => {
    const p = page.current!;
    const t = e.target as HTMLElement;
    const li = t.closest<HTMLElement>('li[data-task]');
    const list = li && (getComputedStyle(li).direction === 'rtl' ? e.clientX - li.getBoundingClientRect().right : li.getBoundingClientRect().left - e.clientX);
    if (li && list && list > 2 && list < 30) {
      e.preventDefault();
      p.act(() => { li.dataset.task = String(li.dataset.task !== 'true'); });
      return;
    }
    const a = t.closest<HTMLAnchorElement>('a');
    if (a && (e.ctrlKey || e.metaKey)) window.open(a.href, '_blank', 'noopener,noreferrer');
    if (a) e.preventDefault();
    // Below the last line there is always a place to go on writing.
    const end = root.current!.lastElementChild;
    if (t === root.current && end && e.clientY > end.getBoundingClientRect().bottom) {
      if (!(end.tagName === 'P' && isEmpty(end)) && !end.matches('p')) p.act(() => end.after(Object.assign(document.createElement('p'), { innerHTML: '<br>' })));
      p.caretIn(root.current!.lastElementChild!, true);
    }
  };

  const hold = { onMouseDown: (e: React.MouseEvent) => e.preventDefault() };
  const toggle = (label: string, on: boolean, icon: JSX.Element, go: () => void) => (
    <Tooltip content={label} relationship="label">
      <ToggleButton appearance="subtle" size="small" icon={icon} checked={on} aria-label={label.replace(/ \(.*/, '')} {...hold} onClick={go} />
    </Tooltip>
  );
  const kindName = KINDS.find((k) => k.kind === here.kind)?.label ?? (here.kind && LISTS[here.kind] ? 'List' : 'Text');
  const tools = (
    <>
      <Menu positioning="above-start">
        <MenuTrigger disableButtonEnhancement>
          <Button appearance="subtle" size="small" className={s.kind} icon={<PnxChevronDown />} iconPosition="after" aria-label={`Style: ${kindName}`} {...hold}>{kindName}</Button>
        </MenuTrigger>
        <MenuPopover><MenuList>
          {KINDS.map((k, i) => (
            <MenuItem key={k.kind} secondaryContent={i < 4 ? keyHint(['Ctrl', 'Alt', String(i)]) : undefined} onClick={() => act((p) => (k.kind !== 'p' || p.kindOf() !== 'p') && p.setKind(k.kind))}>{k.label}</MenuItem>
          ))}
        </MenuList></MenuPopover>
      </Menu>
      {toggle(`Bold (${keyHint(['Ctrl', 'B'])})`, here.bold, <PnxBold />, () => run((p) => p.look('bold')))}
      {toggle(`Italic (${keyHint(['Ctrl', 'I'])})`, here.italic, <PnxItalic />, () => run((p) => p.look('italic')))}
      <Menu positioning="above-start" checkedValues={{ list: here.kind && LISTS[here.kind] ? [here.kind] : [] }}>
        <MenuTrigger disableButtonEnhancement>
          <Tooltip content="Lists" relationship="label"><Button appearance="subtle" size="small" icon={<PnxList />} aria-label="Lists" {...hold} /></Tooltip>
        </MenuTrigger>
        <MenuPopover><MenuList>
          <MenuItemCheckbox name="list" value="ul" icon={<PnxList />} onClick={() => act((p) => p.setKind('ul'))}>Bulleted list</MenuItemCheckbox>
          <MenuItemCheckbox name="list" value="ol" icon={<PnxListNumber />} onClick={() => act((p) => p.setKind('ol'))}>Numbered list</MenuItemCheckbox>
          <MenuItemCheckbox name="list" value="task" icon={<PnxTaskList />} onClick={() => act((p) => p.setKind('task'))}>Checklist</MenuItemCheckbox>
        </MenuList></MenuPopover>
      </Menu>
      {here.cell ? (
        <Menu positioning="above-start">
          <MenuTrigger disableButtonEnhancement>
            <Tooltip content="Table" relationship="label"><ToggleButton appearance="subtle" size="small" checked icon={<PnxTable />} aria-label="Table" {...hold} /></Tooltip>
          </MenuTrigger>
          <MenuPopover><MenuList>
            <MenuItem icon={<PnxAdd />} onClick={() => act((p) => p.row(-1))}>Row above</MenuItem>
            <MenuItem icon={<PnxAdd />} onClick={() => act((p) => p.row(1))}>Row below</MenuItem>
            <MenuItem icon={<PnxAdd />} onClick={() => act((p) => p.col(-1))}>Column before</MenuItem>
            <MenuItem icon={<PnxAdd />} onClick={() => act((p) => p.col(1))}>Column after</MenuItem>
            <MenuDivider />
            <MenuItem icon={<PnxAlignLeft />} onClick={() => act((p) => p.align('left'))}>Align left</MenuItem>
            <MenuItem icon={<PnxAlignCenter />} onClick={() => act((p) => p.align('center'))}>Align centre</MenuItem>
            <MenuItem icon={<PnxAlignRight />} onClick={() => act((p) => p.align('right'))}>Align right</MenuItem>
            <MenuDivider />
            <MenuItem icon={<PnxDelete />} onClick={() => act((p) => p.row(0))}>Delete row</MenuItem>
            <MenuItem icon={<PnxDelete />} onClick={() => act((p) => p.col(0))}>Delete column</MenuItem>
            <MenuItem icon={<PnxDelete />} onClick={() => act((p) => p.dropTable())}>Delete table</MenuItem>
          </MenuList></MenuPopover>
        </Menu>
      ) : (
        <Tooltip content="Add a table" relationship="label"><Button appearance="subtle" size="small" icon={<PnxTable />} aria-label="Add a table" {...hold} onClick={() => act((p) => p.table())} /></Tooltip>
      )}
      <Menu positioning="above-start">
        <MenuTrigger disableButtonEnhancement>
          <Tooltip content="Insert" relationship="label"><Button appearance="subtle" size="small" icon={<PnxAdd />} aria-label="Insert" {...hold} /></Tooltip>
        </MenuTrigger>
        <MenuPopover><MenuList>
          <MenuItem icon={<PnxOpen />} secondaryContent={keyHint(['Ctrl', 'K'])} onClick={askLink}>Link</MenuItem>
          {things.slice(8).map((t) => <MenuItem key={t.label} icon={<>{t.icon}</>} onClick={t.go}>{t.label}</MenuItem>)}
        </MenuList></MenuPopover>
      </Menu>
      <Menu positioning="above-start" checkedValues={{ look: here.strike ? ['strike'] : [] }}>
        <MenuTrigger disableButtonEnhancement>
          <Tooltip content="More" relationship="label"><Button appearance="subtle" size="small" icon={<PnxMore />} aria-label="More for this document" {...hold} /></Tooltip>
        </MenuTrigger>
        <MenuPopover><MenuList>
          <MenuItem icon={<PnxUndo />} secondaryContent={keyHint(['Ctrl', 'Z'])} disabled={!here.undo} onClick={() => run((p) => p.undo())}>Undo</MenuItem>
          <MenuItem icon={<PnxRedo />} secondaryContent={keyHint(['Ctrl', 'Y'])} disabled={!here.redo} onClick={() => run((p) => p.redo())}>Redo</MenuItem>
          <MenuDivider />
          <MenuItemCheckbox name="look" value="strike" icon={<PnxStrike />} onClick={() => run((p) => p.look('strikeThrough'))}>Strikethrough</MenuItemCheckbox>
          <MenuItem icon={<PnxCode />} secondaryContent={keyHint(['Ctrl', 'E'])} disabled={!here.picked} onClick={() => run((p) => p.code())}>Code in a line</MenuItem>
        </MenuList></MenuPopover>
      </Menu>
    </>
  );

  return (
    <div className={s.wrap}>
      <div
        ref={root}
        className="pnx-doc"
        contentEditable
        suppressContentEditableWarning
        role="textbox"
        aria-multiline="true"
        aria-label={title}
        spellCheck
        dir="auto"
        onKeyDown={onKey}
        onClick={onClick}
        onInput={() => {
          const p = page.current!;
          p.tidy();
          if (!p.shortcut()) changed();
          readSlash();
        }}
        onBlur={() => setSlash(null)}
        onFocus={look}
        onPaste={(e) => {
          e.preventDefault();
          const pic = Array.from(e.clipboardData.files).find((f) => f.type.startsWith('image/'));
          if (pic && !e.clipboardData.getData('text/plain')) void addPicture(pic);
          else page.current!.paste(e.clipboardData.getData('text/html'), e.clipboardData.getData('text/plain'));
        }}
        onDrop={(e) => {
          const pic = Array.from(e.dataTransfer.files).find((f) => f.type.startsWith('image/'));
          // Words dragged about arrive as a browser's own HTML; cut and paste does the same cleanly.
          e.preventDefault();
          e.stopPropagation();
          if (pic) void addPicture(pic);
        }}
      />
      {islands.map((i, n) => createPortal(
        <div onDoubleClick={() => setDrawing({ md: i.md, was: i.el })} title="Double-click to change it"><MarkdownMessage text={i.md} /></div>, i.el, `${n}-${i.md.length}`,
      ))}
      {bar && createPortal(tools, bar)}
      {note && createPortal(<SavedNote state={live.state} />, note)}
      {problems && createPortal(
        <>
          <LiveProblem state={live.state} why={live.why} onRetry={() => { live.touch(); void live.save(); }} onMine={() => void settleIt(true)} onTheirs={() => void settleIt(false)} />
          {trouble && <MessageBar intent="error" role="alert"><MessageBarBody>{trouble}</MessageBarBody><MessageBarActions><Button size="small" onClick={() => setTrouble('')}>OK</Button></MessageBarActions></MessageBar>}
        </>, problems)}
      <input ref={files} type="file" accept="image/*" hidden aria-label="Choose a picture" onChange={(e) => { void addPicture(e.target.files?.[0]); e.target.value = ''; }} />
      {slash && shown.length > 0 && createPortal(
        <div className={mergeClasses(s.slash, 'pnx-reply-in')} role="listbox" aria-label="Insert" style={slash.up ? { left: slash.x, bottom: slash.y } : { left: slash.x, top: slash.y }}>
          {shown.map((t, i) => (
            <button
              key={t.label} type="button" role="option" aria-selected={i === slash.at} className={mergeClasses(s.pick, i === slash.at && s.picked)}
              ref={i === slash.at ? (x) => x?.scrollIntoView?.({ block: 'nearest' }) : undefined}
              onMouseDown={(e) => e.preventDefault()} onMouseEnter={() => setSlash({ ...slash, at: i })} onClick={() => choose(i)}
            >
              {t.icon}<span>{t.label}</span>{t.hint && <span className={s.hint}>{t.hint}</span>}
            </button>
          ))}
        </div>, root.current?.closest('.fui-FluentProvider') ?? document.body)}
      {linking && (
        <Popover open onOpenChange={(_, d) => !d.open && setLinking(null)} trapFocus positioning={{ target: { getBoundingClientRect: () => new DOMRect(linking.x, linking.y, 1, 1) }, position: 'below', align: 'start' }}>
          <PopoverSurface style={{ padding: 0 }}>
            <form className={s.linkBox} onSubmit={(e) => { e.preventDefault(); const u = linking.url.trim(); setLinking(null); run((p) => p.link(u)); }}>
              <Input autoFocus size="small" placeholder="Paste a link" aria-label="Link address" value={linking.url} onChange={(_, d) => setLinking({ ...linking, url: d.value })} />
              <Button size="small" appearance="primary" type="submit" disabled={!linking.url.trim()}>Save</Button>
              {here.link !== null && <Button size="small" onClick={() => { setLinking(null); run((p) => p.link('')); }}>Remove</Button>}
            </form>
          </PopoverSurface>
        </Popover>
      )}
      {drawing && (
        <Dialog open onOpenChange={(_, d) => !d.open && setDrawing(null)}>
          <DialogSurface><DialogBody>
            <DialogTitle>{drawing.was ? 'Change this part' : 'Diagram'}</DialogTitle>
            <DialogContent>
              <Textarea className={s.area} resize="vertical" aria-label="Written as Markdown" value={drawing.md} onChange={(_, d) => setDrawing({ ...drawing, md: d.value })} />
            </DialogContent>
            <DialogActions>
              <Button onClick={() => setDrawing(null)}>Cancel</Button>
              {drawing.was && <Button onClick={() => { const { was } = drawing; setDrawing(null); act(() => was!.remove()); }}>Delete</Button>}
              <Button appearance="primary" disabled={!drawing.md.trim()} onClick={() => {
                const { md, was } = drawing;
                setDrawing(null);
                act((p) => { if (was) { was.dataset.island = md; } else p.island(md); });
              }}>{drawing.was ? 'Save' : 'Add'}</Button>
            </DialogActions>
          </DialogBody></DialogSurface>
        </Dialog>
      )}
    </div>
  );
}
