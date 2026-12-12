/* One icon family. These components keep the names and the `size` prop the
 * Code view's blocks were written against, but draw Fluent icons, so every
 * icon in the app comes from one library with one stroke weight. `strokeWidth`
 * is accepted and ignored: Fluent icons have a fixed weight. */
import type { ComponentType, SVGProps } from 'react';
import { ArchiveRegular, ArrowSyncRegular, ArrowUndoRegular, BoxRegular, CircleRegular, ClockRegular, DeveloperBoardRegular, EyeOffRegular, EyeRegular, FlashRegular, HistoryRegular, KeyRegular, KeyboardRegular, LightbulbRegular, FullScreenMaximizeRegular, OptionsRegular, PanelLeftContractRegular, PanelRightRegular, PinRegular, ProhibitedRegular, QuestionCircleRegular, ShareRegular, ShieldCheckmarkRegular, ShieldErrorRegular, NoteRegular, TextFontRegular, WindowConsoleRegular, DesktopRegular, CursorClickRegular, DocumentBulletListRegular } from '@fluentui/react-icons';
import { PnxChat, PnxCheck, PnxChevronDown, PnxChevronLeft, PnxChevronRight, PnxCode, PnxCopy, PnxDelete, PnxDismiss, PnxDocument, PnxDownload, PnxEdit, PnxFolder, PnxMemory, PnxMore, PnxOpen, PnxRefresh, PnxRefreshBack, PnxWarning } from '../icons';

export type IconProps = Omit<SVGProps<SVGSVGElement>, 'ref'> & { size?: number | string; strokeWidth?: number | string };
export type Icon = ComponentType<IconProps>;

type FluentIcon = ComponentType<{ fontSize?: number | string } & Omit<SVGProps<SVGSVGElement>, 'ref'>>;
const icon = (Glyph: FluentIcon): Icon =>
  function Wrapped({ size, strokeWidth: _strokeWidth, ...rest }: IconProps) {
    return <Glyph fontSize={size} {...rest} />;
  };

export const AlertTriangle = icon(PnxWarning);
export const Archive = icon(ArchiveRegular);
export const Ban = icon(ProhibitedRegular);
export const BrainCircuit = icon(PnxMemory);
export const Check = icon(PnxCheck);
export const ChevronDown = icon(PnxChevronDown);
export const ChevronLeft = icon(PnxChevronLeft);
export const ChevronRight = icon(PnxChevronRight);
export const Circle = icon(CircleRegular);
export const Clock = icon(ClockRegular);
export const Code2 = icon(PnxCode);
export const Copy = icon(PnxCopy);
export const Cpu = icon(DeveloperBoardRegular);
export const Download = icon(PnxDownload);
export const ExternalLink = icon(PnxOpen);
export const Eye = icon(EyeRegular);
export const EyeOff = icon(EyeOffRegular);
export const FileText = icon(PnxDocument);
export const Folder = icon(PnxFolder);
export const HelpCircle = icon(QuestionCircleRegular);
export const History = icon(HistoryRegular);
export const Key = icon(KeyRegular);
export const Keyboard = icon(KeyboardRegular);
export const Lightbulb = icon(LightbulbRegular);
export const Loader2 = icon(ArrowSyncRegular);
export const Maximize2 = icon(FullScreenMaximizeRegular);
export const MessageSquare = icon(PnxChat);
export const Monitor = icon(DesktopRegular);
export const MoreHorizontal = icon(PnxMore);
export const MousePointerClick = icon(CursorClickRegular);
export const Package = icon(BoxRegular);
export const PanelLeftClose = icon(PanelLeftContractRegular);
export const PanelRight = icon(PanelRightRegular);
export const Pencil = icon(PnxEdit);
export const Pin = icon(PinRegular);
export const RefreshCw = icon(ArrowSyncRegular);
export const RotateCcw = icon(PnxRefreshBack);
export const RotateCw = icon(PnxRefresh);
export const ScrollText = icon(DocumentBulletListRegular);
export const Share2 = icon(ShareRegular);
export const ShieldAlert = icon(ShieldErrorRegular);
export const ShieldCheck = icon(ShieldCheckmarkRegular);
export const SlidersHorizontal = icon(OptionsRegular);
export const StickyNote = icon(NoteRegular);
export const Terminal = icon(WindowConsoleRegular);
export const Trash2 = icon(PnxDelete);
export const Type = icon(TextFontRegular);
export const Undo2 = icon(ArrowUndoRegular);
export const X = icon(PnxDismiss);
export const Zap = icon(FlashRegular);
