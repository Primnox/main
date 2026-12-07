import { useLayoutEffect, useRef } from 'react';

/* Where Code's sessions go in the sidebar. CodeView holds the sessions' state
   and portals their list into this element; the element reports itself so a
   second rail (the peek, the narrow-window overlay) never leaves the list
   pointing at one that is gone. */
export function CodeRailSlot({ onSlot }: { onSlot: (el: HTMLElement | null) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    onSlot(el);
    return () => onSlot(null);
    // onSlot is a state setter.
  }, [onSlot]);
  return <div ref={ref} className="pnx-code-slot" data-testid="code-rail-slot" />;
}
