/* The script in a reply that makes files, between <make-files> tags: taken out of what the person reads, and run when the reply is whole
 * (web/backend.ts). As artifacts are (artifacts.ts): in the reply's own words, so every model can do it, whatever its provider's tools. */
import told from '../../../../web/machine/prompt.txt?raw';

/** Added to the system prompt of a chat that keeps files. */
export const FILES_PROMPT = `\n${told.trim()}\n`;

const OPEN = '<make-files>';
const CLOSE = '</make-files>';

/** The longest end of `s` that could be the start of `token`. */
function tail(s: string, token: string): number {
  const low = s.toLowerCase();
  for (let n = Math.min(token.length - 1, s.length); n > 0; n--) if (token.startsWith(low.slice(-n))) return n;
  return 0;
}

/** Without the code fence a model puts around it, inside the tags. */
const bare = (code: string) => code.replace(/^\s*```[\w+-]*[ \t]*\r?\n/, '').replace(/\r?\n[ \t]*```\s*$/, '').replace(/^\r?\n/, '').trimEnd();

export class ScriptStream {
  private buf = '';
  private inside: string | null = null;
  /** The line break after the closing tag goes with it, also when it comes in the next piece. */
  private eatBreak = false;
  /** Whole scripts, in the order they came. */
  readonly scripts: string[] = [];
  /** The reply ended in the middle of one. */
  cut = false;

  constructor(private onOpen?: () => void) {}

  /** What may be shown now. */
  push(chunk: string): string {
    this.buf += chunk;
    let shown = '';
    for (;;) {
      if (this.eatBreak) {
        if (/^[ \t]*\r?$/.test(this.buf)) return shown;
        this.buf = this.buf.replace(/^[ \t]*\r?\n/, '');
        this.eatBreak = false;
      }
      const token = this.inside === null ? OPEN : CLOSE;
      const at = this.buf.toLowerCase().indexOf(token);
      const upTo = at < 0 ? this.buf.length - tail(this.buf, token) : at;
      const before = this.buf.slice(0, upTo);
      this.buf = this.buf.slice(at < 0 ? upTo : at + token.length);
      if (this.inside === null) shown += before;
      else this.inside += before;
      if (at < 0) return shown;
      if (this.inside === null) {
        this.inside = '';
        this.onOpen?.();
      } else {
        this.scripts.push(bare(this.inside));
        this.inside = null;
        this.eatBreak = true;
      }
    }
  }

  /** The reply ended: what was held back is shown. A script without its end isn't run: half of one makes half a file. */
  end(): string {
    if (this.inside !== null) {
      this.cut = true;
      this.inside = null;
      this.buf = '';
      return '';
    }
    const rest = this.eatBreak ? '' : this.buf;
    this.buf = '';
    return rest;
  }
}

/** Which of the chat's files a script names. Only those are given to it. */
export const namedIn = <T extends { name: string }>(code: string, files: T[], plain: (name: string) => string): T[] =>
  files.filter((f, i) => (code.includes(plain(f.name)) || code.includes(f.name) || /\b(?:glob|listdir|iterdir|scandir)\b/.test(code)) && files.findIndex((g) => g.name === f.name) === i);
