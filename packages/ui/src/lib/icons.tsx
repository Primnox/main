/* One icon family. These components keep the names and the `size` prop the
 * Code view's blocks were written against, but draw Fluent icons, so every
 * icon in the app comes from one library with one stroke weight. `strokeWidth`
 * is accepted and ignored: Fluent icons have a fixed weight. */
import type { ComponentType, SVGProps } from 'react';
import {
  ArchiveRegular, ArrowClockwiseRegular, ArrowCounterclockwiseRegular, ArrowDownloadRegular, ArrowSyncRegular,
  ArrowUndoRegular, BoxRegular, BrainCircuitRegular, ChatRegular, CheckmarkRegular, ChevronDownRegular,
  ChevronLeftRegular, ChevronRightRegular, CircleRegular, ClockRegular, CodeRegular, CopyRegular, DeleteRegular,
  DeveloperBoardRegular, DismissRegular, DocumentTextRegular, EditRegular, EyeOffRegular, EyeRegular, FlashRegular,
  FolderRegular, HistoryRegular, KeyRegular, KeyboardRegular, LightbulbRegular, FullScreenMaximizeRegular,
  MoreHorizontalRegular, OpenRegular, OptionsRegular, PanelLeftContractRegular, PanelRightRegular, PinRegular,
  ProhibitedRegular, QuestionCircleRegular, ShareRegular, ShieldCheckmarkRegular, ShieldErrorRegular, NoteRegular,
  TextFontRegular, WarningRegular, WindowConsoleRegular, DesktopRegular, CursorClickRegular, DocumentBulletListRegular,
} from '@fluentui/react-icons';

export type IconProps = Omit<SVGProps<SVGSVGElement>, 'ref'> & { size?: number | string; strokeWidth?: number | string };
export type Icon = ComponentType<IconProps>;

type FluentIcon = ComponentType<{ fontSize?: number | string } & Omit<SVGProps<SVGSVGElement>, 'ref'>>;
const icon = (Glyph: FluentIcon): Icon =>
  function Wrapped({ size, strokeWidth: _strokeWidth, ...rest }: IconProps) {
    return <Glyph fontSize={size} {...rest} />;
  };

export const AlertTriangle = icon(WarningRegular);
export const Archive = icon(ArchiveRegular);
export const Ban = icon(ProhibitedRegular);
export const BrainCircuit = icon(BrainCircuitRegular);
export const Check = icon(CheckmarkRegular);
export const ChevronDown = icon(ChevronDownRegular);
export const ChevronLeft = icon(ChevronLeftRegular);
export const ChevronRight = icon(ChevronRightRegular);
export const Circle = icon(CircleRegular);
export const Clock = icon(ClockRegular);
export const Code2 = icon(CodeRegular);
export const Copy = icon(CopyRegular);
export const Cpu = icon(DeveloperBoardRegular);
export const Download = icon(ArrowDownloadRegular);
export const ExternalLink = icon(OpenRegular);
export const Eye = icon(EyeRegular);
export const EyeOff = icon(EyeOffRegular);
export const FileText = icon(DocumentTextRegular);
export const Folder = icon(FolderRegular);
export const HelpCircle = icon(QuestionCircleRegular);
export const History = icon(HistoryRegular);
export const Key = icon(KeyRegular);
export const Keyboard = icon(KeyboardRegular);
export const Lightbulb = icon(LightbulbRegular);
export const Loader2 = icon(ArrowSyncRegular);
export const Maximize2 = icon(FullScreenMaximizeRegular);
export const MessageSquare = icon(ChatRegular);
export const Monitor = icon(DesktopRegular);
export const MoreHorizontal = icon(MoreHorizontalRegular);
export const MousePointerClick = icon(CursorClickRegular);
export const Package = icon(BoxRegular);
export const PanelLeftClose = icon(PanelLeftContractRegular);
export const PanelRight = icon(PanelRightRegular);
export const Pencil = icon(EditRegular);
export const Pin = icon(PinRegular);
export const RefreshCw = icon(ArrowSyncRegular);
export const RotateCcw = icon(ArrowCounterclockwiseRegular);
export const RotateCw = icon(ArrowClockwiseRegular);
export const ScrollText = icon(DocumentBulletListRegular);
export const Share2 = icon(ShareRegular);
export const ShieldAlert = icon(ShieldErrorRegular);
export const ShieldCheck = icon(ShieldCheckmarkRegular);
export const SlidersHorizontal = icon(OptionsRegular);
export const StickyNote = icon(NoteRegular);
export const Terminal = icon(WindowConsoleRegular);
export const Trash2 = icon(DeleteRegular);
export const Type = icon(TextFontRegular);
export const Undo2 = icon(ArrowUndoRegular);
export const X = icon(DismissRegular);
export const Zap = icon(FlashRegular);
