import { useEffect, useRef, useState } from 'react';
import {
  Button,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Input,
  MessageBar,
  MessageBarBody,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../../Dialog';
import { fileKindLabel, formatBytes, SkeletonRows } from '@primnox/ui';
import type { AssetRow } from '../../../lib/crs';
import { errorText } from '../../../lib/crs';

/* Adding course material: the Library's documents a lesson could quote, or a
 * file uploaded straight into the course (it lands in the Library too). */

/* Kinds the backend can read text from (study/material.py UNITS). A picture
   or a recording has nothing for a lesson to quote yet. */
const READABLE = new Set(['pdf', 'pptx', 'docx', 'text', 'code', 'xlsx']);
const ACCEPT = '.pdf,.pptx,.docx,.xlsx,.txt,.md,.csv';

const useStyles = makeStyles({
  surface: { width: 'min(560px, calc(100vw - 32px))' },
  content: { display: 'flex', flexDirection: 'column', rowGap: '12px' },
  list: {
    listStyle: 'none', margin: 0, padding: 0, maxHeight: '340px', overflowY: 'auto',
    border: `1px solid ${tokens.colorNeutralStroke2}`, borderRadius: tokens.borderRadiusMedium,
  },
  row: {
    display: 'flex', alignItems: 'center', columnGap: '12px', padding: '8px 12px',
    borderBottom: `1px solid ${tokens.colorNeutralStroke3}`, ':last-child': { borderBottom: 0 },
  },
  text: { flex: 1, minWidth: 0 },
  name: { fontWeight: tokens.fontWeightSemibold, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  sub: { fontSize: tokens.fontSizeBase200, color: tokens.colorNeutralForeground3 },
  added: { fontSize: tokens.fontSizeBase200, color: tokens.colorNeutralForeground3, flex: 'none' },
  note: { color: tokens.colorNeutralForeground3, padding: '8px 0' },
  file: { display: 'none' },
});

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });

export function StudyMaterialPicker({
  open, attached, load, onAdd, onUpload, onClose,
}: {
  open: boolean;
  /* Asset ids already in the course. */
  attached: string[];
  load: () => Promise<AssetRow[]>;
  onAdd: (assetId: string) => Promise<void>;
  onUpload: (file: File) => Promise<void>;
  onClose: () => void;
}) {
  const s = useStyles();
  const [docs, setDocs] = useState<AssetRow[] | null>(null);
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!open) return;
    setQuery('');
    setError(null);
    setDocs(null);
    load().then(setDocs).catch(() => setDocs([]));
    // Loaded once per opening; the list doesn't change under an open dialog.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const readable = (docs ?? []).filter((d) => READABLE.has(d.kind) && d.status !== 'failed');
  const q = query.trim().toLowerCase();
  const shown = readable.filter((d) => d.original_name.toLowerCase().includes(q));

  const run = async (key: string, work: () => Promise<void>) => {
    setBusy(key);
    setError(null);
    try {
      await work();
      return true;
    } catch (e) {
      setError(errorText(e, 'That couldn’t be added.'));
      return false;
    } finally {
      setBusy(null);
    }
  };

  const upload = async (file: File | undefined) => {
    if (!file) return;
    if (await run('upload', () => onUpload(file))) onClose();
  };

  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className={s.surface}>
        <DialogBody>
          <DialogTitle>Add course material</DialogTitle>
          <DialogContent className={s.content}>
            <Input type="search" value={query} onChange={(_, d) => setQuery(d.value)} placeholder="Find a document"
              aria-label="Find a document" disabled={!readable.length} />
            {docs === null ? (
              <SkeletonRows rows={4} label="Loading your Library…" />
            ) : !docs.length ? (
              <div className={s.note}>Your Library has no documents yet. Upload your syllabus, slides or a textbook PDF.</div>
            ) : !readable.length ? (
              <div className={s.note}>Nothing in your Library has text a lesson could quote. Upload a PDF, slides or a Word file.</div>
            ) : (
              <ul className={s.list} aria-label="Documents in your Library">
                {shown.map((d) => (
                  <li key={d.id} className={s.row}>
                    <div className={s.text}>
                      <div className={s.name} title={d.original_name}>{d.original_name}</div>
                      <div className={s.sub}>
                        {fileKindLabel(d.kind, d.original_name)} · {formatBytes(d.bytes)} · {dateFormat.format(d.created_at)}
                      </div>
                    </div>
                    {attached.includes(d.id) ? (
                      <span className={s.added}>In this course</span>
                    ) : (
                      <Button size="small" aria-label={`Add ${d.original_name}`} disabled={busy !== null}
                        onClick={() => void run(d.id, () => onAdd(d.id))}>
                        {busy === d.id ? 'Adding…' : 'Add'}
                      </Button>
                    )}
                  </li>
                ))}
                {!shown.length && <li className={s.row}><span className={s.note}>No document matches “{query.trim()}”.</span></li>}
              </ul>
            )}
            {error && <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
          </DialogContent>
          <DialogActions>
            <input ref={fileInput} className={s.file} type="file" accept={ACCEPT} aria-label="Upload a file"
              onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ''; }} />
            <Button appearance="secondary" disabled={busy !== null} onClick={() => fileInput.current?.click()}>
              {busy === 'upload' ? 'Uploading…' : 'Upload a file…'}
            </Button>
            <Button appearance="primary" onClick={onClose}>Done</Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
