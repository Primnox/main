/* Comments on a file, and changes suggested to it, beside the page they are about. */
import { useEffect, useRef, useState } from 'react';
import { Button, Caption1, Menu, MenuItem, MenuList, MenuPopover, MenuTrigger, Switch, Textarea, Tooltip } from '@fluentui/react-components';
import { PnxCheck, PnxDelete, PnxDismiss, PnxMore, PnxSparkle } from '@primnox/ui';
import { wordSteps, type Change, type Picked, type Remark } from '../../lib/remarks';
import './remarks.css';

const when = (at: number) => {
  const d = new Date(at);
  return d.toDateString() === new Date().toDateString() ? d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' }) : d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
};
/** Enter sends and Shift+Enter makes a line, as in the message box. */
function Write({ label, hint, button, autoFocus, onSend }: { label: string; hint: string; button: string; autoFocus?: boolean; onSend: (text: string) => void }) {
  const [text, setText] = useState('');
  const send = () => {
    if (!text.trim()) return;
    onSend(text.trim());
    setText('');
  };
  return (
    <form className="write" onSubmit={(e) => { e.preventDefault(); send(); }}>
      <Textarea
        size="small" resize="none" autoFocus={autoFocus} aria-label={label} placeholder={hint} value={text} rows={text.includes('\n') || text.length > 60 ? 3 : 1} onChange={(_, d) => setText(d.value.slice(0, 4000))}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(); } }}
      />
      {text.trim() && <Button size="small" appearance="primary" type="submit">{button}</Button>}
    </form>
  );
}

export function Remarks({ list, on, about, lost, changes, focusNew, onAbout, onOpen, onAdd, onReply, onDone, onDelete, onAsk, onAccept, onReject, onClose }: {
  list: Remark[];
  /** The one being looked at. */
  on: string | null;
  /** What is chosen in the file: a new comment is about this. */
  about: Picked | null;
  /** Comments whose place is no longer in the file. */
  lost: Set<string>;
  /** Suggested changes, and whether each still has a place to go. */
  changes: { change: Change; fits: boolean }[];
  /** Goes up each time a new comment is asked for. */
  focusNew: number;
  onAbout: (p: null) => void;
  onOpen: (r: Remark) => void;
  onAdd: (text: string) => void;
  onReply: (id: string, text: string) => void;
  onDone: (id: string, done: boolean) => void;
  onDelete: (id: string) => void;
  onAsk?: (list: Remark[]) => void;
  onAccept: (c: Change[]) => void;
  onReject: (c: Change[]) => void;
  onClose: () => void;
}) {
  const [all, setAll] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const open = list.filter((r) => !r.done);
  const shown = all ? list : open;
  useEffect(() => {
    // Only this column: scrollIntoView would move the panel around it too.
    const el = on ? box.current?.querySelector<HTMLElement>(`[data-remark="${on}"]`) : null;
    if (el && box.current) box.current.scrollTop = el.offsetTop - 60;
  }, [on]);
  useEffect(() => { if (focusNew) box.current?.querySelector<HTMLElement>('.new textarea')?.focus({ preventScroll: true }); }, [focusNew]);
  return (
    <div
      className="pnx-remarks pnx-reply-in" role="complementary" aria-label="Comments" ref={box}
      onKeyDown={(e) => { if (e.key === 'Escape' && !e.defaultPrevented) { e.preventDefault(); e.stopPropagation(); onClose(); } }}
    >
      <div className="head">
        <strong>Comments</strong>
        {list.length > open.length && <Switch label="Resolved" checked={all} onChange={(_, d) => setAll(d.checked)} />}
        <Button size="small" appearance="subtle" icon={<PnxDismiss />} aria-label="Close comments" onClick={onClose} />
      </div>
      {changes.length > 0 && (
        <section aria-label="Suggested changes">
          <div className="sub">
            <Caption1>{changes.length === 1 ? '1 suggested change' : `${changes.length} suggested changes`}</Caption1>
            {changes.length > 1 && changes.every((c) => c.fits) && <Button size="small" appearance="transparent" onClick={() => onAccept(changes.map((c) => c.change))}>Accept all</Button>}
          </div>
          {changes.map(({ change: c, fits }) => (
            <div key={`${c.from}-${c.to}`} className="card" role="group" aria-label="Suggested change">
              <p className="diff">{wordSteps(c.was.join('\n\n'), c.now.join('\n\n')).map((w, i) => (w.k === '-' ? <del key={i}>{w.t}</del> : w.k === '+' ? <ins key={i}>{w.t}</ins> : <span key={i}>{w.t}</span>))}</p>
              {!fits && <Caption1 className="quiet">The document has changed here since, so this no longer has a place to go.</Caption1>}
              <div className="row">
                <Button size="small" appearance="primary" disabled={!fits} onClick={() => onAccept([c])}>Accept</Button>
                <Button size="small" appearance="subtle" onClick={() => onReject([c])}>Reject</Button>
              </div>
            </div>
          ))}
        </section>
      )}
      <div className="card new">
        {about && <span className="about"><span>{about.label}</span><button type="button" aria-label="Comment on the whole file instead" onClick={() => onAbout(null)}><PnxDismiss fontSize={12} /></button></span>}
        <Write label="New comment" hint={about ? 'Comment on this' : 'Comment on this file'} button="Comment" onSend={onAdd} />
      </div>
      {shown.map((r) => (
        <div key={r.id} data-remark={r.id} className={`card${on === r.id ? ' on' : ''}${r.done ? ' done' : ''}`} role="group" aria-label={`Comment: ${r.text.slice(0, 60)}`}>
          <div className="row">
            {r.place ? <button type="button" className="about" title="Show where this is" disabled={lost.has(r.id)} onClick={() => onOpen(r)}><span>{r.label}</span></button> : <Caption1 className="quiet">The whole file</Caption1>}
            <span className="grow" />
            <Tooltip content={r.done ? 'Open again' : 'Resolve'} relationship="label"><Button size="small" appearance="subtle" icon={<PnxCheck />} aria-label={r.done ? 'Open again' : 'Resolve'} aria-pressed={!!r.done} onClick={() => onDone(r.id, !r.done)} /></Tooltip>
            <Menu positioning="below-end">
              <MenuTrigger disableButtonEnhancement><Button size="small" appearance="subtle" icon={<PnxMore />} aria-label="More for this comment" /></MenuTrigger>
              <MenuPopover><MenuList>
                {onAsk && <MenuItem icon={<PnxSparkle />} onClick={() => onAsk([r])}>Ask Primnox to do this</MenuItem>}
                <MenuItem icon={<PnxDelete />} onClick={() => onDelete(r.id)}>Delete</MenuItem>
              </MenuList></MenuPopover>
            </Menu>
          </div>
          {lost.has(r.id) && <Caption1 className="quiet">What this was about is no longer in the file.</Caption1>}
          <p>{r.text}</p>
          <Caption1 className="quiet">{when(r.at)}</Caption1>
          {r.replies.map((x, i) => <div key={i} className="reply"><p>{x.text}</p><Caption1 className="quiet">{when(x.at)}</Caption1></div>)}
          {!r.done && <Write label="Reply" hint="Reply" button="Reply" onSend={(t) => onReply(r.id, t)} />}
        </div>
      ))}
      {!shown.length && !changes.length && <Caption1 className="quiet none">{list.length ? 'Everything here is resolved.' : 'No comments yet. Choose a part of the file to comment on that part.'}</Caption1>}
      {onAsk && open.length > 1 && <Button size="small" icon={<PnxSparkle />} onClick={() => onAsk(open)}>Ask Primnox to do all of these</Button>}
    </div>
  );
}
