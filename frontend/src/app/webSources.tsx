/* Links in a reply to pages Primnox searched or opened get a quiet mark and a
 * preview on hover or focus: the site, the title, what the search said, and
 * whether Primnox actually opened it (tracker 1.15). A link to anywhere else
 * stays an ordinary link: nothing is claimed about a page Primnox never saw.
 */
import { createContext, useContext } from 'react';
import { Caption1, Link, Text, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { GlobeRegular } from '@fluentui/react-icons';

export type WebSource = { title: string; url: string; snippet?: string; opened: boolean };

/** One address, however a reply writes it: scheme, "www.", a trailing slash,
 *  a #fragment and tracking parameters don't make it another page. */
export function sourceKey(url: string): string | null {
  let u: URL;
  try {
    u = new URL(url);
  } catch {
    return null;
  }
  if (u.protocol !== 'http:' && u.protocol !== 'https:') return null;
  for (const k of [...u.searchParams.keys()]) if (/^(utm_|fbclid$|gclid$|ref$)/i.test(k)) u.searchParams.delete(k);
  const host = u.hostname.toLowerCase().replace(/^www\./, '');
  const path = u.pathname.replace(/\/+$/, '');
  const q = u.searchParams.toString();
  return `${host}${path}${q ? `?${q}` : ''}`;
}

/** The site's name as it reads in an address bar. */
export function siteOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return url;
  }
}

export function sourceIndex(links: WebSource[]): Map<string, WebSource> {
  const m = new Map<string, WebSource>();
  for (const l of links) {
    const k = sourceKey(l.url);
    if (!k) continue;
    const prev = m.get(k);
    // An opened page outranks a search result; keep whichever snippet exists.
    if (!prev) m.set(k, l);
    else
      m.set(k, {
        url: prev.url,
        title: prev.title || l.title,
        snippet: prev.snippet || l.snippet,
        opened: prev.opened || l.opened,
      });
  }
  return m;
}

export const WebSourcesContext = createContext<Map<string, WebSource>>(new Map());

export function useWebSource(href: string | undefined): WebSource | undefined {
  const index = useContext(WebSourcesContext);
  const k = href ? sourceKey(href) : null;
  return k ? index.get(k) : undefined;
}


const useSourceStyles = makeStyles({
  /* The quiet mark: a dotted underline in the palette's tint, not a badge. */
  marked: {
    textDecorationLine: 'underline',
    textDecorationStyle: 'dotted',
    textDecorationColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 70%, transparent)',
    textUnderlineOffset: '3px',
  },
  card: { display: 'flex', flexDirection: 'column', gap: '4px', maxWidth: '320px', padding: '2px 0' },
  site: { display: 'flex', alignItems: 'center', gap: '6px', color: tokens.colorNeutralForeground3 },
  title: { fontWeight: tokens.fontWeightSemibold },
  snippet: {
    color: tokens.colorNeutralForeground2,
    display: '-webkit-box',
    WebkitLineClamp: 4,
    WebkitBoxOrient: 'vertical',
    overflow: 'hidden',
  },
  how: { color: tokens.colorNeutralForeground3, fontStyle: 'italic' },
});

/** A link in a reply: previewed when it is one of the conversation's sources. */
export function SourceLink({ href, children }: { href?: string; children: React.ReactNode }) {
  const s = useSourceStyles();
  const source = useWebSource(href);
  const link = (
    <Link href={href} target="_blank" rel="noreferrer" className={source ? s.marked : undefined}>
      {children}
    </Link>
  );
  if (!source) return link;
  const snippet = source.snippet?.trim();
  return (
    <Tooltip
      relationship="description"
      withArrow
      positioning="above-start"
      content={
        <span className={`pnx-pop ${s.card}`}>
          <Caption1 className={s.site}>
            <GlobeRegular fontSize={12} aria-hidden />
            {siteOf(source.url)}
          </Caption1>
          {source.title && <Text size={300} className={s.title}>{source.title}</Text>}
          {snippet && <Caption1 className={s.snippet}>{snippet}</Caption1>}
          <Caption1 className={s.how}>{source.opened ? 'Primnox opened this page.' : 'From a web search; Primnox did not open it.'}</Caption1>
        </span>
      }
    >
      {link}
    </Tooltip>
  );
}
