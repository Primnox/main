import { useEffect, useMemo, useState } from 'react';
import { Download, X } from 'lucide-react';
import { blobFor, type RunFile } from '../sandbox/sandbox';
import { download } from './RunResults';

/* The file beside the chat, like Claude's artifacts. Office files show the PDF
   the sandbox made from them; the download is still the real file. HTML runs
   in a frame with no origin, so it cannot read this app's storage. */

const MAX_ROWS = 200;

function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = '';
  let quoted = false;
  for (let i = 0; i < text.length && rows.length < MAX_ROWS; i++) {
    const c = text[i];
    if (quoted) {
      if (c === '"' && text[i + 1] === '"') {
        cell += '"';
        i++;
      } else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') {
      row.push(cell);
      cell = '';
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++;
      row.push(cell);
      rows.push(row);
      row = [];
      cell = '';
    } else cell += c;
  }
  if ((cell || row.length) && rows.length < MAX_ROWS) rows.push([...row, cell]);
  return rows;
}

export function FilePanel({ file, onClose }: { file: RunFile; onClose: () => void }) {
  const shown = file.preview ?? { mime: file.mime, b64: file.b64 };
  /* Made and released in one effect: a URL made in render and revoked in an
     effect cleanup dies when React re-runs effects (Strict Mode, remounts). */
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    const u = URL.createObjectURL(blobFor(shown.b64, shown.mime));
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [shown.b64, shown.mime]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  const text = useMemo(() => {
    if (!(shown.mime.startsWith('text/') || shown.mime === 'application/json')) return null;
    try {
      return new TextDecoder().decode(Uint8Array.from(atob(shown.b64), (c) => c.charCodeAt(0)));
    } catch {
      return null;
    }
  }, [shown.b64, shown.mime]);

  let body: JSX.Element;
  if (!url) {
    body = <div />;
  } else if (shown.mime === 'application/pdf') {
    body = <iframe title={file.name} src={url} className="h-full w-full border-0 bg-white" />;
  } else if (shown.mime.startsWith('image/')) {
    body = (
      <div className="flex h-full items-start justify-center overflow-auto p-4">
        <img src={url} alt={file.name} className="max-w-full" />
      </div>
    );
  } else if (shown.mime === 'text/html' && text !== null) {
    body = <iframe title={file.name} sandbox="allow-scripts" srcDoc={text} className="h-full w-full border-0 bg-white" />;
  } else if (shown.mime === 'text/csv' && text !== null) {
    const rows = parseCsv(text);
    body = (
      <div className="h-full overflow-auto p-3">
        <table className="w-full border-collapse font-mono text-[11.5px]">
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className={i === 0 ? 'font-semibold' : ''}>
                {r.map((c, j) => (
                  <td key={j} className="border border-on-surface/[0.09] px-2 py-1 align-top">
                    {c}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        {rows.length >= MAX_ROWS && (
          <p className="mt-2 text-[11px] text-on-surface-variant">First {MAX_ROWS} rows. Download for the rest.</p>
        )}
      </div>
    );
  } else if (text !== null) {
    body = <pre className="h-full overflow-auto whitespace-pre-wrap p-4 font-mono text-[12px]">{text}</pre>;
  } else {
    body = (
      <div className="p-6 text-[13px] text-on-surface-variant">
        There is no preview for this kind of file. Download it to open it.
      </div>
    );
  }

  return (
    <aside
      aria-label={`File: ${file.name}`}
      className="relative z-10 flex h-full w-[min(560px,45vw)] shrink-0 flex-col border-l border-on-surface/[0.07] bg-surface"
    >
      <header className="flex h-14 shrink-0 items-center gap-2 border-b border-on-surface/[0.07] px-4">
        <div className="min-w-0 flex-1 truncate text-[13px] font-medium" title={file.name}>
          {file.name}
        </div>
        {file.preview && <span className="font-mono text-[10.5px] text-on-surface-variant">preview</span>}
        <button className="px-interactive p-1.5" onClick={() => download(file)} aria-label={`Download ${file.name}`}>
          <Download size={14} />
        </button>
        <button className="px-interactive p-1.5" onClick={onClose} aria-label="Close file">
          <X size={14} />
        </button>
      </header>
      <div className="min-h-0 flex-1">{body}</div>
    </aside>
  );
}
