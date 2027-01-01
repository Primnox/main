/* The script in a reply that makes files, between <make-files> tags: taken out of what the person reads, and run when the reply is whole
 * (web/backend.ts). As artifacts are (artifacts.ts): in the reply's own words, so every model can do it, whatever its provider's tools. */
import told from '../../../../web/machine/prompt.txt?raw';

/** Added to the system prompt of a chat that keeps files. */
export const FILES_PROMPT = `\n${told.trim()}\n`;

const OPEN = '<make-files>';
const CLOSE = '</make-files>';

/* DeepSeek now and then writes it as a call in its own notation, bars and all, and the person read the whole script and got no file (1 of 4 tries at one
 * request, 2026-12-31). The desktop reads that too (backend tools/runtime.py). It is turned into the tags above. */
const DS = '[｜|]+\\s*DSML\\s*[｜|]+\\s*';
const CALLS = `${DS}(?:function_calls|tool_calls|calls)\\s*>`;
const INVOKE = `<${DS}invoke\\s+name="make[-_]files"[^<>]*>\\s*`;
const THEIR_OPEN = new RegExp(`(?:<${CALLS}\\s*)?${INVOKE}<${DS}parameter[^<>]*>`, 'i');
const THEIR_CLOSE = new RegExp(`</${DS}parameter\\s*>\\s*</${DS}invoke\\s*>`, 'i');
const THEIR_END = new RegExp(`\\s*</${CALLS}`, 'i');
/** The end of a piece that may still become one of these. */
const UNSURE_OPEN = new RegExp(`</?(?:[｜|]+\\s*(?:D(?:S(?:M(?:L[^<>]*)?)?)?)?)?$|(?:<${CALLS}\\s*(?:${INVOKE})?|${INVOKE})(?:<[^<>]*)?$`, 'i');
const UNSURE_CLOSE = new RegExp(`</?(?:[｜|]+\\s*(?:D(?:S(?:M(?:L[^<>]*)?)?)?)?)?$|</${DS}parameter\\s*>\\s*(?:<[^<>]*)?$`, 'i');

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
      this.buf = this.inside === null ? this.buf.replace(THEIR_OPEN, OPEN) : this.buf.replace(THEIR_CLOSE, CLOSE);
      const over = this.inside === null ? THEIR_END.exec(this.buf) : null;
      if (over && !this.buf.slice(0, over.index).includes(OPEN)) {
        shown += this.buf.slice(0, over.index);
        this.buf = this.buf.slice(over.index + over[0].length);
        this.eatBreak = true;
        continue;
      }
      const token = this.inside === null ? OPEN : CLOSE;
      const at = this.buf.toLowerCase().indexOf(token);
      const unsure = at < 0 ? this.buf.search(this.inside === null ? UNSURE_OPEN : UNSURE_CLOSE) : -1;
      const upTo = at >= 0 ? at : unsure >= 0 ? unsure : this.buf.length - tail(this.buf, token);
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
      if (new RegExp(`^</${DS}parameter\\s*>`, 'i').test(this.buf)) this.scripts.push(bare(this.inside));
      else this.cut = true;
      this.inside = null;
      this.buf = '';
      return '';
    }
    const rest = this.eatBreak ? '' : this.buf.replace(new RegExp(`</?${DS}[^<>]*>?`, 'gi'), '');
    this.buf = '';
    return rest;
  }
}

/** Which of the chat's files a script names. Only those are given to it. */
export const namedIn = <T extends { name: string }>(code: string, files: T[], plain: (name: string) => string): T[] =>
  files.filter((f, i) => (code.includes(plain(f.name)) || code.includes(f.name) || /\b(?:glob|listdir|iterdir|scandir)\b/.test(code)) && files.findIndex((g) => g.name === f.name) === i);
