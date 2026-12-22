/* The package's public surface.
 *
 * One import site for both apps, so a component is reached by name rather than
 * by a relative path into another workspace's source tree.
 */

// ── Components ──────────────────────────────────────────────────────────────
export { AccountMenu } from './components/AccountMenu';
export { AssetPreview } from './components/AssetPreview';
export { AssetVersions } from './components/AssetVersions';
export { Attachment } from './components/Attachment';
export { Canvas } from './components/Canvas';
export { ChatRow } from './components/ChatRow';
export { ComputerBlock } from './components/ComputerBlock';
export { ContextRail } from './components/ContextRail';
export { ContextSidebar } from './components/ContextSidebar';
export { CopyButton } from './components/CopyButton';
export { ExecutionBlock } from './components/ExecutionBlock';
export { FlowchartBlock } from './components/FlowchartBlock';
export { type RailView, FluentRail, PEEK_CLOSE_MS, PEEK_OPEN_MS } from './components/FluentRail';
export { FluentTitleBar } from './components/FluentTitleBar';
export { GooSpinner, type GooSpinnerSize } from './components/GooSpinner';
export { StepGlyph, StepDone, StepFailed, StepBlocked, type StepKind } from './components/StepGlyph';
export * from './components/FluidLoaders';
export * from './components/Skeletons';
export { LiquidSelection } from './components/LiquidSelection';
export { MenuItem } from './components/MenuItem';
export { ModelSwitcher, type ModelProfileSummary } from './components/ModelSwitcher';
export { PermissionBlock, RESOLUTION_COPY } from './components/PermissionBlock';
export { PlanBlock } from './components/PlanBlock';
export { PrimnoxFluentProvider } from './components/PrimnoxFluentProvider';
export { PrimnoxMark } from './components/PrimnoxMark';
export { PrivacyMirrorBlock } from './components/PrivacyMirrorBlock';
export { QuestionBlock } from './components/QuestionBlock';
export { RecoveryBlock, RecoveryStatusLine, type RecoveryBlockProps } from './components/RecoveryBlock';
export { RegenerateButton } from './components/RegenerateButton';
export { Reveal } from './components/Reveal';
export { MENU_WIDTH, RowMenu } from './components/RowMenu';
export { SheetTable } from './components/SheetTable';
export { SlideDeck } from './components/SlideDeck';
export { ThemeCycle, ThemePicker } from './components/ThemePicker';
export { ThinkingBlock } from './components/ThinkingBlock';
export { ToolRow } from './components/ToolRow';
export { TrackRow } from './components/TrackRow';
export { TurnBlock } from './components/TurnBlock';
export { WebPreview, PREVIEW_SANDBOX } from './components/WebPreview';
export { ArtifactFrame, ARTIFACT_CSP, MAX_VIDEO_BYTES, withArtifactCsp, withPicker, svgDataUrl } from './components/ArtifactFrame';
export { setArtifactLibrarySource, useArtifactLibScripts, neededArtifactLibs } from './components/artifactLibs';
export type { ArtifactLib } from './components/artifactLibs';
export type { FrameHandle, PageEdit, PickedElement } from './components/ArtifactFrame';
export { StartCheck } from './components/StartCheck';
export { mayStart } from './lib/startTry';
export { hiddenKind } from './lib/hidden';
export { pastRuns, runSaid, type PastRun } from './lib/runs';

// ── Primitives ──────────────────────────────────────────────────────────────
export * from './components/ui';

// ── Types and host ──────────────────────────────────────────────────────────
/* `AssetVersions` is named twice on purpose: the component above, and the shape
   it renders. A type and a value can share a name, but an explicit re-export
   shadows the same name coming from a star, so the type is listed by hand here
   and `export * from './types'` carries the rest. */
export type { AssetVersions as AssetVersionsData } from './types';
export * from './types';
export * from './host';

// ── Lib ─────────────────────────────────────────────────────────────────────
export * from './lib/contexts';
export * from './lib/themes';
export * from './lib/fluent-theme';
export * from './lib/theme-mode';
export * from './icons';
export * from './lib/palettes';
export { wasMoved } from './lib/ownColour';
export * from './lib/palette';
export * from './lib/backdrop';
export * from './lib/status';
export * from './lib/md';
export * from './lib/useElapsed';
export { pour, pressedAt, type At } from './lib/pour';
export { daySteps, daylight, daylightStep } from './lib/daylight';
export * from './lib/groupByDay';
export * from './lib/error_classifier';
export * from './lib/outline';
export { ANSWER_TEXT, ANSWER_UNCLEAR, PermissionPrompt, PrivacyMirror, QuestionPrompt } from './components/FluentTurnBlocks';
export * from './lib/on-device';
export * from './lib/files';
export { AssetChips, ComputerTimeline, ExecutionRun, PlanNote, Reasoning, ToolCallRow } from './components/FluentProcessBlocks';
export * from './lib/line-diff';

// ── Study ───────────────────────────────────────────────────────────────────
export * from './study';
export { toolWords, SHOWN_ELSEWHERE, type ToolIcon } from './components/toolWords';
export { WorkMark, workKindOf, type WorkKind } from './components/WorkMark';
