/* Primnox icon family: fluid drawings, 1.5px round stroke, two masters (20 and 16).
 * Generated from design-system/icons/specimen (make_specimen.py); see design-system/icons/FAMILY.md.
 * Props match Fluent icons (fontSize, className, aria-*), so they swap in place. A numeric
 * fontSize of 16 or less draws the 16 master, which keeps the stroke at 1.5px instead of
 * scaling it down. Colour comes from currentColor. */
import { forwardRef } from 'react';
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
        {...props}
      >
        {is16 ? small : big}
      </svg>
    );
  });
  Icon.displayName = display;
  return Icon;
}

export const PnxSearch = make('PnxSearch',
  <><circle cx="8.5" cy="8.5" r="5.5"/><path d="M12.6 12.8 C14.2 14.2 15.4 15.6 17 17.2"/></>,
  <><circle cx="6.80" cy="6.80" r="4.40"/><path d="M10.08 10.24 C11.36 11.36 12.32 12.48 13.6 13.76"/></>,
);

export const PnxDocument = make('PnxDocument',
  <><path d="M5 6 A3.5 3.5 0 0 1 8.5 2.5 H10.8 A3.5 3.5 0 0 1 13.3 3.5 L14 4.2 A3.5 3.5 0 0 1 15 6.7 V14 A3.5 3.5 0 0 1 11.5 17.5 H8.5 A3.5 3.5 0 0 1 5 14 Z"/><path d="M11.2 2.8 V5.2 A1.2 1.2 0 0 0 12.4 6.4 H14.8"/><path d="M7.6 11 C8.8 10 10 12 11.2 11 S12.4 10.4 12.6 11"/><path d="M7.6 14 H10.4"/></>,
  <><path d="M4 4.8 A2.8 2.8 0 0 1 6.8 2 H8.64 A2.8 2.8 0 0 1 10.64 2.8 L11.2 3.36 A2.8 2.8 0 0 1 12 5.36 V11.2 A2.8 2.8 0 0 1 9.2 14 H6.8 A2.8 2.8 0 0 1 4 11.2 Z"/><path d="M8.96 2.24 V4.16 A0.96 0.96 0 0 0 9.92 5.12 H11.84"/><path d="M6.08 10 H9.92"/></>,
);

export const PnxSend = make('PnxSend',
  <><path d="M3.6 4.4 C3.4 3.4 4.4 2.9 5.2 3.4 L16 9.2 C16.9 9.7 16.9 10.3 16 10.8 L5.2 16.6 C4.4 17.1 3.4 16.6 3.6 15.6 C3.9 13.8 4.6 11.6 6 10 C4.6 8.4 3.9 6.2 3.6 4.4 Z"/></>,
  <><path d="M2.88 3.52 C2.72 2.72 3.52 2.32 4.16 2.72 L12.8 7.36 C13.52 7.76 13.52 8.24 12.8 8.64 L4.16 13.28 C3.52 13.68 2.72 13.28 2.88 12.48 C3.12 11.04 3.68 9.28 4.8 8 C3.68 6.72 3.12 4.96 2.88 3.52 Z"/></>,
);

export const PnxCopy = make('PnxCopy',
  <><path d="M3 11 A3.5 3.5 0 0 1 6.5 7.5 H9 A3.5 3.5 0 0 1 12.5 11 V14 A3.5 3.5 0 0 1 9 17.5 H6.5 A3.5 3.5 0 0 1 3 14 Z"/><path d="M7.5 7.5 V6 A3.5 3.5 0 0 1 11 2.5 H13.5 A3.5 3.5 0 0 1 17 6 V9 A3.5 3.5 0 0 1 13.5 12.5 H12.5"/></>,
  <><path d="M2.4 8.8 A2.8 2.8 0 0 1 5.2 6 H7.2 A2.8 2.8 0 0 1 10 8.8 V11.2 A2.8 2.8 0 0 1 7.2 14 H5.2 A2.8 2.8 0 0 1 2.4 11.2 Z"/><path d="M6 6 V4.8 A2.8 2.8 0 0 1 8.8 2 H10.8 A2.8 2.8 0 0 1 13.6 4.8 V7.2 A2.8 2.8 0 0 1 10.8 10 H10"/></>,
);

export const PnxChat = make('PnxChat',
  <><path d="M10 3.5 C13.8 3.5 17 6 17 9.4 C17 12.8 13.8 15.3 10 15.3 C9.3 15.3 8.6 15.2 8 15 L5.2 16.8 C4.7 17.1 4.2 16.6 4.4 16.1 L5.2 13.9 C3.9 12.9 3 11.3 3 9.4 C3 6 6.2 3.5 10 3.5 Z"/></>,
  <><path d="M8 2.8 C11.04 2.8 13.6 4.8 13.6 7.52 C13.6 10.24 11.04 12.24 8 12.24 C7.44 12.24 6.88 12.16 6.4 12 L4.16 13.44 C3.76 13.68 3.36 13.28 3.52 12.88 L4.16 11.12 C3.12 10.32 2.4 9.04 2.4 7.52 C2.4 4.8 4.96 2.8 8 2.8 Z"/></>,
);

export const PnxMemory = make('PnxMemory',
  <><path d="M10.00 2.60 C10.00 2.60 4.60 8.00 4.60 12.00 a5.40 5.40 0 0 0 10.80 0 C15.40 8.00 10.00 2.60 10.00 2.60 Z"/><path d="M7.60 12.40 a2.40 2.40 0 0 0 2.40 2.40"/></>,
  <><path d="M8.00 2.08 C8.00 2.08 3.68 6.40 3.68 9.60 a4.32 4.32 0 0 0 8.64 0 C12.32 6.40 8.00 2.08 8.00 2.08 Z"/></>,
);
