import { TERMINAL, type TurnStatus } from '../types';

// Plain words for each state. "Thinking" and "Writing" are separate on purpose:
// waiting on a slow provider and receiving a slow reply look identical under a
// single spinner, and telling them apart is most of what a status is for.
export const STATUS_COPY: Record<string, string> = {
  queued: 'Queued',
  building_context: 'Gathering context',
  thinking: 'Thinking',
  streaming: 'Writing',
  tool_running: 'Running a tool',
  awaiting_input: 'Waiting for you',
};

/** The pipeline states that have a fixed position in a turn's progress —
 *  ContextRail's Progress section and TurnBlock's Level 2 status detail both
 *  draw their step list from this, so the sequence lives in one place rather
 *  than two copies drifting apart. `tool_running` and `awaiting_input` sit
 *  outside it on purpose: a turn can revisit either any number of times, so
 *  neither has one fixed step to occupy. */
export const PROGRESS_ORDER: TurnStatus[] = ['queued', 'building_context', 'thinking', 'streaming'];

export type ProgressStep = { label: string; done: boolean };

/** One step per state in `PROGRESS_ORDER`, `done` once the turn has moved
 *  past it or finished altogether. Mirrors ContextRail's own computation
 *  exactly — including its one known gap: `tool_running` and
 *  `awaiting_input` fall outside `PROGRESS_ORDER`, so a turn sitting in
 *  either shows every step as not-yet-done even though queued/building
 *  context/thinking/streaming are, in practice, already behind it. Real
 *  progress reflects the runtime rather than a hardcoded three-stage guess;
 *  it does not yet claim to be a complete state machine. */
export function progressSteps(status: TurnStatus): ProgressStep[] {
  return PROGRESS_ORDER.map((s, i) => ({
    label: STATUS_COPY[s],
    done: TERMINAL.includes(status) || PROGRESS_ORDER.indexOf(status) > i,
  }));
}
