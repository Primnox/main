import { useEffect, useState } from 'react';

const MINUTE = 60_000;

/** The time, told again as each minute turns, so what is said in minutes stays true while it is
 *  looked at. Nothing runs while the window is hidden; coming back tells it at once. */
export function useMinute(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    let timer = 0;
    const tell = () => {
      window.clearTimeout(timer);
      if (document.hidden) return;
      setNow(Date.now());
      timer = window.setTimeout(tell, MINUTE - (Date.now() % MINUTE));
    };
    timer = window.setTimeout(tell, MINUTE - (Date.now() % MINUTE));
    document.addEventListener('visibilitychange', tell);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener('visibilitychange', tell);
    };
  }, []);
  return now;
}
