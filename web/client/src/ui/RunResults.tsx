import { useEffect, useState } from 'react';
import { AlertTriangle, Download, Eye, FileText, Loader2, Play, RefreshCw, Wrench } from 'lucide-react';
import type { PrimnoxClient } from '../client';
import {
  SandboxError,
  blobFor,
  fixMessage,
  prettyBytes,
  runBlocks,
  type RunFile,
  type RunResult,
} from '../sandbox/sandbox';

type BlockState =
  | { kind: 'loading' }
  | { kind: 'missing' }
  | { kind: 'running' }
  | { kind: 'done'; result: RunResult }
  | { kind: 'error'; message: string };

/* One run per block per page: React's dev double-effects and a quick remount
   must not make (and bill) the same files twice. */
const inFlight = new Map<string, Promise<RunResult>>();

export function download(file: RunFile) {
  const url = URL.createObjectURL(blobFor(file.b64, file.mime));
  const a = document.createElement('a');
  a.href = url;
  a.download = file.name.split('/').pop() ?? file.name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function canPreview(f: RunFile): boolean {
  if (f.preview) return true;
  return (
    f.mime.startsWith('image/') ||
    f.mime === 'application/pdf' ||
    f.mime.startsWith('text/') ||
    f.mime === 'application/json'
  );
}

export function RunResults({
  client,
  turnId,
  text,
  autoRun,
  onOpen,
  onFix,
}: {
  client: PrimnoxClient;
  turnId: string;
  text: string | undefined;
  /** the reply finished in this session, so its blocks run without asking */
  autoRun: boolean;
  onOpen: (file: RunFile) => void;
  onFix: (message: string) => void;
}) {
  const blocks = runBlocks(text);
  if (!client.sandboxEnabled || blocks.length === 0) return null;
  return (
    <div className="mt-3 flex flex-col gap-2">
      {blocks.map((b) => (
        <Block
          key={b.index}
          client={client}
          turnId={turnId}
          index={b.index}
          code={b.code}
          autoRun={autoRun}
          onOpen={onOpen}
          onFix={onFix}
        />
      ))}
      <p className="font-mono text-[10.5px] text-on-surface-variant">
        Made in a sandbox and kept only in this browser. Primnox doesn't keep your files.
      </p>
    </div>
  );
}

function Block({
  client,
  turnId,
  index,
  code,
  autoRun,
  onOpen,
  onFix,
}: {
  client: PrimnoxClient;
  turnId: string;
  index: number;
  code: string;
  autoRun: boolean;
  onOpen: (file: RunFile) => void;
  onFix: (message: string) => void;
}) {
  const [state, setState] = useState<BlockState>({ kind: 'loading' });
  const key = `${turnId}:${index}`;

  const run = async () => {
    setState({ kind: 'running' });
    let p = inFlight.get(key);
    if (!p) {
      p = client.runBlock(turnId, index, code);
      inFlight.set(key, p);
      p.finally(() => inFlight.delete(key)).catch(() => undefined);
    }
    try {
      setState({ kind: 'done', result: await p });
    } catch (e) {
      setState({ kind: 'error', message: e instanceof SandboxError ? e.message : String(e) });
    }
  };

  useEffect(() => {
    let live = true;
    void client.cachedRun(turnId, index).then((cached) => {
      if (!live) return;
      if (cached) setState({ kind: 'done', result: cached });
      else if (autoRun || inFlight.has(key)) void run();
      else setState({ kind: 'missing' });
    });
    return () => {
      live = false;
    };
    // run/code are stable for a given turn and block
  }, [client, turnId, index]); // eslint-disable-line react-hooks/exhaustive-deps

  const box = 'rounded-md border border-on-surface/[0.09] bg-surface/60 px-3 py-2.5';

  if (state.kind === 'loading') return null;
  if (state.kind === 'running') {
    return (
      <div className={`${box} flex items-center gap-2 text-[12.5px] text-on-surface-variant`} role="status">
        <Loader2 size={14} className="px-spin" /> Making your files…
      </div>
    );
  }
  if (state.kind === 'missing') {
    return (
      <div className={`${box} flex items-center justify-between gap-3 text-[12.5px] text-on-surface-variant`}>
        <span>This reply made files on another device or before this browser kept them.</span>
        <button className="px-interactive flex shrink-0 items-center gap-1.5 px-2.5 py-1 text-on-surface" onClick={run}>
          <Play size={12} /> Make again
        </button>
      </div>
    );
  }
  if (state.kind === 'error') {
    return (
      <div className={`${box} text-[12.5px]`} role="alert">
        <div className="flex items-center gap-2 text-error">
          <AlertTriangle size={14} /> {state.message}
        </div>
        <button className="px-interactive mt-2 flex items-center gap-1.5 px-2.5 py-1" onClick={run}>
          <RefreshCw size={12} /> Try again
        </button>
      </div>
    );
  }

  const r = state.result;
  const failed = !r.ok || r.files.length === 0;
  return (
    <div className="flex flex-col gap-2">
      {r.files.map((f) => (
        <div key={f.name} className={`${box} flex items-center gap-3`}>
          <FileText size={16} className="shrink-0 text-on-surface-variant" />
          <div className="min-w-[5rem] flex-1">
            <div className="truncate text-[13px] text-on-surface" title={f.name}>
              {f.name}
            </div>
            <div className="font-mono text-[10.5px] text-on-surface-variant">{prettyBytes(f.bytes)}</div>
          </div>
          {canPreview(f) && (
            <button
              className="px-interactive flex items-center gap-1.5 px-2.5 py-1 text-[12px]"
              onClick={() => onOpen(f)}
              aria-label={`Open ${f.name}`}
            >
              <Eye size={12} /> <span className="hidden lg:inline">Open</span>
            </button>
          )}
          <button
            className="px-interactive flex items-center gap-1.5 px-2.5 py-1 text-[12px]"
            onClick={() => download(f)}
            aria-label={`Download ${f.name}`}
          >
            <Download size={12} /> <span className="hidden lg:inline">Download</span>
          </button>
        </div>
      ))}
      {failed && (
        <div className={`${box} text-[12.5px]`} role="alert">
          <div className="flex items-center gap-2 text-error">
            <AlertTriangle size={14} />
            {r.timed_out
              ? 'The code ran past the 60-second limit.'
              : r.ok
                ? 'The code finished without making any files.'
                : 'The code failed.'}
          </div>
          {r.stderr && (
            <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-on-surface-variant">
              {r.stderr.slice(-2000)}
            </pre>
          )}
          <button
            className="px-interactive mt-2 flex items-center gap-1.5 px-2.5 py-1"
            onClick={() => onFix(fixMessage(r))}
          >
            <Wrench size={12} /> Fix it
          </button>
        </div>
      )}
      {!failed && r.stdout.trim() && (
        <div className="font-mono text-[11px] text-on-surface-variant">{r.stdout.trim().split('\n').pop()}</div>
      )}
    </div>
  );
}
