import { useEffect, useRef, useState } from 'react';
import { Highlight, Prism, type PrismTheme } from 'prism-react-renderer';
import { Button, Caption1, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxCheck20, PnxChevronDown16, PnxChevronUp16, PnxCopy20 } from '@primnox/ui';
import { LANGUAGE_ALIASES } from '../lib/prism-languages';

/* Blocks longer than FOLD_AT lines open folded, showing that many lines.
   Folded height equals the threshold on purpose: a block streaming in grows
   to it and then stops, rather than shrinking the moment it crosses over. */
export const FOLD_AT = 24;
const FOLD_TO = FOLD_AT;

/** A line of code. At the text's own 27px a function of twenty lines filled the window. */
const LINE = 'calc(21px * var(--pnx-text, 1))';

const useStyles = makeStyles({
  // The reference renders code as a titled panel with a Copy affordance and a
  // line-number gutter, not as a bare <pre>.
  card: {
    margin: '0 0 16px',
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    // One plane up from the canvas the transcript sits on (Background3), so
    // the block separates by surface, as DESIGN.md's planes do, not by its
    // hairline alone. The bar is one plane further up.
    backgroundColor: tokens.colorNeutralBackground2,
    overflow: 'hidden',
    position: 'relative',
  },
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS} ${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
  },
  lang: { flex: 1, color: tokens.colorNeutralForeground3, textTransform: 'lowercase' },
  pre: {
    margin: 0,
    padding: `${tokens.spacingVerticalM} 0`,
    overflowX: 'auto',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: 'calc(13.5px * var(--pnx-text, 1))',
    lineHeight: LINE,
    backgroundColor: 'transparent',
    ':focus-visible': { outline: `2px solid ${tokens.colorBrandStroke1}`, outlineOffset: '-2px' },
  },
  /* The table the lines are rows of, said outright. In a plain inline <code> the browser makes one up around them,
     and Chromium then puts lines that arrive several at a time in the wrong place: of four new ones only the last
     joined it, and the other three stood in a row to its left (seen 2026-12-30 on a nine-line Java reply). */
  lines: { display: 'table' },
  line: { display: 'table-row' },
  gutter: {
    display: 'table-cell',
    minWidth: '2.5em',
    paddingLeft: tokens.spacingHorizontalM,
    paddingRight: tokens.spacingHorizontalM,
    textAlign: 'right',
    color: tokens.colorNeutralForeground4,
    userSelect: 'none',
  },
  content: { display: 'table-cell', paddingRight: tokens.spacingHorizontalL, whiteSpace: 'pre' },
  contentNoGutter: { paddingLeft: tokens.spacingHorizontalM },
  /* A long block is cut to its first lines with a fade, so a 300-line file
     doesn't bury the reply around it. The fade is the block's own surface. */
  /* Opening and closing ease on the shared out curve rather than snapping. */
  pre_motion: {
    transitionProperty: 'max-height',
    transitionDuration: '420ms',
    transitionTimingFunction: 'var(--pnx-ease-out)',
    '@media (prefers-reduced-motion: reduce)': { transitionDuration: '0ms' },
  },
  folded: { maxHeight: `calc(${FOLD_TO} * ${LINE} + 2 * ${tokens.spacingVerticalM})`, overflowY: 'hidden' },
  fade: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    display: 'flex',
    justifyContent: 'center',
    alignItems: 'flex-end',
    height: '72px',
    paddingBottom: tokens.spacingVerticalS,
    backgroundImage: `linear-gradient(to bottom, transparent, ${tokens.colorNeutralBackground2} 70%)`,
  },
  unfold: { display: 'flex', justifyContent: 'center', gap: tokens.spacingHorizontalS, padding: `${tokens.spacingVerticalXS} 0 ${tokens.spacingVerticalS}` },
});

/* Token colours from the Fluent palette, as CSS variables, so the same theme
   reads correctly in light and dark without a second definition. */
const THEME: PrismTheme = {
  plain: { color: tokens.colorNeutralForeground1, backgroundColor: 'transparent' },
  styles: [
    { types: ['comment', 'prolog', 'doctype', 'cdata'], style: { color: tokens.colorNeutralForeground3, fontStyle: 'italic' } },
    { types: ['keyword', 'selector', 'important', 'atrule'], style: { color: tokens.colorBrandForeground1 } },
    { types: ['string', 'char', 'attr-value', 'regex', 'inserted'], style: { color: tokens.colorPaletteLightGreenForeground2 } },
    { types: ['number', 'boolean', 'constant', 'symbol'], style: { color: tokens.colorPalettePeachForeground2 } },
    { types: ['function', 'function-variable'], style: { color: tokens.colorPaletteMarigoldForeground2 } },
    { types: ['class-name', 'builtin', 'namespace', 'tag'], style: { color: tokens.colorPaletteTealForeground2 } },
    { types: ['attr-name', 'property', 'variable'], style: { color: tokens.colorPaletteBerryForeground2 } },
    { types: ['operator', 'punctuation', 'entity', 'url'], style: { color: tokens.colorNeutralForeground2 } },
    { types: ['deleted'], style: { color: tokens.colorPaletteRedForeground2 } },
  ],
};

/* A fenced code block: highlighted, numbered, copyable.
 *
 * An unknown language renders as plain text rather than guessing a grammar —
 * a wrong grammar colours code confidently and misleadingly. One-line blocks
 * drop the gutter, since a lone "1" says nothing.
 */
export function CodeBlock({ language, code, whole = false }: { language: string; code: string; /** A file opened to be read: never folded. */ whole?: boolean }) {
  const styles = useStyles();
  const [copied, setCopied] = useState(false);
  const lineCount = code.split('\n').length;
  const foldable = !whole && lineCount > FOLD_AT;
  const [open, setOpen] = useState(false);
  const folded = foldable && !open;
  const preRef = useRef<HTMLPreElement | null>(null);
  // A line that runs past the edge: Tab reaches the block, so the arrow keys can move it. Only then, or every
  // short block in a chat would be one more stop on the way.
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const pre = preRef.current;
    if (!pre) return;
    const look = () => setWide(pre.scrollWidth > pre.clientWidth + 1);
    look();
    if (typeof ResizeObserver === 'undefined') return;
    const watch = new ResizeObserver(look);
    watch.observe(pre);
    return () => watch.disconnect();
  }, [code]);
  const still = () => typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

  /* max-height can't animate to or from "none", so each move runs between
     measured pixel heights and lets go of the limit once it lands — a block
     still streaming can then keep growing. */
  const unfold = () => {
    const pre = preRef.current;
    setOpen(true);
    if (!pre || still()) return;
    pre.style.maxHeight = `${pre.getBoundingClientRect().height}px`;
    requestAnimationFrame(() => {
      pre.style.maxHeight = `${pre.scrollHeight}px`;
      const done = () => { pre.style.maxHeight = ''; pre.removeEventListener('transitionend', done); };
      pre.addEventListener('transitionend', done);
    });
  };
  const fold = () => {
    const pre = preRef.current;
    if (!pre || still()) { setOpen(false); return; }
    // Pin the open height, fold underneath it, then let go: the height eases
    // from the pinned pixels down to the folded class's own limit.
    pre.style.maxHeight = `${pre.scrollHeight}px`;
    void pre.offsetHeight;
    setOpen(false);
    requestAnimationFrame(() => { pre.style.maxHeight = ''; });
  };
  const requested = language.toLowerCase();
  const grammar = LANGUAGE_ALIASES[requested] ?? requested;
  const known = !!grammar && !!Prism.languages[grammar];

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard is permission-gated and throws when denied; the block is
      // still selectable by hand, so a failed copy is not worth an error state.
    }
  };

  return (
    <div className={styles.card}>
      <div className={styles.bar} data-print-skip>
        <Caption1 className={styles.lang}>{language || 'code'}</Caption1>
        <Tooltip content={copied ? 'Copied' : 'Copy code'} relationship="label">
          <Button
            appearance="subtle"
            size="small"
            icon={copied ? <PnxCheck20 className="pnx-pop" /> : <PnxCopy20 />}
            onClick={copy}
            aria-label="Copy code"
          />
        </Tooltip>
      </div>
      <Highlight prism={Prism} theme={THEME} code={code} language={known ? grammar : 'plain'}>
        {({ tokens: lines, getLineProps, getTokenProps }) => {
          const numbered = lines.length > 1;
          return (
            <pre
              ref={preRef}
              {...(wide && { tabIndex: 0, role: 'group', 'aria-label': `${language || 'Code'}, wider than the chat` })}
              className={mergeClasses(styles.pre, foldable && styles.pre_motion, folded && styles.folded)}
            >
              <code className={styles.lines}>
                {lines.map((line, i) => {
                  const { className: _lineClass, ...lineProps } = getLineProps({ line });
                  return (
                    <div key={i} {...lineProps} className={styles.line}>
                      {numbered && (
                        <span className={styles.gutter} aria-hidden="true" data-print-skip>
                          {i + 1}
                        </span>
                      )}
                      <span className={mergeClasses(styles.content, !numbered && styles.contentNoGutter)}>
                        {line.map((token, j) => {
                          const { className: _tokenClass, ...tokenProps } = getTokenProps({ token });
                          return <span key={j} {...tokenProps} />;
                        })}
                      </span>
                    </div>
                  );
                })}
              </code>
            </pre>
          );
        }}
      </Highlight>
      {folded ? (
        <div className={styles.fade}>
          <Button size="small" appearance="secondary" shape="circular" icon={<PnxChevronDown16 />} onClick={unfold}>
            Show all {lineCount} lines
          </Button>
        </div>
      ) : (
        foldable && (
          <div className={styles.unfold}>
            <Button size="small" appearance="subtle" icon={<PnxChevronUp16 />} onClick={fold}>
              Show less
            </Button>
            {/* A long block's copy button is far above by now. */}
            <Button size="small" appearance="subtle" icon={copied ? <PnxCheck20 /> : <PnxCopy20 />} onClick={copy}>
              {copied ? 'Copied' : 'Copy code'}
            </Button>
          </div>
        )
      )}
    </div>
  );
}
