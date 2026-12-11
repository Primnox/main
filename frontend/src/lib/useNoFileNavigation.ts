import { useEffect } from 'react';

/* A file dropped anywhere that isn't a drop target makes the browser open it,
 * which leaves the app and loses whatever was on screen. */
export function useNoFileNavigation(): void {
  useEffect(() => {
    const guard = (e: DragEvent) => {
      if (e.defaultPrevented || !Array.from(e.dataTransfer?.types ?? []).includes('Files')) return;
      e.preventDefault();
      if (e.type === 'dragover' && e.dataTransfer) e.dataTransfer.dropEffect = 'none';
    };
    window.addEventListener('dragover', guard);
    window.addEventListener('drop', guard);
    return () => {
      window.removeEventListener('dragover', guard);
      window.removeEventListener('drop', guard);
    };
  }, []);
}
