import { useRef, useState, type HTMLAttributes } from 'react';
import { Tooltip, type TooltipProps } from '@fluentui/react-components';

/* The full text of something cut off with an ellipsis, on hover or focus —
 * and only when it is cut off. A tooltip repeating a title that is already
 * fully visible is noise, so the tooltip asks the element whether its text
 * overflows each time it is about to open.
 *
 * "inaccessible" because the text is never removed, only clipped: a screen
 * reader already reads the whole of it, and a description would read it
 * twice. */
export function useOverflowTooltip<T extends HTMLElement>() {
  const ref = useRef<T>(null);
  const [visible, setVisible] = useState(false);
  const onVisibleChange: TooltipProps['onVisibleChange'] = (_, data) => {
    const el = ref.current;
    setVisible(data.visible && !!el && el.scrollWidth > el.clientWidth + 1);
  };
  return { ref, tooltipProps: { visible, onVisibleChange, relationship: 'inaccessible' as const } };
}

/** A single-line span (its className supplies the ellipsis) with the full text on hover when it is cut off.
 *  `suppressed` keeps it shut while something else sits over the text, such
 *  as a menu opened at the pointer: an open tooltip also takes the first Escape. */
export function OverflowText({
  text,
  positioning,
  suppressed,
  children,
  ...rest
}: { text: string; positioning?: TooltipProps['positioning']; suppressed?: boolean } & HTMLAttributes<HTMLSpanElement>) {
  const { ref, tooltipProps } = useOverflowTooltip<HTMLSpanElement>();
  return (
    <Tooltip content={text} positioning={positioning} {...tooltipProps} visible={tooltipProps.visible && !suppressed}>
      <span ref={ref} {...rest}>
        {children ?? text}
      </span>
    </Tooltip>
  );
}
