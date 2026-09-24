import { useState } from 'react';
import {
  Body1Strong, Button, Caption1, Card, Link, MessageBar, MessageBarActions,
  MessageBarBody, MessageBarTitle, Spinner, Tooltip, makeStyles, mergeClasses, tokens,
} from '@fluentui/react-components';
import {
  ArrowDownload20Regular, CheckmarkCircle16Filled, DocumentPdf20Regular,
  FastForward20Regular, Warning16Filled,
} from '@fluentui/react-icons';
import { DeckStage, SlideView, useDeckPlayer } from './DeckStage';
import type { SceneSlide } from './scene';

export type DeckStatus =
  | 'planning' | 'building' | 'checking' | 'fixing'
  | 'done' | 'problems' | 'stopped' | 'failed';

export interface OutlineItem { title: string; layout: string }
export interface OpenProblem { slide: number; detail: string }

const useStyles = makeStyles({
  card: {
    width: '100%',
    maxWidth: '680px',
    rowGap: tokens.spacingVerticalM,
    padding: tokens.spacingHorizontalL,
  },
  header: {
    display: 'flex',
    alignItems: 'baseline',
    justifyContent: 'space-between',
    columnGap: tokens.spacingHorizontalM,
    flexWrap: 'wrap',
    rowGap: tokens.spacingVerticalXXS,
  },
  meta: { color: tokens.colorNeutralForeground3 },
  statusRow: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    minHeight: '32px',
    columnGap: tokens.spacingHorizontalS,
  },
  status: {
    display: 'flex',
    alignItems: 'center',
    columnGap: tokens.spacingHorizontalS,
    color: tokens.colorNeutralForeground2,
    minWidth: 0,
  },
  statusText: { overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  ok: { color: tokens.colorStatusSuccessForeground1, flexShrink: 0 },
  warn: { color: tokens.colorStatusWarningForeground1, flexShrink: 0 },
  strip: {
    display: 'flex',
    columnGap: tokens.spacingHorizontalS,
    overflowX: 'auto',
    scrollSnapType: 'x mandatory',
    paddingBottom: tokens.spacingVerticalXXS,
  },
  thumb: {
    flexShrink: 0,
    width: '72px',
    height: '41px',
    borderRadius: tokens.borderRadiusMedium,
    overflow: 'hidden',
    scrollSnapAlign: 'start',
    position: 'relative',
    padding: 0,
    border: 'none',
    backgroundColor: 'transparent',
    cursor: 'default',
    outlineOffset: '2px',
  },
  thumbButton: { cursor: 'pointer' },
  thumbViewing: { boxShadow: `0 0 0 2px ${tokens.colorBrandStroke1}` },
  pending: {
    width: '100%',
    height: '100%',
    boxSizing: 'border-box',
    border: `1px dashed ${tokens.colorNeutralStroke1}`,
    borderRadius: tokens.borderRadiusMedium,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase100,
  },
  building: {
    border: `2px solid ${tokens.colorBrandStroke1}`,
    color: tokens.colorBrandForeground2,
  },
  notBuilt: { opacity: 0.55 },
  footer: {
    display: 'flex',
    alignItems: 'center',
    flexWrap: 'wrap',
    columnGap: tokens.spacingHorizontalS,
    rowGap: tokens.spacingVerticalS,
  },
  footerNote: { color: tokens.colorNeutralForeground3 },
  narrowButton: { flexGrow: 1 },
  problemList: { margin: 0, paddingLeft: tokens.spacingHorizontalL },
});

export function DeckCard({
  topic, themeName, outline, status, finished, current, player, reducedMotion,
  skipped, onSkip, problems, onRetry, narrow,
}: {
  topic: string;
  themeName: string;
  outline: OutlineItem[] | null;
  status: DeckStatus;
  finished: (SceneSlide | undefined)[];
  current: number;
  player: ReturnType<typeof useDeckPlayer>;
  reducedMotion: boolean;
  skipped: boolean;
  onSkip: () => void;
  problems: OpenProblem[];
  onRetry: () => void;
  narrow: boolean;
}) {
  const s = useStyles();
  const total = outline?.length ?? 0;
  const kept = finished.filter(Boolean).length;
  const settled = status === 'done' || status === 'problems' || status === 'stopped';
  const working = !settled && status !== 'failed';
  // Settled, the stage is a viewer: it draws the chosen slide directly, so
  // a reopened deck shows slide 1 with nothing to replay and no timing to get
  // wrong.
  const [picked, setPicked] = useState<number | null>(null);
  const firstKept = finished.findIndex(Boolean);
  const viewing = settled ? (picked !== null && finished[picked] ? picked : firstKept) : null;
  const view = (i: number) => {
    if (finished[i] && settled) setPicked(i);
  };

  let statusNode: React.ReactNode;
  if (status === 'planning') {
    statusNode = <><Spinner size="extra-tiny" /><span className={s.statusText}>Planning {total || 'the'} slides…</span></>;
  } else if (status === 'building' || status === 'checking' || status === 'fixing') {
    const verb = status === 'checking' ? 'checking' : status === 'fixing' ? 'fixing an overflow' : 'writing';
    // Only worth a word when the drawing is visibly hurrying.
    const catching = player.queued > 1 && !skipped && !reducedMotion ? ' · catching up' : '';
    statusNode = (
      <>
        <Spinner size="extra-tiny" />
        <span className={s.statusText}>
          Slide {Math.min(current + 1, total)} of {total} · {verb}{catching}
        </span>
      </>
    );
  } else if (status === 'done') {
    statusNode = <><CheckmarkCircle16Filled className={s.ok} /><span>{total} slides · ready</span></>;
  } else if (status === 'problems') {
    statusNode = <><Warning16Filled className={s.warn} /><span>{total} slides · {problems.length} still {problems.length === 1 ? 'needs' : 'need'} a look</span></>;
  } else if (status === 'stopped') {
    statusNode = <span>Stopped · {kept} of {total} slides kept</span>;
  }

  const canSkip = working && status !== 'planning' && !skipped && !reducedMotion;
  const downloadsReady = settled && kept > 0;

  return (
    <Card className={s.card} aria-label={`Slide deck: ${topic}`}>
      <div className={s.header}>
        <Body1Strong>{topic}</Body1Strong>
        <Caption1 className={s.meta}>PowerPoint and PDF · {themeName} theme</Caption1>
      </div>

      {status === 'failed' ? (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>
            <MessageBarTitle>Couldn’t plan this deck</MessageBarTitle>
            The model’s outline wasn’t usable after 3 tries. Try asking for fewer slides, or switch to a larger model.
          </MessageBarBody>
          <MessageBarActions>
            <Button onClick={onRetry}>Try again</Button>
          </MessageBarActions>
        </MessageBar>
      ) : (
        <>
          <div className={s.statusRow}>
            <div className={s.status} role="status">{statusNode}</div>
            {canSkip && (
              narrow ? (
                <Tooltip content="Skip animation" relationship="label">
                  <Button appearance="subtle" size="small" icon={<FastForward20Regular />} onClick={onSkip} />
                </Tooltip>
              ) : (
                <Button appearance="subtle" size="small" icon={<FastForward20Regular />} onClick={onSkip}>
                  Skip animation
                </Button>
              )
            )}
          </div>

          <DeckStage
            player={player}
            placeholder={status === 'planning' ? 'Planning the outline' : null}
            still={viewing !== null && viewing >= 0 ? finished[viewing] : undefined}
          />

          {outline && (
            <div className={s.strip} role="list" aria-label="Slides">
              {outline.map((item, i) => {
                const slide = finished[i];
                const isBuilding = working && !slide && i === current;
                const notBuilt = status === 'stopped' && !slide;
                const label = `Slide ${i + 1}: ${item.title}${slide ? '' : notBuilt ? ' (not built)' : isBuilding ? ' (building)' : ' (planned)'}`;
                return (
                  <div role="listitem" key={i}>
                    <Tooltip content={label} relationship="label">
                      <button
                        type="button"
                        className={mergeClasses(s.thumb, slide && settled && s.thumbButton,
                                                viewing === i && settled && s.thumbViewing)}
                        aria-disabled={!(slide && settled)}
                        aria-current={viewing === i && settled ? 'true' : undefined}
                        onClick={() => view(i)}
                      >
                        {slide ? (
                          <SlideView slide={slide} width={72} />
                        ) : (
                          <span className={mergeClasses(s.pending, isBuilding && s.building, notBuilt && s.notBuilt)}>
                            {notBuilt ? '—' : i + 1}
                          </span>
                        )}
                      </button>
                    </Tooltip>
                  </div>
                );
              })}
            </div>
          )}

          {status === 'problems' && (
            <MessageBar intent="warning" layout="multiline">
              <MessageBarBody>
                <MessageBarTitle>{problems.length === 1 ? 'One slide' : `${problems.length} slides`} still {problems.length === 1 ? 'needs' : 'need'} a look</MessageBarTitle>
                The fix round didn’t fully clear {problems.length === 1 ? 'it' : 'them'}. The files are ready either way.
                <ul className={s.problemList}>
                  {problems.map((p) => (
                    <li key={p.slide}>
                      <Link as="button" onClick={() => view(p.slide - 1)}>Slide {p.slide}</Link>: {p.detail}
                    </li>
                  ))}
                </ul>
              </MessageBarBody>
            </MessageBar>
          )}

          <div className={s.footer}>
            <Tooltip content={downloadsReady ? 'Download the .pptx' : 'Available when the deck is finished'} relationship="description">
              <Button appearance="primary" icon={<ArrowDownload20Regular />} disabledFocusable={!downloadsReady}
                      className={narrow ? s.narrowButton : undefined}>
                PowerPoint
              </Button>
            </Tooltip>
            <Tooltip content={downloadsReady ? 'Download the PDF' : 'Available when the deck is finished'} relationship="description">
              <Button icon={<DocumentPdf20Regular />} disabledFocusable={!downloadsReady}
                      className={narrow ? s.narrowButton : undefined}>
                PDF
              </Button>
            </Tooltip>
            {status === 'stopped' && (
              <Caption1 className={s.footerNote}>Both files contain the {kept} finished slides.</Caption1>
            )}
          </div>
        </>
      )}
    </Card>
  );
}
