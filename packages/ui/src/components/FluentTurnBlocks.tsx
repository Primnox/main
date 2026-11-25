import { useState } from 'react';
import {
  Accordion,
  AccordionHeader,
  AccordionItem,
  AccordionPanel,
  Body1,
  Body1Strong,
  Button,
  Caption1,
  MessageBar,
  MessageBarBody,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { QuestionCircleRegular, ShieldCheckmarkRegular } from '@fluentui/react-icons';
import { WaitingPip } from './FluidLoaders';
import type { PermissionRequest, ScrubItem, UserQuestion } from '../types';

const useStyles = makeStyles({
  block: { marginTop: tokens.spacingVerticalM },
  scrubList: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, margin: 0, padding: 0, listStyle: 'none' },
  scrubRow: { display: 'flex', alignItems: 'baseline', gap: tokens.spacingHorizontalS },
  scrubLabel: { flex: 'none', width: '84px', color: tokens.colorNeutralForeground3, overflow: 'hidden', textOverflow: 'ellipsis' },
  scrubOriginal: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  scrubArrow: { flex: 'none', color: tokens.colorNeutralForeground3 },
  scrubPlaceholder: { flex: 'none', fontFamily: tokens.fontFamilyMonospace, fontSize: tokens.fontSizeBase200, color: tokens.colorBrandForeground1 },
  note: { display: 'block', color: tokens.colorNeutralForeground3, marginBottom: tokens.spacingVerticalS },
  card: {
    position: 'relative',
    marginTop: tokens.spacingVerticalM,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    overflowWrap: 'anywhere',
  },
  cardHead: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, marginBottom: tokens.spacingVerticalXS },
  /* `anywhere`: a permission to open a link carries the whole URL, which has
     no spaces to break at and ran out of the card and under the side panel. */
  detail: { display: 'block', color: tokens.colorNeutralForeground2, marginBottom: tokens.spacingVerticalM, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' },
  code: {
    margin: `0 0 ${tokens.spacingVerticalM}`,
    padding: tokens.spacingHorizontalS,
    maxHeight: '240px',
    overflow: 'auto',
    whiteSpace: 'pre',
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase200,
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
  },
  options: { display: 'flex', gap: tokens.spacingHorizontalS, flexWrap: 'wrap' },
  resolved: { color: tokens.colorNeutralForeground3 },
});

/* What the Privacy Mirror replaced before the turn left the device.
 *
 * The runtime has always emitted this (`privacy.scrub` -> turn.privacyScrub);
 * the rewritten chat surface simply never rendered it, which left the
 * scrubber something you had to take on faith. The whole claim of the product
 * is that you don't.
 *
 * Collapsed by default, count always visible: this is evidence, not the
 * answer — and the panel holds the real values, which is exactly what someone
 * reading over a shoulder should not get for free.
 */
export function PrivacyMirror({ items }: { items: ScrubItem[] }) {
  const styles = useStyles();
  if (items.length === 0) return null;

  return (
    <Accordion collapsible className={styles.block}>
      <AccordionItem value="privacy">
        <AccordionHeader icon={<ShieldCheckmarkRegular />}>
          <Caption1>Privacy Mirror · {items.length} scrubbed</Caption1>
        </AccordionHeader>
        <AccordionPanel>
          <Caption1 className={styles.note}>
            Stayed on this device — the model saw the placeholder on the right.
          </Caption1>
          <ul className={styles.scrubList}>
            {items.map((it, i) => (
              <li key={`${it.placeholder}-${i}`} className={styles.scrubRow}>
                <Caption1 className={styles.scrubLabel} title={it.label}>
                  {it.label}
                </Caption1>
                <Caption1 className={styles.scrubOriginal} title={it.original}>
                  {it.original}
                </Caption1>
                <span className={styles.scrubArrow} aria-hidden="true">
                  →
                </span>
                <span className={styles.scrubPlaceholder}>{it.placeholder}</span>
              </li>
            ))}
          </ul>
        </AccordionPanel>
      </AccordionItem>
    </Accordion>
  );
}

/* A permission the runtime is waiting on. Rendering this is not cosmetic: an
 * unrendered request is one the user cannot grant, so the turn waits on input
 * it never asked for visibly. `auto` requests were already decided by policy
 * and are shown as a record rather than as a prompt.
 */
const RESOLVED_LABEL: Record<string, string> = {
  allow_once: 'Allow once',
  allow_turn: 'Allow for this turn',
  deny: "Don't allow",
};

export function PermissionPrompt({
  request,
  onResolve,
}: {
  request: PermissionRequest;
  onResolve: (requestId: string, choice: string) => Promise<unknown>;
}) {
  const styles = useStyles();
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  const choose = async (choice: string) => {
    setBusy(choice);
    setFailed(null);
    try {
      await onResolve(request.id, choice);
    } catch (e) {
      // Surfaced rather than swallowed: a choice that silently failed leaves
      // the turn stuck with no sign that anything went wrong.
      setFailed(e instanceof Error ? e.message : 'Could not send that choice.');
    } finally {
      setBusy(null);
    }
  };

  // Policy already decided an automatic grant, and the execution row below
  // records what ran. A full card per call repeated the code and the sandbox
  // line for nothing a person had to do.
  if (request.auto || request.resolved === 'allow_auto') return null;

  return (
    <div className={styles.card}>
      <div className={styles.cardHead}>
        <ShieldCheckmarkRegular />
        <Body1Strong>{request.action}</Body1Strong>
      </div>
      <Body1 className={styles.detail}>{request.detail}</Body1>
      {request.code && <pre className={styles.code}>{request.code}</pre>}

      {request.resolved ? (
        <Caption1 className={styles.resolved}>
          {`You chose · ${request.options.find((o) => o.id === request.resolved)?.label ?? RESOLVED_LABEL[request.resolved] ?? request.resolved}`}
        </Caption1>
      ) : (
        <>
          <div className={styles.options}>
            {request.options.map((o) => (
              <Button key={o.id} appearance={o.id === 'allow' ? 'primary' : 'secondary'} disabled={busy !== null} onClick={() => choose(o.id)}>
                {o.label}
              </Button>
            ))}
          </div>
          {failed && (
            <MessageBar intent="error" layout="multiline" style={{ marginTop: tokens.spacingVerticalS }}>
              <MessageBarBody>{failed}</MessageBarBody>
            </MessageBar>
          )}
        </>
      )}
    </div>
  );
}

/* A question the model asked mid-turn. Deliberately not styled like a
 * permission: a permission is a safety decision where the cautious answer is
 * always available, a question has no cautious answer, only the right one.
 *
 * Choosing answers the question itself: the turn is parked on this job id,
 * and /permissions/{request_id} resolves a question as well as a permission
 * (the broker checks the option id against the question's own options). This
 * used to send the option's label as a new message instead — which queued
 * behind the very turn that was waiting, and the question timed out
 * unanswered ten minutes later.
 */
export function QuestionPrompt({
  question,
  onAnswer,
}: {
  question: UserQuestion;
  onAnswer: (questionId: string, optionId: string) => Promise<unknown>;
}) {
  const styles = useStyles();
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);

  const answer = async (optionId: string) => {
    setBusy(optionId);
    setFailed(null);
    try {
      await onAnswer(question.id, optionId);
    } catch (e) {
      setFailed(e instanceof Error ? e.message : 'Could not send that answer.');
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className={mergeClasses('pnx-ask', styles.card)}>
      {/* Y2: a drop resting on the card, hopping now and then — your turn, not "busy". */}
      {!busy && <WaitingPip />}
      <div className={styles.cardHead}>
        <QuestionCircleRegular />
        <Body1Strong>{question.question}</Body1Strong>
      </div>

      {question.answered ? (
        <Caption1 className={styles.resolved}>
          You chose · {question.options.find((o) => o.id === question.answered)?.label ?? question.answered}
        </Caption1>
      ) : (
        <>
          <div className={styles.options}>
            {question.options.map((o) => (
              <Button key={o.id} appearance="secondary" disabled={busy !== null} onClick={() => answer(o.id)}>
                {o.label}
              </Button>
            ))}
          </div>
          {failed && (
            <MessageBar intent="error" layout="multiline" style={{ marginTop: tokens.spacingVerticalS }}>
              <MessageBarBody>{failed}</MessageBarBody>
            </MessageBar>
          )}
        </>
      )}
    </div>
  );
}
