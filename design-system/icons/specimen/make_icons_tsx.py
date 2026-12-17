"""Writes packages/ui/src/icons/index.tsx from candidates/*-fluid-20.svg and *-fluid16-16.svg.
Run after make_specimen.py."""
import re, pathlib
HERE = pathlib.Path(__file__).parent
C = HERE / "candidates"
OUT = HERE.parents[2] / "packages/ui/src/icons/index.tsx"
NAMES = {"search": "PnxSearch", "document": "PnxDocument", "send": "PnxSend", "copy": "PnxCopy", "chat": "PnxChat",
         "memory": "PnxMemory", "add": "PnxAdd", "dismiss": "PnxDismiss", "check": "PnxCheck",
         "chevron-down": "PnxChevronDown", "chevron-right": "PnxChevronRight", "delete": "PnxDelete",
         "refresh": "PnxRefresh", "refresh-ccw": "PnxRefreshBack", "open": "PnxOpen", "download": "PnxDownload", "edit": "PnxEdit",
         "more": "PnxMore", "globe": "PnxGlobe", "folder": "PnxFolder", "chevron-left": "PnxChevronLeft", "code": "PnxCode", "warning": "PnxWarning",
         "pin": "PnxPin", "history": "PnxHistory", "eye": "PnxEye", "eye-off": "PnxEyeOff", "shield": "PnxShield", "keyboard": "PnxKeyboard",
         "lightbulb": "PnxLightbulb", "check-circle": "PnxCheckCircle", "help": "PnxHelp", "upload": "PnxUpload", "sync": "PnxSync",
         "undo": "PnxUndo", "sparkle": "PnxSparkle", "settings": "PnxSettings",
         "tasklist": "PnxTaskList",
         "document-edit": "PnxDocumentEdit",
         "terminal": "PnxTerminal",
         "desktop": "PnxDesktop",
         "cursor": "PnxCursor",
         "branch": "PnxBranch",
         "rename": "PnxRename",
         "panel-left": "PnxPanelLeft",
         "panel-left-close": "PnxPanelLeftClose",
         "panel-right": "PnxPanelRight",
         "folder-open": "PnxFolderOpen",
         "wand": "PnxWand",
         "stop": "PnxStop",
         "lock": "PnxLock",
         "lock-open": "PnxLockOpen",
         "image": "PnxImage",
         "clock": "PnxClock",
         "archive": "PnxArchive",
         "arrow-up": "PnxArrowUp",
         "arrow-right": "PnxArrowRight",
         "arrow-down": "PnxArrowDown",
         "arrow-left": "PnxArrowLeft",
         "chevron-up": "PnxChevronUp",
         "minus": "PnxMinus",
         "play": "PnxPlay",
         "circle": "PnxCircle",
         "calendar": "PnxCalendar",
         "info": "PnxInfo",
         "error-circle": "PnxErrorCircle",
         "bookmark": "PnxBookmark",
         "sun": "PnxSun",
         "moon": "PnxMoon",
         "attach": "PnxAttach",
         "flash": "PnxFlash",
         "location": "PnxLocation",
         "wrench": "PnxWrench",
         "plug": "PnxPlug",
         "organization": "PnxOrganization",
         "note": "PnxNote",
         "expand": "PnxExpand",
         "collapse": "PnxCollapse",
         "usage": "PnxUsage",
         "thumb-up": "PnxThumbUp",
         "thumb-down": "PnxThumbDown",
         "text-t": "PnxTextT",
         "text-font": "PnxTextFont",
         "list": "PnxList",
         "share": "PnxShare",
         "record": "PnxRecord",
         "ban": "PnxBan",
         "key": "PnxKey",
         "emoji": "PnxEmoji",
         "folder-add": "PnxFolderAdd",
         "options": "PnxOptions",
         "shield-error": "PnxShieldError",
         "shield-key": "PnxShieldKey",
         "document-search": "PnxDocumentSearch",
         "book": "PnxBook",
         "box": "PnxBox",
         "bug": "PnxBug",
         "comment": "PnxComment",
         "chat-multiple": "PnxChatMultiple",
         "chat-add": "PnxChatAdd",
         "print": "PnxPrint",
         "square": "PnxSquare",
         "speaker": "PnxSpeaker",
         "music": "PnxMusic",
         "video": "PnxVideo",
         "paintbrush": "PnxPaintbrush",
         "mention": "PnxMention",
         "person": "PnxPerson",
         "people": "PnxPeople",
         "pin-off": "PnxPinOff",
         "record-stop": "PnxRecordStop",
         "shield-prohibited": "PnxShieldProhibited",
         "text-lines": "PnxTextLines",
         "quote": "PnxQuote",
         "arrow-swap": "PnxArrowSwap",
         "contrast": "PnxContrast",
         "chip": "PnxChip",
         "window-new": "PnxWindowNew",
         "slides": "PnxSlides", "hand": "PnxHand", "phone": "PnxPhone",
         "table": "PnxTable",
         "palette": "PnxPalette",
         "chart": "PnxChart",
         "board": "PnxBoard",
         "redo": "PnxRedo",
         "list-number": "PnxListNumber",
         "frame": "PnxFrame",
         "timer": "PnxTimer",
         "connector": "PnxConnector",
         "line": "PnxLine",
         "align-left": "PnxAlignLeft",
         "align-center": "PnxAlignCenter",
         "align-right": "PnxAlignRight",
         "bold": "PnxBold",
         "italic": "PnxItalic",
         "underline": "PnxUnderline",
         "strike": "PnxStrike",
         "fill": "PnxFill",
         "dropdown": "PnxDropdown",
         "checkbox": "PnxCheckbox"}

# Filled variants: the "on" state of the same concept. The body is filled with currentColor and the
# inner detail is cut out with a mask, so it works on any background and theme.
FILLED = {
    "PnxCheckCircleFilled": ('<circle cx="10" cy="10" r="6.8"/>', '<path d="M6.8 10.2 L9 12.4 L13.2 8"/>'),
    "PnxDismissCircleFilled": ('<circle cx="10" cy="10" r="6.8"/>', '<path d="M7.6 7.6 L12.4 12.4"/><path d="M12.4 7.6 L7.6 12.4"/>'),
    "PnxErrorCircleFilled": ('<circle cx="10" cy="10" r="6.8"/>', '<path d="M10 6.5 V10.5"/><path d="M10 13.2 H10.01"/>'),
    "PnxShieldFilled": (None, '<path d="M7.4 10 L9.2 11.8 L12.8 8.2"/>'),
    "PnxMemoryFilled": (None, '<path d="M7.6 12.4 a2.4 2.4 0 0 0 2.4 2.4"/>'),
    "PnxPinFilled": (None, ''),
    "PnxStopFilled": ('<rect x="5" y="5" width="10" height="10" rx="1.8"/>', ''),
    "PnxSendFilled": (None, ''),
    "PnxChatFilled": (None, ''),
    "PnxBookFilled": (None, ''),
    "PnxThumbUpFilled": (None, ''),
    "PnxThumbDownFilled": (None, ''),
    "PnxRecordStopFilled": ('<circle cx="10" cy="10" r="6.8"/>', '<rect x="7.5" y="7.5" width="5" height="5" rx="1" fill="#000" stroke="none"/>'),
}
FILLED_SRC = {"PnxBookFilled": "book", "PnxThumbUpFilled": "thumb-up", "PnxThumbDownFilled": "thumb-down", "PnxShieldFilled": "shield", "PnxMemoryFilled": "memory", "PnxPinFilled": "pin", "PnxSendFilled": "send", "PnxChatFilled": "chat"}

HEAD = '''/* Primnox icon family: fluid drawings, 1.5px round stroke, two masters (20 and 16).
 * Generated by design-system/icons/specimen/make_icons_tsx.py; see design-system/icons/FAMILY.md.
 * Props match Fluent icons (fontSize, className, aria-*), so they swap in place. A numeric
 * fontSize of 16 or less draws the 16 master, which keeps the stroke at 1.5px instead of
 * scaling it down. Colour comes from currentColor. Direction: chevrons and arrows must be
 * mirrored by the caller in right-to-left layouts. `data-pnx` names the drawing, so
 * styles/motion.css can give each one its own small move when its button is pointed at. */
import { forwardRef, useId } from 'react';
import type { SVGProps } from 'react';

export type PnxIconProps = Omit<SVGProps<SVGSVGElement>, 'ref'>;

function make(display: string, big: JSX.Element, small: JSX.Element) {
  const Icon = forwardRef<SVGSVGElement, PnxIconProps>(function Icon(props, ref) {
    const fs = typeof props.fontSize === 'string' ? parseFloat(props.fontSize) : props.fontSize;
    const is16 = typeof fs === 'number' && fs <= 16;
    return (
      <svg
        ref={ref}
        width="1em"
        height="1em"
        viewBox={is16 ? '0 0 16 16' : '0 0 20 20'}
        fill="none"
        stroke="currentColor"
        strokeWidth={1.5}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden={props['aria-label'] || props['aria-labelledby'] ? undefined : true}
        focusable="false"
        data-pnx={display.slice(3)}
        {...props}
      >
        {is16 ? small : big}
      </svg>
    );
  });
  Icon.displayName = display;
  return Icon;
}
'''
HELPER = '''
function makeFilled(display: string, body: JSX.Element, cut: JSX.Element | null) {
  const Icon = forwardRef<SVGSVGElement, PnxIconProps>(function Icon(props, ref) {
    const id = useId();
    return (
      <svg
        ref={ref}
        width="1em"
        height="1em"
        viewBox="0 0 20 20"
        fill="none"
        stroke="currentColor"
        strokeWidth={1.5}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden={props['aria-label'] || props['aria-labelledby'] ? undefined : true}
        focusable="false"
        data-pnx={display.slice(3)}
        {...props}
      >
        {cut ? (
          <>
            <mask id={id} maskUnits="userSpaceOnUse" x="0" y="0" width="20" height="20">
              <rect width="20" height="20" fill="#fff" stroke="none" />
              <g stroke="#000">{cut}</g>
            </mask>
            <g mask={`url(#${id})`} fill="currentColor">{body}</g>
          </>
        ) : (
          <g fill="currentColor">{body}</g>
        )}
      </svg>
    );
  });
  Icon.displayName = display;
  return Icon;
}
'''
inner = lambda f: re.search(r"<svg[^>]*>(.*)</svg>", (C / f).read_text(), re.S).group(1).strip()
out = HEAD + HELPER
for g, n in NAMES.items():
    out += f"\nexport const {n} = make('{n}',\n  <>{inner(f'{g}-fluid-20.svg')}</>,\n  <>{inner(f'{g}-fluid16-16.svg')}</>,\n);\n"
for n, (body, cut) in FILLED.items():
    if body is None:
        body = inner(f'{FILLED_SRC[n]}-fluid-20.svg')
        if n in ('PnxShieldFilled', 'PnxMemoryFilled'):
            body = body.split('<path d=')[0] + '<path d=' + body.split('<path d=')[1].split('/>')[0] + '/>' if False else '<path d=' + body.split('<path d=')[1].split('/>')[0] + '/>'
    cutx = f"<>{cut}</>" if cut else "null"
    out += f"\nexport const {n} = makeFilled('{n}',\n  <>{body}</>,\n  {cutx},\n);\n"
out += '''
/* Fixed-size aliases for call sites that used Fluent's Name16Regular / Name20Regular. */
function sized(Icon: ReturnType<typeof make>, n: number, display: string) {
  const Sized = forwardRef<SVGSVGElement, PnxIconProps>(function Sized(props, ref) {
    return <Icon ref={ref} fontSize={n} {...props} />;
  });
  Sized.displayName = display;
  return Sized;
}
'''
for n in list(NAMES.values()) + list(FILLED):
    for sz in (12, 16, 20, 24):
        out += f"export const {n}{sz} = sized({n}, {sz}, '{n}{sz}');\n"
OUT.write_text(out)
print("wrote", OUT)
