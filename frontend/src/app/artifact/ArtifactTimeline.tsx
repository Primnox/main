import { useEffect, useRef, useState } from 'react';
import { Button, Caption1, Caption1Strong, Tooltip, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { PnxDismiss } from '@primnox/ui';
import type { ArtifactVersionInfo } from '../../lib/crs';
import { ArtifactThumb } from '../ArtifactThumb';

const WIDE = 168;
const TALL = 104;

const useStyles = makeStyles({
  root: {
    flex: 'none',
    margin: '0 8px',
    padding: `${tokens.spacingVerticalS} 0 ${tokens.spacingVerticalM}`,
    borderRadius: '16px',
    border: '1px solid var(--pnx-edge, rgba(255,255,255,.07))',
    backgroundColor: tokens.colorNeutralBackground1,
    backgroundImage: 'var(--pnx-glass)',
    boxShadow: 'var(--pnx-lit)',
  },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, padding: `0 ${tokens.spacingHorizontalS} ${tokens.spacingVerticalXS} ${tokens.spacingHorizontalL}` },
  title: { flex: 1, fontWeight: tokens.fontWeightSemibold },
  strip: {
    display: 'flex', gap: tokens.spacingHorizontalM, overflowX: 'auto', scrollbarWidth: 'thin',
    padding: `4px ${tokens.spacingHorizontalL}`, scrollPaddingInline: '24px', listStyleType: 'none', margin: 0,
  },
  one: {
    display: 'flex', flexDirection: 'column', gap: '4px', width: `${WIDE}px`, flex: 'none', padding: 0, textAlign: 'left',
    background: 'none', border: 'none', color: 'inherit', font: 'inherit', cursor: 'pointer', borderRadius: '12px', outlineStyle: 'none',
  },
  // A grid, so the thumbnail inside is a box: as inline text it could not round its corners.
  picture: { display: 'grid', height: `${TALL}px`, borderRadius: '12px', transition: 'box-shadow 160ms' },
  hoverable: { ':hover': { boxShadow: `0 0 0 2px ${tokens.colorNeutralStroke1Hover}` } },
  here: { boxShadow: '0 0 0 2px var(--pnx-main, #8e95e1)' },
  line: { display: 'flex', justifyContent: 'space-between', gap: tokens.spacingHorizontalS, paddingInline: '2px' },
  what: { color: tokens.colorNeutralForeground3, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', paddingInline: '2px' },
  when: { color: tokens.colorNeutralForeground3, whiteSpace: 'nowrap' },
});

/** "just now", "5 min ago", "3 h ago", then the day. */
export function since(ms: number, now = Date.now()): string {
  const s = Math.max(0, (now - ms) / 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  // With the year when it isn't this one: a version from last December read
  // "3 Dec", the same as one from this December.
  const sameYear = new Date(ms).getFullYear() === new Date(now).getFullYear();
  return new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short', ...(sameYear ? {} : { year: 'numeric' }) }).format(ms);
}

/** What made a version, in words a person would use. */
export function whatHappened(v: ArtifactVersionInfo): string {
  const s = v.summary ?? '';
  if (s === 'edited by you') return 'Changed by you';
  if (s === 'duplicated') return 'Copied';
  const back = /^restored (?:version |v)(\d+)$/.exec(s);
  if (back) return `Went back to version ${back[1]}`;
  if (v.version === 1 || s === 'created') return 'First version';
  if (!s || s === 'edited' || s === 'rewritten') return 'Changed by Primnox';
  return s.charAt(0).toUpperCase() + s.slice(1);
}

/* A page per version is heavy: one is drawn only once it has come near the strip's window. */
function Picture({ near, ...thumb }: { near: boolean; id: string; kind: string; title: string; version: number }) {
  return near ? <ArtifactThumb {...thumb} width={WIDE} height={TALL} /> : null;
}

/** Every version as a picture, oldest first. Pressing one shows it; the arrows step along. */
export function ArtifactTimeline({ id, kind, title, versions, shown, onPick, onClose }: {
  id: string;
  kind: string;
  title: string;
  versions: ArtifactVersionInfo[];
  shown: number;
  onPick: (version: number) => void;
  onClose: () => void;
}) {
  const s = useStyles();
  const strip = useRef<HTMLDivElement>(null);
  const [near, setNear] = useState<Set<number>>(() => new Set([shown]));
  const list = [...versions].sort((a, b) => a.version - b.version);
  const last = list[list.length - 1]?.version;

  useEffect(() => {
    const el = strip.current;
    if (!el) return undefined;
    const add = (n: number[]) => setNear((was) => (n.every((v) => was.has(v)) ? was : new Set([...was, ...n])));
    if (typeof IntersectionObserver === 'undefined') {
      add(versions.map((v) => v.version));
      return undefined;
    }
    const watch = new IntersectionObserver(
      (all) => add(all.filter((e) => e.isIntersecting).map((e) => Number((e.target as HTMLElement).dataset.version))),
      { root: el, rootMargin: '0px 200px' },
    );
    el.querySelectorAll('[data-version]').forEach((c) => watch.observe(c));
    return () => watch.disconnect();
  }, [versions]);

  // The one being looked at is in sight, including the first time, when it is the last.
  useEffect(() => {
    const el = strip.current?.querySelector<HTMLElement>(`[data-version="${shown}"]`);
    if (el && strip.current) strip.current.scrollLeft = el.offsetLeft - strip.current.offsetLeft - (strip.current.clientWidth - WIDE) / 2;
  }, [shown, versions.length]);

  const step = (by: number) => {
    const at = list.findIndex((v) => v.version === shown);
    const next = list[Math.max(0, Math.min(list.length - 1, at + by))];
    if (!next || next.version === shown) return;
    onPick(next.version);
    strip.current?.querySelector<HTMLElement>(`[data-version="${next.version}"]`)?.focus({ preventScroll: true });
  };

  return (
    <section className={mergeClasses('pnx-flow', s.root)} aria-label="Version timeline">
      <div className={s.head}>
        <span className={s.title}>Timeline</span>
        <Tooltip content="Close the timeline" relationship="label">
          <Button size="small" appearance="subtle" icon={<PnxDismiss />} onClick={onClose} />
        </Tooltip>
      </div>
      <div
        ref={strip}
        className={s.strip}
        role="radiogroup"
        aria-label={`Versions of ${title}`}
        onKeyDown={(e) => {
          const by = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : e.key === 'Home' ? -list.length : e.key === 'End' ? list.length : 0;
          if (!by) return;
          e.preventDefault();
          step(by);
        }}
      >
        {list.map((v) => (
          <button
            key={v.version}
            type="button"
            role="radio"
            data-version={v.version}
            aria-checked={v.version === shown}
            aria-label={`Version ${v.version}${v.version === last ? ', the latest' : ''}. ${whatHappened(v)}, ${since(v.created_at)}`}
            tabIndex={v.version === shown ? 0 : -1}
            className={s.one}
            onClick={() => onPick(v.version)}
          >
            <span className={mergeClasses(s.picture, v.version === shown ? s.here : s.hoverable)}>
              <Picture near={near.has(v.version)} id={id} kind={kind} title={title} version={v.version} />
            </span>
            <span className={s.line}>
              <Caption1Strong>{v.version === last ? 'Now' : `Version ${v.version}`}</Caption1Strong>
              <Caption1 className={s.when}>{since(v.created_at)}</Caption1>
            </span>
            <Caption1 className={s.what}>{whatHappened(v)}</Caption1>
          </button>
        ))}
      </div>
    </section>
  );
}
