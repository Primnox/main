/* One icon family. These components keep the names and the `size` prop the
 * Code view's blocks were written against, but draw Fluent icons, so every
 * icon in the app comes from one library with one stroke weight. `strokeWidth`
 * is accepted and ignored: Fluent icons have a fixed weight. */
import type { ComponentType, SVGProps } from 'react';
import { BoxRegular, DeveloperBoardRegular, DocumentBulletListRegular } from '@fluentui/react-icons';
import { PnxArchive, PnxBan, PnxChat, PnxCheck, PnxChevronDown, PnxChevronLeft, PnxChevronRight, PnxCircle, PnxClock, PnxCode, PnxCopy, PnxCursor, PnxDelete, PnxDesktop, PnxDismiss, PnxDocument, PnxDownload, PnxEdit, PnxExpand, PnxEye, PnxEyeOff, PnxFlash, PnxFolder, PnxHelp, PnxHistory, PnxKey, PnxKeyboard, PnxLightbulb, PnxMemory, PnxMore, PnxNote, PnxOpen, PnxOptions, PnxPanelLeftClose, PnxPanelRight, PnxPin, PnxRefresh, PnxRefreshBack, PnxShare, PnxShield, PnxShieldError, PnxSync, PnxTerminal, PnxTextFont, PnxUndo, PnxWarning } from '../icons';

export type IconProps = Omit<SVGProps<SVGSVGElement>, 'ref'> & { size?: number | string; strokeWidth?: number | string };
export type Icon = ComponentType<IconProps>;

type FluentIcon = ComponentType<{ fontSize?: number | string } & Omit<SVGProps<SVGSVGElement>, 'ref'>>;
const icon = (Glyph: FluentIcon): Icon =>
  function Wrapped({ size, strokeWidth: _strokeWidth, ...rest }: IconProps) {
    return <Glyph fontSize={size} {...rest} />;
  };

export const AlertTriangle = icon(PnxWarning);
export const Archive = icon(PnxArchive);
export const Ban = icon(PnxBan);
export const BrainCircuit = icon(PnxMemory);
export const Check = icon(PnxCheck);
export const ChevronDown = icon(PnxChevronDown);
export const ChevronLeft = icon(PnxChevronLeft);
export const ChevronRight = icon(PnxChevronRight);
export const Circle = icon(PnxCircle);
export const Clock = icon(PnxClock);
export const Code2 = icon(PnxCode);
export const Copy = icon(PnxCopy);
export const Cpu = icon(DeveloperBoardRegular);
export const Download = icon(PnxDownload);
export const ExternalLink = icon(PnxOpen);
export const Eye = icon(PnxEye);
export const EyeOff = icon(PnxEyeOff);
export const FileText = icon(PnxDocument);
export const Folder = icon(PnxFolder);
export const HelpCircle = icon(PnxHelp);
export const History = icon(PnxHistory);
export const Key = icon(PnxKey);
export const Keyboard = icon(PnxKeyboard);
export const Lightbulb = icon(PnxLightbulb);
export const Loader2 = icon(PnxSync);
export const Maximize2 = icon(PnxExpand);
export const MessageSquare = icon(PnxChat);
export const Monitor = icon(PnxDesktop);
export const MoreHorizontal = icon(PnxMore);
export const MousePointerClick = icon(PnxCursor);
export const Package = icon(BoxRegular);
export const PanelLeftClose = icon(PnxPanelLeftClose);
export const PanelRight = icon(PnxPanelRight);
export const Pencil = icon(PnxEdit);
export const Pin = icon(PnxPin);
export const RefreshCw = icon(PnxSync);
export const RotateCcw = icon(PnxRefreshBack);
export const RotateCw = icon(PnxRefresh);
export const ScrollText = icon(DocumentBulletListRegular);
export const Share2 = icon(PnxShare);
export const ShieldAlert = icon(PnxShieldError);
export const ShieldCheck = icon(PnxShield);
export const SlidersHorizontal = icon(PnxOptions);
export const StickyNote = icon(PnxNote);
export const Terminal = icon(PnxTerminal);
export const Trash2 = icon(PnxDelete);
export const Type = icon(PnxTextFont);
export const Undo2 = icon(PnxUndo);
export const X = icon(PnxDismiss);
export const Zap = icon(PnxFlash);
