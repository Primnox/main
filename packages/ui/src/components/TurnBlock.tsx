/* One turn: the user's message, the reply, and — critically — its own status.
   There is no global "thinking" indicator anywhere in this file (CRS §5.3). */
import { Suspense, lazy, useContext, useState } from 'react';
import { motion } from 'motion/react';
import { Ban, Check, ChevronRight, Loader2, Terminal } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { useHost } from '../host';
import { COMPUTER_TOOLS, TERMINAL, type Turn } from '../types';
import { CanvasContext, ViewerContext } from '../lib/contexts';
import { MD } from '../lib/md';
import { progressSteps, STATUS_COPY } from '../lib/status';
import { Attachment } from './Attachment';
import { ComputerBlock } from './ComputerBlock';
import { RegenerateButton } from './RegenerateButton';
/* Split out of the initial chunk. A document renders only when a turn
   produced one, and the viewer drags in the whole markdown/table/deck stack
   behind it — on a host with no workspaces that is pure weight on first
   paint, and on one with them it is weight before the first document. */
const Canvas = lazy(() => import('./Canvas').then(m => ({ default: m.Canvas })));
import { CopyButton } from './CopyButton';
import { QuestionBlock } from './QuestionBlock';
import { formatElapsed, useElapsed } from '../lib/useElapsed';
import { ExecutionBlock } from './ExecutionBlock';
import { PermissionBlock } from './PermissionBlock';
import { PlanBlock } from './PlanBlock';
import { ThinkingBlock } from './ThinkingBlock';
import { PrivacyMirrorBlock } from './PrivacyMirrorBlock';
import { ToolRow } from './ToolRow';
import { RecoveryBlock } from './RecoveryBlock';

/* What a turn says about itself while it is still running — AgentStatus
 * Level 1 (frontend/src/components/proto/agent-status/AgentStatus.tsx's
 * `Level1Glance`): status word + elapsed time, always visible while the turn
 * is live.
 *
 * The spinner alone could not do this job. It is a CSS animation, so it turns
 * at the same rate whether tokens are arriving, the provider has hung, or the
 * socket has dropped — "working" and "wedged" rendered identically, and on a
 * local 7B that partially offloads to CPU the honest answer is often "working,
 * slowly". The elapsed count can only advance if the turn is genuinely still
 * open, so it is the part that carries information.
 *
 * `aria-live="polite"` with the seconds deliberately OUTSIDE it: announcing a
 * new number every second would make a screen reader unusable. The status word
 * is what gets announced, when it changes.
 *
 * `onToggle` is optional so the signature stays backward compatible with the
 * bare `<LiveStatus turn={turn} />` call this used to be: omit it and this
 * renders exactly as it always did, a plain live region with no expand
 * affordance. The one call site below always supplies it, which is what
 * turns Level 1 from a dead end into "always visible, click to go deeper" —
 * the progression the prototype defines, wired to Level 2 underneath.
 */
function LiveStatus({ turn, expanded, onToggle }: {
  turn: Turn; expanded?: boolean; onToggle?: () => void;
}) {
  const seconds = useElapsed(turn.createdAt, true);
  const content = (
    <>
      <Loader2 size={10} className="px-spin shrink-0" aria-hidden="true" />
      <span aria-live="polite">{STATUS_COPY[turn.status] ?? turn.status}</span>
      {seconds > 0 && (
        <span className="tabular-nums text-on-surface/50" aria-hidden="true">
          · {formatElapsed(seconds)}
        </span>
      )}
      {onToggle && (
        <ChevronRight size={11} aria-hidden="true"
          className={`shrink-0 text-on-surface/30 transition-transform duration-150 ${expanded ? 'rotate-90' : ''}`} />
      )}
    </>
  );

  if (!onToggle) {
    return <p className="px-label mb-2 flex items-center gap-1.5">{content}</p>;
  }

  return (
    <button type="button" onClick={onToggle} aria-expanded={expanded}
      aria-label={`${expanded ? 'Hide' : 'Show'} turn progress`}
      className="px-label mb-2 flex items-center gap-1.5 hover:text-on-surface transition-colors duration-150">
      {content}
    </button>
  );
}

/* Level 2 — AgentStatus's expand view, on demand from Level 1's chevron.
 *
 * Only the progress steps are wired here. The prototype's `Level2Expanded`
 * also renders `recentFiles` and a `warning` block, and both are left out
 * deliberately rather than fabricated:
 *
 * - `recentFiles` has a real source (this turn's own `executions[].artifacts`
 *   and `assets`) but it is already rendered inline in this exact turn — the
 *   `Attachment` chips below and each `ExecutionBlock`'s own artifact
 *   buttons. A third listing here would repeat what is already on screen
 *   rather than add anything.
 * - `warning` has no real per-turn source. Nothing in
 *   backend/primnox2/kernel/events.py's CONVERSATION_KINDS carries a
 *   turn-scoped warning — sandbox/circuit-breaker/provider state is
 *   conversation- or app-wide health (ContextRail's own Context section
 *   reads it off `health`, which this component is never passed), not
 *   something the runtime emits per turn. `turn.error` is the one thing that
 *   is turn-scoped, and it already has RecoveryBlock below.
 *
 * Progress mirrors ContextRail's own Progress section exactly — same steps,
 * same "done" rule — via the shared `progressSteps()` in lib/status.ts, so a
 * turn's status while the rail is closed is not information you can only get
 * by opening it.
 */
function LiveStatusDetail({ turn }: { turn: Turn }) {
  const steps = progressSteps(turn.status);
  return (
    <div className="mb-2 rounded-xl border border-on-surface/[0.09] bg-on-surface/[0.02] px-3.5 py-3">
      <p className="px-label mb-2">Progress</p>
      <ol className="space-y-1.5">
        {steps.map(s => (
          <li key={s.label} className="flex items-center gap-2.5 text-[11px]">
            {s.done
              ? <Check size={12} className="text-primary shrink-0" aria-hidden="true" />
              : <Loader2 size={12} className="text-on-surface/50 px-spin shrink-0" aria-hidden="true" />}
            <span className={s.done ? 'text-on-surface/55' : 'text-on-surface/80'}>{s.label}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function TurnBlock({ turn }: { turn: Turn }) {
  const host = useHost();
  const live = !TERMINAL.includes(turn.status);
  const openAsset = useContext(ViewerContext);
  const openCanvas = useContext(CanvasContext);
  const [recoveryDismissed, setRecoveryDismissed] = useState(false);
  const [statusExpanded, setStatusExpanded] = useState(false);
  /* The entrance uses the full transform string, not Motion's `y` shorthand.
     The shorthand is not hardware-accelerated: it runs on the main thread,
     and this is the one entrance that fires on every single turn, while
     tokens are still streaming into the element above it. `translate3d`
     keeps it on the compositor. ease-out because it is an entrance - the
     first frame is the one being watched. */
  return (
    <motion.div
      initial={{ opacity: 0, transform: 'translate3d(0, 8px, 0)' }}
      animate={{ opacity: 1, transform: 'translate3d(0, 0, 0)' }}
      transition={{ duration: 0.2, ease: [0.23, 1, 0.32, 1] }}
      className="mb-8">

      <div className="flex justify-end mb-4">
        <div className="max-w-[80%] bg-on-surface/[0.07] border border-on-surface/[0.08] rounded-2xl rounded-br-sm px-4 py-2.5">
          <p className="text-sm leading-6 whitespace-pre-wrap">{turn.userText}</p>
        </div>
      </div>

      <div className="flex gap-3">
        <div className="w-6 shrink-0 mt-0.5">
          <div className="w-6 h-6 rounded-full bg-primary/15 border border-primary/25 flex items-center justify-center">
            <Terminal size={11} className="text-primary/70" />
          </div>
        </div>

        <div className="flex-1 min-w-0">
          {live && (
            <>
              <LiveStatus turn={turn} expanded={statusExpanded}
                onToggle={() => setStatusExpanded(e => !e)} />
              {statusExpanded && <LiveStatusDetail turn={turn} />}
            </>
          )}

          {/* Before the reasoning and the reply, because it describes the
              request on its way OUT — what the model was given, which is the
              thing you want to know before you read what it said back. */}
          {turn.privacyScrub.length > 0 && <PrivacyMirrorBlock items={turn.privacyScrub} />}
          {turn.thinking && <ThinkingBlock thinking={turn.thinking} live={live} />}
          {turn.plan && <PlanBlock plan={turn.plan} />}
          {turn.permissions.map(p => <PermissionBlock key={p.id} p={p} />)}
          {turn.questions.map(q => <QuestionBlock key={q.id} q={q} />)}
          {/* Each approved window gets its own timeline. The desktop tools are
              filtered out of the generic tool rows below because they are
              already rendered here, as actions against the window they
              happened in — a `type_into` row on its own says what was asked
              for, not what it touched. */}
          {turn.computer.map(s => <ComputerBlock key={s.id} session={s} />)}
          {turn.toolCalls
            .filter(c => !COMPUTER_TOOLS.has(c.name))
            .map((c, i) => <ToolRow key={`${c.name}-${i}`} call={c} />)}
          {turn.executions.map(x => <ExecutionBlock key={x.id} execution={x} />)}

          {/* Files read the same way documents do: press the name, the file
              opens where it is. They were chips that threw a full-screen
              modal, so looking at an attachment meant covering the
              conversation it belonged to. The modal is still one press away
              for a deck or a PDF worth working through. */}
          {turn.assets.map(a => (
            <Attachment key={a.id} asset={a}
              onExpand={() => openAsset({ id: a.id, name: a.name })} />
          ))}

          {/* A document the model authored, rendered here, in the turn that
              produced it. This was a <span>: the UI announced a workspace
              existed and gave you no way to read it, which is the same as not
              shipping the feature. Then it was a chip that opened a side
              panel, which put the artifact somewhere other than where it was
              made. A document is part of what the turn said, so it reads
              inline; the expand control is there for when the wider measure
              is genuinely wanted. */}
          {turn.workspaces.length > 0 && (
            <Suspense fallback={<p className="px-label">Opening document…</p>}>
              {turn.workspaces.map(w => (
                <Canvas key={w.id} id={w.id} variant="inline"
                  title={w.title} version={w.version}
                  onExpand={() => openCanvas(w.id)} />
              ))}
            </Suspense>
          )}

          {turn.assistantText && (
            /* The model's reply is reading, not telemetry — the one place
               besides the guides that steps out of the terminal face. */
            <div className="px-prose group/reply text-sm leading-6">
              <ReactMarkdown remarkPlugins={[remarkGfm]} components={MD}>{turn.assistantText}</ReactMarkdown>
              {/* Only once the reply is finished. A copy button on a streaming
                  answer hands over half a sentence, and the button appearing
                  mid-stream reads as the reply having ended.
                  Always visible, not hover-revealed: a hover-only action row
                  has no equivalent on a touch device — there is no hover
                  state to reveal it, so the action is unreachable, not just
                  inconvenient. */}
              {!live && (
                <div className="mt-1.5 -ml-2 flex items-center gap-0.5">
                  <CopyButton text={turn.assistantText} label="Copy reply" />
                  <RegenerateButton turnId={turn.id} />
                </div>
              )}
            </div>
          )}

          {turn.status === 'cancelled' && (
            <p className="px-label mt-2 flex items-center gap-1.5">
              <Ban size={10} /> Stopped{turn.assistantText ? ' — partial reply kept' : ''}
            </p>
          )}

          {/* A failure renders as a failure, with recovery options.
              RecoveryBlock handles error classification, retry logic,
              and actionable recovery paths. */}
          {turn.error && !recoveryDismissed && (
            <div className="mt-2">
              <RecoveryBlock
                error={turn.error}
                onRetry={() => host.retry(turn.id)}
                onDismiss={() => setRecoveryDismissed(true)}
                // The count comes off the error, not out of the view. It is the
                // depth of the retry chain the backend walked, so a third retry
                // says "Attempt 3" — and no denominator, because a user retry
                // makes a new turn and nothing caps how many.
                context={turn.error.attempt !== undefined
                  ? { attempt: turn.error.attempt }
                  : undefined}
              />
            </div>
          )}
        </div>
      </div>
    </motion.div>
  );
}
