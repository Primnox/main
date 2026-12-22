/* What running some code came to, in words. The rows said "node (safe tier) · network: offline · workspace only
 * · limits: 300s, 1024MB" and, in a reopened chat, "node run · finished · exit 0 · bubblewrap" (2026-12-22). What
 * the sandbox allowed is still one press away, and on the row itself for whoever points at it. */
const WHAT: Record<string, string> = { python: 'Python code', node: 'JavaScript', shell: 'a command' };
const what = (runtime: string) => WHAT[runtime] ?? `${runtime} code`;
const first = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
const DONE = new Set(['completed', 'destroyed', 'finished']);

type Changes = { created: string[]; modified: string[]; deleted: string[] } | null | undefined;
const files = (n: number) => `${n} files`;

/** One run: "Ran JavaScript, made deck.pptx". */
export function runSaid(runtime: string, status: string, changes?: Changes): string {
  if (DONE.has(status)) {
    const [made, changed] = [changes?.created ?? [], changes?.modified ?? []];
    const after = made.length ? `, made ${made.length === 1 ? made[0] : files(made.length)}` : changed.length ? `, changed ${changed.length === 1 ? changed[0] : files(changed.length)}` : '';
    return `Ran ${what(runtime)}${after}`;
  }
  if (status === 'running' || status === 'queued' || status === 'created') return `Running ${what(runtime)}…`;
  if (status === 'cancelled') return `${first(what(runtime))} was stopped`;
  if (/time/.test(status)) return `${first(what(runtime))} took too long and was stopped`;
  return `${first(what(runtime))} stopped with an error`;
}

export type PastRun = { id: string; runtime: string; status: string; exit_code: number | null; backend: string | null };

/** The runs of a finished reply, as few lines as say it. The steps above already tell of what worked, so with
 *  them only an ending that failed is worth a line, and one that ran outside the sandbox always is. */
export function pastRuns(runs: readonly PastRun[], stepsTold: boolean): { key: string; text: string; failed: boolean; detail: string }[] {
  const out: { key: string; text: string; failed: boolean; detail: string }[] = [];
  const last = runs[runs.length - 1];
  for (const run of runs) {
    const failed = !DONE.has(run.status);
    const open = run.backend === 'unsandboxed';
    if (!open && (failed ? run !== last : stepsTold)) continue;
    const text = `${runSaid(run.runtime, run.status)}${open ? ', outside the sandbox' : ''}`;
    if (out.some((o) => o.text === text)) continue;
    out.push({ key: run.id, text, failed, detail: [run.exit_code != null ? `Exit code ${run.exit_code}` : '', run.backend ?? ''].filter(Boolean).join(', ') });
  }
  return out;
}
