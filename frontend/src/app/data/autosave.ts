/* Autosave for the lesson canvas: notes and their positions.
 *
 * A change is queued, not sent. Changes to the same note inside the debounce
 * window are sent once, with the latest version. A save that fails keeps the
 * change, retries after a short wait, and only then says it has failed; a
 * later change tries again. The learner's own copy on screen is never
 * replaced by the server's answer, so a failed save loses nothing.
 */

export type SaveStatus = 'saved' | 'saving' | 'retrying' | 'failed';

export type AutosaveOptions<T extends { id: string }> = {
  /** Sends a batch. Resolves when the server has kept it; rejects otherwise. */
  save: (items: T[]) => Promise<void>;
  onStatus?: (status: SaveStatus) => void;
  /** How long to wait after the last change before sending. */
  delayMs?: number;
  /** Waits between attempts after a failure. Its length is the number of retries. */
  retryMs?: number[];
};

export type Autosaver<T extends { id: string }> = {
  queue: (item: T) => void;
  /** Sends whatever is waiting now, without the debounce. */
  flush: () => Promise<void>;
  /** Forgets one note (it was deleted). Resolves once no save already on its way still carries it. */
  drop: (id: string) => Promise<void>;
  /** Drops everything waiting (the lesson was closed). */
  cancel: () => void;
  pending: () => number;
};

const DEFAULT_DELAY_MS = 600;
const DEFAULT_RETRY_MS = [1000, 3000, 8000];

export function createAutosaver<T extends { id: string }>(opts: AutosaveOptions<T>): Autosaver<T> {
  const delayMs = opts.delayMs ?? DEFAULT_DELAY_MS;
  const retryMs = opts.retryMs ?? DEFAULT_RETRY_MS;
  let waiting = new Map<string, T>();
  let timer: ReturnType<typeof setTimeout> | null = null;
  let attempt = 0;
  let running: Promise<void> | null = null;

  const report = (status: SaveStatus) => opts.onStatus?.(status);

  const clearTimer = () => {
    if (timer !== null) clearTimeout(timer);
    timer = null;
  };

  const schedule = (ms: number) => {
    clearTimer();
    timer = setTimeout(() => { timer = null; void run(); }, ms);
  };

  async function run(): Promise<void> {
    if (running) return running;
    if (waiting.size === 0) return;
    const batch = [...waiting.values()];
    waiting = new Map();
    report('saving');
    running = opts.save(batch)
      .then(() => {
        attempt = 0;
        running = null;
        if (waiting.size > 0) schedule(delayMs);
        else report('saved');
      })
      .catch(() => {
        running = null;
        // Keep each change unless a newer one for the same note is already waiting.
        for (const item of batch) if (!waiting.has(item.id)) waiting.set(item.id, item);
        if (attempt < retryMs.length) {
          report('retrying');
          schedule(retryMs[attempt]);
          attempt += 1;
        } else {
          report('failed');
        }
      });
    return running;
  }

  return {
    queue(item) {
      waiting.set(item.id, item);
      // A new change starts a fresh round of attempts.
      attempt = 0;
      schedule(delayMs);
    },
    async flush() {
      clearTimer();
      await run();
    },
    async drop(id) {
      waiting.delete(id);
      if (running) await running;
      // A save that failed meanwhile put it back among what is waiting.
      waiting.delete(id);
      if (waiting.size === 0 && !running) {
        clearTimer();
        attempt = 0;
        report('saved');
      }
    },
    cancel() {
      clearTimer();
      waiting = new Map();
      attempt = 0;
    },
    pending: () => waiting.size,
  };
}
