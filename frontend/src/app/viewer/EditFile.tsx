import { useCallback, useEffect, useImperativeHandle, useRef, useState, type Ref } from 'react';
import { Button, Caption1, MessageBar, MessageBarActions, MessageBarBody, ToggleButton, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { GooSpinner, PnxUndo } from '@primnox/ui';
import { api, errorText } from '../../lib/crs';
import { PicturesIn } from '../../lib/assetUrl';
import { OfficeEdit, Refused, type Look } from '../../web/office/edit';
import { keyHint } from '../shortcuts';
import { DocViewer } from './DocViewer';
import { Editing, pickedIn } from './EditText';
import { SheetViewer } from './SheetViewer';
import { SlideViewer } from './SlideViewer';
import { failed } from '../../lib/notice';

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', height: '100%', minHeight: 0, gap: tokens.spacingVerticalS, containerType: 'inline-size' },
  bar: { flex: 'none', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '4px' },
  gap: { width: '1px', height: '20px', margin: '0 4px', backgroundColor: tokens.colorNeutralStroke2 },
  said: { flex: '1 1 80px', minWidth: 0, paddingLeft: '4px', color: tokens.colorNeutralForeground3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap',
    // On a phone the buttons need the line, and Save being there says it isn't saved.
    '@container (max-width: 480px)': { opacity: 0, paddingLeft: 0, flexBasis: 0 } },
  // What Excel will work out is worth a line of its own there.
  late: { '@container (max-width: 480px)': { opacity: 1, flexBasis: '100%', order: 1 } },
  letter: { minWidth: '32px', fontWeight: 600, fontFamily: 'Georgia, "Times New Roman", serif' },
  mirror: { transform: 'scaleX(-1)' },
  body: { flex: 1, minHeight: 0 },
  center: { display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', gap: tokens.spacingHorizontalS },
});

const KINDS: Record<string, OfficeEdit['kind']> = { docx: 'docx', docm: 'docx', dotx: 'docx', xlsx: 'xlsx', xlsm: 'xlsx', xltx: 'xlsx', pptx: 'pptx', pptm: 'pptx', potx: 'pptx', ppsx: 'pptx', csv: 'csv', tsv: 'csv' };
/** What a file is edited as, or undefined when it can only be read. */
export const editKind = (name: string): OfficeEdit['kind'] | undefined => KINDS[name.split('.').pop()!.toLowerCase()];

function download(bytes: Uint8Array, name: string) {
  const url = URL.createObjectURL(new Blob([bytes as unknown as BlobPart]));
  const a = Object.assign(document.createElement('a'), { href: url, download: name });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30_000);
}

/** Keep what was typed, then go on. False when it couldn't be kept, and the editor says why. */
export type Keeper = { keep: () => Promise<boolean> };

/** A Word, Excel, PowerPoint or CSV file to change by hand. Every save is a version, so nothing is lost by it. */
export function EditFile({ id, name, onDone, keeper }: { id: string; name: string; /** `saved` is the newest version's id, or null when nothing changed. */ onDone: (saved: string | null) => void; keeper?: Ref<Keeper> }) {
  const s = useStyles();
  const root = useRef<HTMLDivElement>(null);
  const [edit, setEdit] = useState<OfficeEdit | null>(null);
  const [, draw] = useState(0);
  const [error, setError] = useState<string | null>(null);
  /** The copy that couldn't be saved, to download instead. */
  const [stuck, setStuck] = useState<Uint8Array | null>(null);
  const [busy, setBusy] = useState(false);
  const open = useRef<OfficeEdit | null>(null);
  const left = useRef(false);

  useEffect(() => {
    let live = true;
    let off: (() => void) | undefined;
    void (async () => {
      const r = await fetch(api.assetUrl(id));
      if (!r.ok) throw new Error('This file couldn’t be opened. Try again.');
      const it = await OfficeEdit.open(editKind(name)!, new Uint8Array(await r.arrayBuffer()), name);
      if (!live) return it.close();
      off = it.watch(() => draw((n) => n + 1));
      open.current = it;
      setEdit(it);
    })().catch((e) => live && setError(errorText(e, 'This file couldn’t be opened for editing.')));
    return () => {
      live = false;
      off?.();
      const it = open.current;
      open.current = null;
      // Another file was opened over this one: what was typed is kept, as a version.
      if (it?.dirty && !left.current) void it.save().then((b) => api.saveEdited(id, b, name)).catch(failed(`Your changes to ${name} were not saved.`));
      it?.close();
    };
  }, [id, name]);

  const save = useCallback(async (): Promise<string | null | false> => {
    const it = open.current;
    if (!it) return null;
    if (it.settle && !(await it.settle())) return false;
    if (!it.dirty) return null;
    setBusy(true);
    setError(null);
    let bytes: Uint8Array | null = null;
    try {
      bytes = await it.save();
      const made = await api.saveEdited(id, bytes, name);
      it.kept();
      return made.asset_id;
    } catch (e) {
      setStuck(bytes);
      setError(errorText(e, 'Your changes couldn’t be saved. Try again, or download your copy.'));
      return false;
    } finally {
      setBusy(false);
    }
  }, [id, name]);
  const finish = async () => {
    const saved = await save();
    if (saved === false) return;
    left.current = true;
    onDone(saved);
  };
  useImperativeHandle(keeper, () => ({ keep: async () => {
    const ok = (await save()) !== false;
    if (ok) left.current = true;
    return ok;
  } }), [save]);

  /** One change; what it can't do, it says. */
  const run = (go: () => Promise<unknown> | undefined) => {
    setError(null);
    void Promise.resolve(go()).catch((e) => setError(e instanceof Refused ? e.message : 'That change couldn’t be made. The file is as it was.'));
  };
  const style = (look: Look) => {
    const p = pickedIn(root.current);
    if (edit && p) run(() => edit.format(p.at, p.from, p.to, look));
  };

  if (!edit)
    return error ? (
      <div className={s.root}>
        <MessageBar intent="error" layout="multiline"><MessageBarBody>{error}</MessageBarBody><MessageBarActions><Button size="small" onClick={() => onDone(null)}>Go back</Button></MessageBarActions></MessageBar>
      </div>
    ) : (
      <div className={s.center}><GooSpinner size="tiny" /><Caption1>Opening it for editing…</Caption1></div>
    );

  const { view } = edit;
  const text = view.kind !== 'sheets';
  return (
    <Editing.Provider value={edit}>
      <PicturesIn.Provider value={edit}>
        <div
          ref={root}
          className={s.root}
          data-editing
          onKeyDown={(e) => {
            if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
            const k = e.key.toLowerCase();
            // In the box a cell is typed in, Undo is the browser's until the cell is done.
            if (e.target instanceof HTMLInputElement && k !== 's') return;
            if (k === 'z') run(e.shiftKey ? edit.redo : edit.undo);
            else if (k === 'y') run(edit.redo);
            else if (k === 's') void finish();
            else if (text && (k === 'b' || k === 'i' || k === 'u')) style(k);
            else return;
            e.preventDefault();
            e.stopPropagation();
          }}
        >
          <div className={s.bar} role="toolbar" aria-label="Editing">
            <Tooltip content={`Undo (${keyHint(['Ctrl', 'Z'])})`} relationship="label"><Button appearance="subtle" size="small" icon={<PnxUndo />} disabledFocusable={!edit.canUndo} onClick={() => run(edit.undo)} /></Tooltip>
            <Tooltip content={`Redo (${keyHint(['Ctrl', 'Y'])})`} relationship="label"><Button appearance="subtle" size="small" icon={<PnxUndo className={s.mirror} />} disabledFocusable={!edit.canRedo} onClick={() => run(edit.redo)} /></Tooltip>
            {text && <span className={s.gap} aria-hidden="true" />}
            {text && ([['b', 'Bold', { fontWeight: 700 }], ['i', 'Italic', { fontStyle: 'italic' }], ['u', 'Underline', { textDecoration: 'underline' }]] as const).map(([k, label, look]) => (
              <Tooltip key={k} content={`${label} (${keyHint(['Ctrl', k.toUpperCase()])})`} relationship="label">
                {/* The words stay selected: a press would take the selection with it. */}
                <ToggleButton appearance="subtle" size="small" checked={false} className={s.letter} onMouseDown={(e) => e.preventDefault()} onClick={() => style(k)}><span style={look}>{label[0]}</span></ToggleButton>
              </Tooltip>
            ))}
            <Caption1 className={mergeClasses(s.said, !!edit.late && s.late)} role="status">
              {edit.late ? `${edit.late} ${edit.late === 1 ? 'formula updates' : 'formulas update'} when you open it in Excel` : edit.dirty ? 'Not saved yet' : text ? 'Click any words to change them' : 'Click a cell and type'}
            </Caption1>
            <Button appearance="subtle" size="small" disabled={busy} onClick={() => { left.current = true; onDone(null); }}>{edit.dirty ? 'Discard' : 'Cancel'}</Button>
            <Button appearance="primary" size="small" disabled={busy} onMouseDown={(e) => e.preventDefault()} onClick={() => void finish()}>{busy ? 'Saving…' : 'Save'}</Button>
          </div>
          {error && (
            <MessageBar intent="warning" layout="multiline">
              <MessageBarBody>{error}</MessageBarBody>
              <MessageBarActions>
                {stuck && <Button size="small" onClick={() => download(stuck, name)}>Download my copy</Button>}
                <Button size="small" appearance="transparent" onClick={() => { setError(null); setStuck(null); }}>Dismiss</Button>
              </MessageBarActions>
            </MessageBar>
          )}
          <div className={mergeClasses(s.body)}>
            {view.kind === 'document' ? <DocViewer blocks={view.blocks} assetId={id} cut={view.cut} /> : view.kind === 'slides' ? <SlideViewer deck={view} assetId={id} name={name} onRefused={run} /> : <SheetViewer sheets={view.sheets} onRefused={run} />}
          </div>
        </div>
      </PicturesIn.Provider>
    </Editing.Provider>
  );
}

