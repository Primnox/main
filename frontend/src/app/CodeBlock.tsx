import { useState } from 'react';
import { Highlight, Prism, type PrismTheme } from 'prism-react-renderer';
import { Button, Caption1, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { Checkmark20Regular, Copy20Regular } from '@fluentui/react-icons';
import { LANGUAGE_ALIASES } from '../lib/prism-languages';

const useStyles = makeStyles({
  // The reference renders code as a titled panel with a Copy affordance and a
  // line-number gutter, not as a bare <pre>.
  card: {
    margin: `${tokens.spacingVerticalM} 0`,
    borderRadius: tokens.borderRadiusXLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground3,
    overflow: 'hidden',
  },
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS} ${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  lang: { flex: 1, color: tokens.colorNeutralForeground3, textTransform: 'lowercase' },
  pre: {
    margin: 0,
    padding: `${tokens.spacingVerticalM} 0`,
    overflowX: 'auto',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    backgroundColor: 'transparent',
  },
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
export function CodeBlock({ language, code }: { language: string; code: string }) {
  const styles = useStyles();
  const [copied, setCopied] = useState(false);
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
      <div className={styles.bar}>
        <Caption1 className={styles.lang}>{language || 'code'}</Caption1>
        <Tooltip content={copied ? 'Copied' : 'Copy code'} relationship="label">
          <Button
            appearance="subtle"
            size="small"
            icon={copied ? <Checkmark20Regular /> : <Copy20Regular />}
            onClick={copy}
            aria-label="Copy code"
          />
        </Tooltip>
      </div>
      <Highlight prism={Prism} theme={THEME} code={code} language={known ? grammar : 'plain'}>
        {({ tokens: lines, getLineProps, getTokenProps }) => {
          const numbered = lines.length > 1;
          return (
            <pre className={styles.pre}>
              <code>
                {lines.map((line, i) => {
                  const { className: _lineClass, ...lineProps } = getLineProps({ line });
                  return (
                    <div key={i} {...lineProps} className={styles.line}>
                      {numbered && (
                        <span className={styles.gutter} aria-hidden="true">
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
    </div>
  );
}
