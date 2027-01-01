/* Where a person's files are made, asked once, before the first goes anywhere: on Primnox's computer, which then sees the script and the files it
 * uses, or in their browser, which nothing leaves. The dialog is web/WhereFiles.tsx. */
export type Where = 'primnox' | 'browser';
/** In the sealed settings, so that the answer holds on every device. */
export const WHERE = 'files.where';

type Question = { said: Promise<Where>; answer: (w: Where) => void };
let question: Question | null = null;
let waiting = 0;
const dialogs = new Set<() => void>();
const tell = () => dialogs.forEach((f) => f());

/** For the dialog: it is there to ask, and hears when it is to. */
export function hearAsking(f: () => void): () => void {
  dialogs.add(f);
  return () => void dialogs.delete(f);
}
export const nowAsking = (): Question | null => question;

/** Null when there is nobody to ask, or the reply was stopped meanwhile. Two replies at once ask one question. */
export async function askWhere(signal?: AbortSignal): Promise<Where | null> {
  if (!dialogs.size || signal?.aborted) return null;
  if (!question) {
    let answer!: (w: Where) => void;
    const said = new Promise<Where>((done) => (answer = done));
    question = { said, answer };
    tell();
  }
  const mine = question;
  waiting++;
  try {
    return await Promise.race([mine.said, new Promise<null>((done) => signal?.addEventListener('abort', () => done(null), { once: true }))]);
  } finally {
    // Answered, or nobody waits for it any more.
    if (!--waiting && question === mine) {
      question = null;
      tell();
    }
  }
}
