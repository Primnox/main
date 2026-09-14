import { useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Body1,
  Body1Strong,
  Button,
  Caption1,
  Link,
  Subtitle1,
  Subtitle2,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Tooltip,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { CheckmarkRegular, CopyRegular } from '@fluentui/react-icons';
import { slugForHeading } from '@primnox/ui';
import { DiagramBlock } from './DiagramBlock';

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column' },
  h1: { marginTop: tokens.spacingVerticalXL, marginBottom: tokens.spacingVerticalS, ':first-child': { marginTop: 0 } },
  h2: { marginTop: tokens.spacingVerticalL, marginBottom: tokens.spacingVerticalXS, ':first-child': { marginTop: 0 } },
  h3: { marginTop: tokens.spacingVerticalM, marginBottom: tokens.spacingVerticalXXS, ':first-child': { marginTop: 0 } },
  p: { marginTop: 0, marginBottom: tokens.spacingVerticalM, ':last-child': { marginBottom: 0 } },
  list: {
    marginTop: 0,
    marginBottom: tokens.spacingVerticalM,
    paddingLeft: tokens.spacingHorizontalXXL,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXXS,
  },
  li: { lineHeight: tokens.lineHeightBase300 },
  quote: {
    margin: `${tokens.spacingVerticalM} 0`,
    paddingLeft: tokens.spacingHorizontalM,
    borderLeft: `${tokens.strokeWidthThick} solid ${tokens.colorNeutralStroke2}`,
    color: tokens.colorNeutralForeground2,
  },
  inlineCode: {
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    padding: `1px ${tokens.spacingHorizontalXS}`,
    borderRadius: tokens.borderRadiusSmall,
    backgroundColor: tokens.colorNeutralBackground3,
  },
  // The reference renders code as a titled panel with a Copy affordance, not
  // as a bare <pre> — the language strip is what makes it read as a card.
  codeCard: {
    margin: `${tokens.spacingVerticalM} 0`,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground3,
    overflow: 'hidden',
  },
  codeBar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS} ${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  codeLang: { flex: 1, color: tokens.colorNeutralForeground3, textTransform: 'lowercase' },
  pre: {
    margin: 0,
    padding: tokens.spacingHorizontalM,
    overflowX: 'auto',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
  },
  tableWrap: { margin: `${tokens.spacingVerticalM} 0`, overflowX: 'auto' },
  hr: {
    border: 'none',
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    margin: `${tokens.spacingVerticalL} 0`,
  },
});

function CodeBlock({ language, code }: { language: string; code: string }) {
  const styles = useStyles();
  const [copied, setCopied] = useState(false);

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
    <div className={styles.codeCard}>
      <div className={styles.codeBar}>
        <Caption1 className={styles.codeLang}>{language || 'code'}</Caption1>
        <Tooltip content={copied ? 'Copied' : 'Copy code'} relationship="label">
          <Button
            appearance="subtle"
            size="small"
            icon={copied ? <CheckmarkRegular /> : <CopyRegular />}
            onClick={copy}
            aria-label="Copy code"
          />
        </Tooltip>
      </div>
      <pre className={styles.pre}>
        <code>{code}</code>
      </pre>
    </div>
  );
}

/* react-markdown hands heading children as React nodes; the id has to be
 * derived from the visible text, matching extractOutline's plain-string view
 * of the same heading. */
function textOf(node: React.ReactNode): string {
  if (node == null || typeof node === 'boolean') return '';
  if (typeof node === 'string' || typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(textOf).join('');
  if (typeof node === 'object' && 'props' in (node as any)) return textOf((node as any).props?.children);
  return '';
}

/* Assistant replies arrive as markdown — headings, fenced code, lists, tables.
 * Rendering them as preformatted text was why a structured answer looked like
 * a wall of plain text. This maps each markdown node onto the Fluent type ramp
 * and real Table components, so the richness comes from what the model
 * actually sent rather than from mock panels.
 */
export function MarkdownMessage({ text, turnId, streaming = false }: { text: string; turnId?: string; streaming?: boolean }) {
  const styles = useStyles();

  /* Ids come from the heading's own text, exactly as extractOutline derives
     them — so the two agree without either one counting. Anything positional
     here drifts the moment React re-renders the markdown. */
  const headingId = (children: React.ReactNode) =>
    turnId ? slugForHeading(turnId, textOf(children)) : undefined;

  return (
    <div className={styles.root}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          h1: ({ children }) => <Subtitle1 as="h1" block id={headingId(children)} className={styles.h1}>{children}</Subtitle1>,
          h2: ({ children }) => <Subtitle2 as="h2" block id={headingId(children)} className={styles.h2}>{children}</Subtitle2>,
          h3: ({ children }) => <Body1Strong as="h3" block id={headingId(children)} className={styles.h3}>{children}</Body1Strong>,
          h4: ({ children }) => <Body1Strong as="h4" block className={styles.h3}>{children}</Body1Strong>,
          p: ({ children }) => <Body1 as="p" block className={styles.p}>{children}</Body1>,
          ul: ({ children }) => <ul className={styles.list}>{children}</ul>,
          ol: ({ children }) => <ol className={styles.list}>{children}</ol>,
          li: ({ children }) => (
            <li className={styles.li}>
              <Body1>{children}</Body1>
            </li>
          ),
          blockquote: ({ children }) => <div className={styles.quote}>{children}</div>,
          hr: () => <hr className={styles.hr} />,
          a: ({ children, href }) => (
            <Link href={href} target="_blank" rel="noreferrer">
              {children}
            </Link>
          ),
          table: ({ children }) => (
            <div className={styles.tableWrap}>
              <Table size="small">{children}</Table>
            </div>
          ),
          thead: ({ children }) => <TableHeader>{children}</TableHeader>,
          tbody: ({ children }) => <TableBody>{children}</TableBody>,
          tr: ({ children }) => <TableRow>{children}</TableRow>,
          th: ({ children }) => <TableHeaderCell>{children}</TableHeaderCell>,
          td: ({ children }) => <TableCell>{children}</TableCell>,
          code: ({ inline, className, children }) => {
            const code = String(children).replace(/\n$/, '');
            if (inline) return <code className={styles.inlineCode}>{children}</code>;
            const language = /language-(\w+)/.exec(className ?? '')?.[1] ?? '';
            if (language === 'mermaid') return <DiagramBlock source={code} streaming={streaming} />;
            return <CodeBlock language={language} code={code} />;
          },
          // react-markdown wraps fenced code in <pre><code>; CodeBlock already
          // renders its own <pre>, so this one must not nest another.
          pre: ({ children }) => <>{children}</>,
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}
