/* The package's public surface.
 *
 * One import site for the app and its web build, so a component is reached by name rather than
 * by a relative path into another workspace's source tree.
 */

// ── Components ──────────────────────────────────────────────────────────────
export { type RailView, FluentRail, PEEK_CLOSE_MS, PEEK_OPEN_MS } from './components/FluentRail';
export { FluentTitleBar } from './components/FluentTitleBar';
export { GooSpinner, type GooSpinnerSize } from './components/GooSpinner';
export { StepGlyph, StepDone, StepFailed, StepBlocked, type StepKind } from './components/StepGlyph';
export * from './components/FluidLoaders';
export * from './components/Skeletons';
export { LiquidSelection } from './components/LiquidSelection';
export { PrimnoxFluentProvider } from './components/PrimnoxFluentProvider';
export { PrimnoxMark } from './components/PrimnoxMark';
export { ArtifactFrame, ARTIFACT_CSP, PREVIEW_SANDBOX, MAX_VIDEO_BYTES, withArtifactCsp, withPicker, svgDataUrl } from './components/ArtifactFrame';
export { setArtifactLibrarySource, useArtifactLibScripts, neededArtifactLibs, withOwnKits } from './components/artifactLibs';
export type { ArtifactLib } from './components/artifactLibs';
export type { FrameHandle, PageEdit, PickedElement } from './components/ArtifactFrame';
export { StartCheck } from './components/StartCheck';
export { mayStart } from './lib/startTry';
export { hiddenKind } from './lib/hidden';
export { pastRuns, runSaid, type PastRun } from './lib/runs';

// ── Types ───────────────────────────────────────────────────────────────────
export * from './types';

// ── Lib ─────────────────────────────────────────────────────────────────────
export * from './lib/fluent-theme';
export * from './lib/theme-mode';
export * from './icons';
export * from './lib/palettes';
export { wasMoved } from './lib/ownColour';
export * from './lib/palette';
export * from './lib/backdrop';
export * from './lib/status';
export * from './lib/useElapsed';
export { pour, pressedAt, type At } from './lib/pour';
export { daySteps, daylight, daylightStep } from './lib/daylight';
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
