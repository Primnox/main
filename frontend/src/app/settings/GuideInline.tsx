import { useEffect, useState } from 'react';
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  Caption1,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxBook } from '@primnox/ui';
import { api, type Guide } from '../../lib/crs';
import { IS_WEB } from '../../lib/platform';
import { joinSoftBreaks } from '../../lib/softBreaks';
import { MarkdownMessage } from '../MarkdownMessage';

const useStyles = makeStyles({
  root: {
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    marginTop: tokens.spacingVerticalS,
  },
  panel: { maxWidth: '68ch', paddingBottom: tokens.spacingVerticalM },
  note: { color: tokens.colorNeutralForeground3 },
  head: { display: 'flex', flexDirection: 'column', gap: '2px', paddingBlock: tokens.spacingVerticalS, textAlign: 'left' },
});

/* A guide, opened where the question is asked.
 *
 * Guides ship with the backend as markdown, because everything they describe
 * is state on this machine. Each is attached to the control it explains —
 * routing's under the route map, "something stopped working" under the
 * providers — since nobody leaves a half-finished task to go find a Help tab.
 *
 * The body is fetched on first open, not on mount: most sessions never expand
 * any of them, and paying for every body on each settings open is what makes
 * a panel feel slow.
 */
/* Guides ship with the desktop backend, so Primnox Web has none to open. */
export function GuideInline(props: { slug: string; label: string; summary?: string }) {
  return IS_WEB ? null : <GuideInlineBody {...props} />;
}

function GuideInlineBody({ slug, label, summary }: { slug: string; label: string; summary?: string }) {
  const styles = useStyles();
  const [open, setOpen] = useState(false);
  const [guide, setGuide] = useState<Guide | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!open || guide) return;
    let live = true;
    api
      .guide(slug)
      .then((g) => live && setGuide(g))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [open, guide, slug]);

  return (
    <Accordion
      collapsible
      className={styles.root}
      openItems={open ? ['guide'] : []}
      onToggle={(_, d) => setOpen(d.openItems.includes('guide'))}
    >
      <AccordionItem value="guide">
        <AccordionHeader size="small" icon={<PnxBook />}>
          {summary ? (
            <span className={styles.head}>
              {label}
              <Caption1 className={styles.note}>{summary}</Caption1>
            </span>
          ) : (
            label
          )}
        </AccordionHeader>
        <AccordionPanel className={styles.panel}>
          {failed ? (
            <Caption1 className={styles.note}>
              The guide didn't load. Guides ship with the backend, so this usually means it isn't running.
            </Caption1>
          ) : guide ? (
            // The disclosure header already names the guide, so its own
            // top-level title is dropped rather than printed twice.
            <MarkdownMessage text={joinSoftBreaks(guide.body.replace(/^#\s[^\n]*\n/, ''))} />
          ) : (
            <GooSpinner size="tiny" />
          )}
        </AccordionPanel>
      </AccordionItem>
    </Accordion>
  );
}
