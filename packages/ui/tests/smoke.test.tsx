/* Every exported component, mounted once with minimal valid props.
 *
 * Deliberately shallow. It asserts almost nothing about what a component
 * renders — its job is to catch the two failures the extraction could
 * plausibly have introduced across the whole surface at once: an import that
 * no longer resolves now the files moved, and a hook-order violation that
 * only shows up when the component actually mounts. Neither is visible to a
 * typechecker, and until now neither was visible at all.
 *
 * Imports come through the package barrel rather than by file path, so a
 * component missing from `src/index.ts` fails here too. That is the surface
 * both apps actually consume.
 */
import { describe, expect, it, vi } from 'vitest';
import { render } from '@testing-library/react';
import type { ReactElement } from 'react';
import {
  CardLinesSkeleton,
  ConversationSkeleton,
  RailListSkeleton,
  FluentRail,
  FluentTitleBar,
  GooSpinner,
  QueuedLoader,
  GatherLoader,
  ThinkLoader,
  ToolOrbit,
  WaitingPip,
  DrawFillLoader,
  CodeReadLoader,
  SkeletonRows,
  BusyIcon,
  BusyFill,
  SplashLoader,
  ReadyChip,
  UpdateDropIcon,
  WaveBar,
  LiquidSelection,
  PrimnoxFluentProvider,
  PrimnoxMark,
  PrivacyMirror,
  PermissionPrompt,
  QuestionPrompt,
  Reasoning,
  PlanNote,
  ToolCallRow,
  ExecutionRun,
  ComputerTimeline,
  AssetChips,
  StudyLinkLine,
  StudyShape,
  StudySketchShape,
  StudyStage,
  sampleAvlLesson,
  sampleSketchLesson,
  ArtifactFrame,
  StartCheck,
  StepGlyph,
  WorkMark,
  StepDone,
  StepFailed,
  StepBlocked,
} from '../src/index';
import { makePermission, makeQuestion, makeScrubItem } from './fixtures';

/* [name, element]. Named tuples rather than a describe-per-component so the
   list reads as the inventory it is, all of them in one place. */
const CASES: [string, ReactElement][] = [
  // ── Components ────────────────────────────────────────────────────────────
  [
    'FluentRail',
    <PrimnoxFluentProvider>
      <FluentRail activeView="chats" onNavigate={vi.fn()} onNewChat={vi.fn()} connected onSettings={vi.fn()}>
        <p>recents</p>
      </FluentRail>
    </PrimnoxFluentProvider>,
  ],
  [
    'FluentTitleBar',
    <PrimnoxFluentProvider>
      <FluentTitleBar />
    </PrimnoxFluentProvider>,
  ],
  ['GooSpinner', <GooSpinner size="small" label="Loading your chats…" />],
  ['QueuedLoader', <QueuedLoader />],
  ['GatherLoader', <GatherLoader />],
  ['ThinkLoader', <ThinkLoader />],
  ['ToolOrbit', <ToolOrbit />],
  ['WaitingPip', <div style={{ position: 'relative' }}><WaitingPip /></div>],
  ['DrawFillLoader', <DrawFillLoader />],
  ['CodeReadLoader', <>{(['focused', 'curious', 'investigating', 'eager', 'satisfied'] as const).map((m) => <CodeReadLoader key={m} mood={m} />)}</>],
  ['SkeletonRows', <SkeletonRows rows={3} label="Loading files…" />],
  ['BusyIcon', <><BusyIcon kind="network" /><BusyIcon kind="local" /></>],
  ['BusyFill', <><BusyFill /><BusyFill percent={40} /></>],
  ['SplashLoader', <SplashLoader />],
  ['ReadyChip', <>{(['sandbox', 'memory', 'provider', 'model-download', 'backup'] as const).map((k) => <ReadyChip key={k} kind={k} label="Getting ready" />)}</>],
  ['UpdateDropIcon', <UpdateDropIcon />],
  ['WaveBar', <><WaveBar percent={40} label="Downloading" /><WaveBar percent={null} label="Downloading" /></>],
  ['LiquidSelection', <div><button aria-current="page">Library</button><LiquidSelection selector='[aria-current="page"]' watch="library" /></div>],
  [
    'PrimnoxFluentProvider',
    <PrimnoxFluentProvider>
      <p>content</p>
    </PrimnoxFluentProvider>,
  ],
  [
    // Dark is the default and already covered above; light has its own case
    // because createLightTheme's overrides are otherwise only exercised by
    // hand, in the dev-only Demo's toggle.
    'PrimnoxFluentProvider (light)',
    <PrimnoxFluentProvider mode="light">
      <p>content</p>
    </PrimnoxFluentProvider>,
  ],
  ['PrimnoxMark', <PrimnoxMark />],
  ['PrivacyMirror', <PrivacyMirror items={[makeScrubItem()]} />],
  ['PermissionPrompt', <PermissionPrompt request={makePermission()} onResolve={vi.fn()} />],
  ['QuestionPrompt', <QuestionPrompt question={makeQuestion()} onAnswer={vi.fn()} />],
  ['Reasoning', <Reasoning thinking="because" live={false} />],
  ['PlanNote', <PlanNote plan="step one" />],
  ['ToolCallRow', <ToolCallRow call={{ name: 'search', status: 'completed' }} />],
  ['ExecutionRun', <ExecutionRun execution={{ id: 'x', runtime: 'python', status: 'completed', summary: 'ran', output: [], changes: null, artifacts: [] }} />],
  ['ComputerTimeline', <ComputerTimeline session={{ id: 's', handle: 'h', label: 'App', process: 'app.exe', scope: 'act', ttlS: 60, startedAt: 0, endedAt: 1, endReason: null, actions: [] }} />],
  ['AssetChips', <AssetChips assets={[{ id: 'a', name: 'f.pdf', kind: 'pdf' }]} />],
  ['ArtifactFrame', <ArtifactFrame html="<p>hi</p>" title="page" />],
  ['StartCheck', <StartCheck html="<p>hi</p>" onDone={() => undefined} />],
  ['StepGlyph', <StepGlyph kind="agents" />],
  ['WorkMark', <WorkMark kind="look" />],
  ['StepDone', <StepDone />],
  ['StepFailed', <StepFailed />],
  ['StepBlocked', <StepBlocked />],
  ['ConversationSkeleton', <ConversationSkeleton />],
  ['RailListSkeleton', <RailListSkeleton rows={4} groups={2} twoLine />],
  ['CardLinesSkeleton', <CardLinesSkeleton lines={2} />],
  ['StudyStage', <StudyStage lesson={sampleAvlLesson} />],
  ['StudyShape', <svg><StudyShape obj={sampleAvlLesson.beats[0].frames[0].objects[0]} style="clean" highlighted={false} appearing={false} reduced /></svg>],
  ['StudySketchShape', <svg><StudySketchShape obj={sampleSketchLesson.beats[0].frames[0].objects[0]} style="whiteboard" highlighted={false} appearing reduced={false} /></svg>],
  [
    'StudyLinkLine',
    <svg>
      <StudyLinkLine
        link={{ src: 'a', dst: 'b', label: '', kind: 'edge' }}
        from={{ id: 'a', shape: 'tree_node', x: 0, y: 0, w: 52, h: 52, text: '1', kind: 'engine' }}
        to={{ id: 'b', shape: 'tree_node', x: 60, y: 80, w: 52, h: 52, text: '2', kind: 'engine' }}
        style="whiteboard"
      />
    </svg>,
  ],
];

describe('smoke — every exported component mounts', () => {
  it.each(CASES)('%s mounts without throwing', (_name, element) => {
    expect(() => render(element)).not.toThrow();
  });

  it('covers every component the barrel exports', async () => {
    /* The counter-test for the list above: a component added to index.ts and
       not to CASES would otherwise be silently unsmoked. Types, constants and
       hooks are excluded by name — what is left should be components, and
       every one of them should be in the table. */
    const barrel = await import('../src/index');
    const NON_COMPONENTS = new Set([
      'TERMINAL', 'COMPUTER_TOOLS', 'STATUS_COPY', 'OUTLINE_MIN_SECTIONS',
      'PALETTES', 'DEFAULT_PALETTE', 'BACKDROPS', 'DEFAULT_BACKDROP', 'SHOWN_ELSEWHERE',
      'ThemeModeContext', 'PaletteContext', 'BackdropContext',
      'STUDY_FONT', 'STUDY_HAND', 'STUDY_MONO',
      'CODE_MOOD_LABEL', 'PREVIEW_SANDBOX', 'ARTIFACT_CSP', 'MAX_VIDEO_BYTES',
      'PEEK_OPEN_MS', 'PEEK_CLOSE_MS', 'ANSWER_TEXT', 'ANSWER_UNCLEAR',
    ]);
    // The icon family (Pnx*) has its own test, tests/icons.test.tsx, which
    // renders every one of them.
    const exported = Object.keys(barrel).filter(
      k => !NON_COMPONENTS.has(k) && /^[A-Z]/.test(k) && !/^Pnx/.test(k),
    );
    const smoked = new Set(CASES.map(([n]) => n));
    const missing = exported.filter(k => !smoked.has(k));
    expect(missing, `not smoke-tested: ${missing.join(', ')}`).toEqual([]);
  });
});
