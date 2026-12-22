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
  AccountMenu,
  CardLinesSkeleton,
  ConversationSkeleton,
  RailListSkeleton,
  AssetPreview,
  AssetVersions,
  Attachment,
  Button,
  Canvas,
  ChatRow,
  Chip,
  Choice,
  ContextRail,
  ContextSidebar,
  CopyButton,
  EmptyState,
  ComputerBlock,
  ExecutionBlock,
  Field,
  FlowchartBlock,
  FluentRail,
  FluentTitleBar,
  GooSpinner,
  QueuedLoader,
  GatherLoader,
  ThinkLoader,
  WriteCaret,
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
  TurnLoader,
  LiquidSelection,
  HostContext,
  IconButton,
  ListSkeleton,
  MenuItem,
  ModelSwitcher,
  Panel,
  PermissionBlock,
  PlanBlock,
  PrimnoxFluentProvider,
  PrimnoxMark,
  PrivacyMirrorBlock,
  PrivacyMirror,
  PermissionPrompt,
  QuestionPrompt,
  Reasoning,
  PlanNote,
  ToolCallRow,
  ExecutionRun,
  ComputerTimeline,
  AssetChips,
  QuestionBlock,
  RecoveryBlock,
  RecoveryStatusLine,
  RegenerateButton,
  Reveal,
  RowMenu,
  RowSkeleton,
  SectionHeader,
  SheetTable,
  Skeleton,
  SlideDeck,
  Slider,
  StudyChoices,
  StudyFigure,
  StudyLinkLine,
  StudyShape,
  StudySketchShape,
  StudyStage,
  sampleAvlLesson,
  sampleSketchLesson,
  ThemeCycle,
  ThemePicker,
  ThinkingBlock,
  ToolRow,
  TrackRow,
  TurnBlock,
  WebPreview,
  ArtifactFrame,
  StartCheck,
  StepGlyph,
  WorkMark,
  StepDone,
  StepFailed,
  StepBlocked,
} from '../src/index';
import { ChatsContext } from '../src/lib/contexts';
import {
  makeError,
  makeExecution,
  makeHost,
  makePermission,
  makeQuestion,
  makeScrubItem,
  makeToolCall,
  makeTurn,
} from './fixtures';

const host = makeHost();

/* The one component that genuinely needs scaffolding: ChatRow reads
   ChatsContext with a non-null assertion, so it throws on a bare mount. That
   is by design — it is only ever rendered inside the sidebar that provides
   the actions — so the provider is part of its minimal valid props. */
const chatActions = {
  activeId: 'c1',
  folders: [],
  editingId: null,
  menuId: null,
  draggingId: null,
  setDragging: vi.fn(),
  open: vi.fn(),
  setMenu: vi.fn(),
  beginRename: vi.fn(),
  commitRename: vi.fn(),
  togglePin: vi.fn(),
  move: vi.fn(),
  archive: vi.fn(),
  remove: vi.fn(),
};

const conversation = {
  id: 'c1',
  turns: [makeTurn()],
  cursor: 0,
  connected: true,
  synced: true,
  incognito: false,
  gone: false,
};

/* [name, element]. Named tuples rather than a describe-per-component so the
   list reads as the inventory it is — 31 components and 8 primitives, all of
   them, in one place a reviewer can count. */
const CASES: [string, ReactElement][] = [
  // ── Components ────────────────────────────────────────────────────────────
  ['AccountMenu', <AccountMenu connected synced onKnowledge={vi.fn()} onSettings={vi.fn()} />],
  ['AssetPreview', <AssetPreview asset={{ id: 'a1', name: 'out.csv' }} />],
  ['AssetVersions', <AssetVersions assetId="a1" />],
  ['Attachment', <Attachment asset={{ id: 'a1', name: 'out.csv', kind: 'sheet' }} />],
  ['Canvas', <Canvas id="w1" title="Memo" version={1} />],
  [
    'ChatRow',
    <ChatsContext.Provider value={chatActions}>
      <ChatRow c={{ id: 'c1', title: 'A conversation', updated_at: Date.now() }} />
    </ChatsContext.Provider>,
  ],
  [
    'ContextRail',
    <ContextRail state={conversation} liveTurn={undefined} health={null} onClose={vi.fn()} />,
  ],
  [
    'ContextSidebar',
    <ContextSidebar title="Context" open onClose={vi.fn()}>
      <p>body</p>
    </ContextSidebar>,
  ],
  ['CopyButton', <CopyButton text="hello" />],
  ['ComputerBlock', <ComputerBlock session={{
    id: 'cs_1', handle: 'win_1_1', label: 'Notepad — notepad.exe',
    process: 'notepad.exe', scope: 'act', ttlS: 300,
    startedAt: Date.now(), endedAt: null, endReason: null,
    actions: [{ id: 'a1', kind: 'read', description: 'read 8 elements',
                status: 'done', detail: '', at: Date.now() }],
  }} />],
  ['ExecutionBlock', <ExecutionBlock execution={makeExecution()} />],
  ['FlowchartBlock', <FlowchartBlock source="graph TD; a-->b;" />],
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
  ['WriteCaret', <WriteCaret />],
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
  ['TurnLoader', <>{['queued', 'building_context', 'thinking', 'tool_running', 'streaming'].map((s) => <TurnLoader key={s} status={s} />)}</>],
  ['MenuItem', <MenuItem icon={null} onClick={vi.fn()}>Rename</MenuItem>],
  [
    'ModelSwitcher',
    <ModelSwitcher
      label="llama3.1 · local"
      profiles={[{ name: 'ollama', model: 'llama3.1', active: true }]}
      onSelect={vi.fn()}
      onManage={vi.fn()}
    />,
  ],
  ['PermissionBlock', <PermissionBlock p={makePermission()} />],
  ['PlanBlock', <PlanBlock plan="1. read 2. total" />],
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
  ['PrivacyMirrorBlock', <PrivacyMirrorBlock items={[makeScrubItem()]} />],
  ['PrivacyMirror', <PrivacyMirror items={[makeScrubItem()]} />],
  ['PermissionPrompt', <PermissionPrompt request={makePermission()} onResolve={vi.fn()} />],
  ['QuestionPrompt', <QuestionPrompt question={makeQuestion()} onAnswer={vi.fn()} />],
  ['Reasoning', <Reasoning thinking="because" live={false} />],
  ['PlanNote', <PlanNote plan="step one" />],
  ['ToolCallRow', <ToolCallRow call={{ name: 'search', status: 'completed' }} />],
  ['ExecutionRun', <ExecutionRun execution={{ id: 'x', runtime: 'python', status: 'completed', summary: 'ran', output: [], changes: null, artifacts: [] }} />],
  ['ComputerTimeline', <ComputerTimeline session={{ id: 's', handle: 'h', label: 'App', process: 'app.exe', scope: 'act', ttlS: 60, startedAt: 0, endedAt: 1, endReason: null, actions: [] }} />],
  ['AssetChips', <AssetChips assets={[{ id: 'a', name: 'f.pdf', kind: 'pdf' }]} />],
  ['QuestionBlock', <QuestionBlock q={makeQuestion()} />],
  ['RecoveryBlock', <RecoveryBlock error={makeError()} onRetry={vi.fn()} />],
  ['RecoveryStatusLine', <RecoveryStatusLine error={makeError()} />],
  ['RegenerateButton', <RegenerateButton turnId="t1" />],
  ['Reveal', <Reveal open><p>revealed</p></Reveal>],
  [
    'RowMenu',
    <RowMenu anchor={new DOMRect(10, 10, 0, 0)} onClose={vi.fn()}>
      <MenuItem icon={null} onClick={vi.fn()}>Delete</MenuItem>
    </RowMenu>,
  ],
  ['SheetTable', <SheetTable sheet={{ header: ['a', 'b'], rows: [['1', '2']] }} />],
  [
    'SlideDeck',
    <SlideDeck
      assetId="a1"
      aspect={1.777}
      slides={[{ index: 0, title: 'Title', lines: ['one'], shapes: [], notes: '' }]}
    />,
  ],
  ['ThemeCycle', <ThemeCycle />],
  ['ThemePicker', <ThemePicker />],
  ['ThinkingBlock', <ThinkingBlock thinking="reasoning" live={false} />],
  ['ToolRow', <ToolRow call={makeToolCall()} />],
  [
    'TrackRow',
    <TrackRow turn={makeTurn()} index={0} isFix drift={0} onFix={vi.fn()}>
      <p>leg</p>
    </TrackRow>,
  ],
  ['TurnBlock', <TurnBlock turn={makeTurn()} />],
  ['WebPreview', <WebPreview src="about:blank" name="page.html" />],
  ['ArtifactFrame', <ArtifactFrame html="<p>hi</p>" title="page" />],
  ['StartCheck', <StartCheck html="<p>hi</p>" onDone={() => undefined} />],
  ['StepGlyph', <StepGlyph kind="agents" />],
  ['WorkMark', <WorkMark kind="look" />],
  ['StepDone', <StepDone />],
  ['StepFailed', <StepFailed />],
  ['StepBlocked', <StepBlocked />],

  // ── Primitives ────────────────────────────────────────────────────────────
  ['ui/Button', <Button>Save</Button>],
  ['ui/IconButton', <IconButton label="Close">x</IconButton>],
  ['ui/Chip', <Chip>draft</Chip>],
  [
    'ui/Choice',
    <Choice
      label="Mode"
      value="a"
      options={[{ value: 'a', label: 'A' }, { value: 'b', label: 'B' }]}
      onChange={vi.fn()}
    />,
  ],
  ['ui/Field', <Field label="Name" />],
  ['ui/Panel', <Panel><p>panel</p></Panel>],
  ['ui/SectionHeader', <SectionHeader title="Appearance" />],
  ['ui/EmptyState', <EmptyState title="Nothing here" />],
  ['ui/Skeleton', <Skeleton />],
  ['ui/RowSkeleton', <RowSkeleton />],
  ['ui/ListSkeleton', <ListSkeleton />],
  ['ConversationSkeleton', <ConversationSkeleton />],
  ['RailListSkeleton', <RailListSkeleton rows={4} groups={2} twoLine />],
  ['CardLinesSkeleton', <CardLinesSkeleton lines={2} />],
  ['ui/Slider', <Slider label="Temperature" value={5} min={0} max={10} onChange={vi.fn()} />],
  ['StudyChoices', <StudyChoices choices={['a', 'b']} onPick={() => undefined} />],
  ['StudyFigure', <StudyFigure frame={sampleAvlLesson.beats[0].frames[0]} label="A tree" />],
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
  it.each(CASES)('%s mounts inside a host provider without throwing', (_name, element) => {
    expect(() =>
      render(<HostContext.Provider value={host}>{element}</HostContext.Provider>),
    ).not.toThrow();
  });

  it('covers every component the barrel exports', async () => {
    /* The counter-test for the list above: a component added to index.ts and
       not to CASES would otherwise be silently unsmoked. Types, constants and
       hooks are excluded by name — what is left should be components, and
       every one of them should be in the table. */
    const barrel = await import('../src/index');
    const NON_COMPONENTS = new Set([
      'TERMINAL', 'COMPUTER_TOOLS', 'STATUS_COPY', 'RESOLUTION_COPY', 'MENU_WIDTH', 'OUTLINE_MIN_SECTIONS',
      'THEMES', 'DEFAULT_THEME', 'PALETTES', 'DEFAULT_PALETTE', 'BACKDROPS', 'DEFAULT_BACKDROP', 'MD', 'PROGRESS_ORDER',
      'HostContext', 'noopHost', 'useHost', 'toolWords', 'SHOWN_ELSEWHERE',
      'ViewerContext', 'ChatsContext', 'CanvasContext', 'ThemeModeContext', 'PaletteContext', 'BackdropContext',
      'groupByDay', 'classifyError', 'recoveryMessage', 'useElapsed', 'formatElapsed',
      'applyTheme', 'storedTheme', 'cycleTheme', 'setTheme',
      'STUDY_FONT', 'STUDY_HAND', 'STUDY_MONO',
      'CODE_MOOD_LABEL', 'PREVIEW_SANDBOX', 'ARTIFACT_CSP', 'MAX_VIDEO_BYTES',
      'PEEK_OPEN_MS', 'PEEK_CLOSE_MS', 'ANSWER_TEXT', 'ANSWER_UNCLEAR',
    ]);
    // The icon family (Pnx*) has its own test, tests/icons.test.tsx, which
    // renders every one of them.
    const exported = Object.keys(barrel).filter(
      k => !NON_COMPONENTS.has(k) && /^[A-Z]/.test(k) && !/^Pnx/.test(k),
    );
    const smoked = new Set(CASES.map(([n]) => n.replace(/^ui\//, '')));
    const missing = exported.filter(k => !smoked.has(k));
    expect(missing, `not smoke-tested: ${missing.join(', ')}`).toEqual([]);
  });
});
