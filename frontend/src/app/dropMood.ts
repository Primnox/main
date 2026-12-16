/* Which mood a fact has. Only facts: the drop never acts out something that isn't happening.
 * What each one looks like is in dropBody.ts. */
export type Mood =
  | 'home' | 'idle' | 'night' | 'listening' | 'waiting' | 'gathering' | 'thinking' | 'writing'
  | 'tools' | 'web' | 'sandbox' | 'needs' | 'done' | 'error' | 'stopped' | 'forget' | 'bored' | 'birth' | 'proud';

type TurnFacts = { status: string; toolCalls?: { name: string; status: string }[] };

/** A tool's own mood, by the kind of work it is. */
export function toolMood(name: string): Mood {
  const t = name.toLowerCase();
  if (/memor|recall/.test(t)) return /forget|delete/.test(t) ? 'forget' : 'gathering';
  if (/web|browse|fetch|url|search_online/.test(t)) return 'web';
  if (/python|sandbox|execute|run_code|shell|terminal|command/.test(t)) return 'sandbox';
  return 'tools';
}

/** `remembers`: this build reads memory before it answers (the desktop). */
export function turnMood(t: TurnFacts | undefined, remembers: boolean): Mood {
  switch (t?.status) {
    case undefined:
      return 'idle';
    case 'queued':
      return 'waiting';
    case 'building_context':
      return remembers ? 'gathering' : 'thinking';
    case 'tool_running': {
      const running = [...(t.toolCalls ?? [])].reverse().find((c) => c.status === 'running');
      return running ? toolMood(running.name) : 'tools';
    }
    case 'streaming':
      return 'writing';
    case 'awaiting_input':
      return 'needs';
    case 'failed':
      return 'error';
    case 'cancelled':
      return 'stopped';
    case 'completed':
      return 'done';
    default:
      return 'thinking';
  }
}

/** Home, by the clock: sleepy from eleven until five. */
export const homeMood = (hour = new Date().getHours()): Mood => (hour >= 23 || hour < 5 ? 'night' : 'home');

/** Arriving words as a 0 to 1 pace: 60 characters in a tenth of a second is as fast as it shows. */
export const paceOf = (chars: number, ms: number) => Math.max(0.08, Math.min(1, chars / Math.max(16, ms) / 0.6));

/* Something that just happened, shown over whatever the drop was doing; then it goes on. */
let moment: Mood | null = null;
let passing: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();
const tell = () => listeners.forEach((f) => f());
export function happened(m: Mood, ms = 2600) {
  clearTimeout(passing);
  moment = m;
  tell();
  passing = setTimeout(() => {
    moment = null;
    tell();
  }, ms);
}
export const momentNow = () => moment;
export const onMoment = (f: () => void) => {
  listeners.add(f);
  return () => void listeners.delete(f);
};
