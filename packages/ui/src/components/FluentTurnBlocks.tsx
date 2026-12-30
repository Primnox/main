import { useRef, useState, type KeyboardEvent } from 'react';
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
import { PnxHelp, PnxShield } from '../icons';
import { WaitingPip } from './FluidLoaders';
import type { PermissionRequest, ScrubItem, UserQuestion } from '../types';
import { hidSaid, hiddenKind } from '../lib/hidden';

const useStyles = makeStyles({
  block: { marginTop: tokens.spacingVerticalM },
  scrubList: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, margin: 0, padding: 0, listStyle: 'none' },
  scrubRow: { display: 'flex', alignItems: 'baseline', gap: tokens.spacingHorizontalS },
  scrubLabel: { flex: 'none', width: '150px', color: tokens.colorNeutralForeground3, overflow: 'hidden', textOverflow: 'ellipsis' },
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
        <AccordionHeader icon={<PnxShield />}>
          <Caption1>{hidSaid(items.length)}</Caption1>
        </AccordionHeader>
        <AccordionPanel>
          <Caption1 className={styles.note}>
            These stayed on this device. The model saw the placeholders on the right.
          </Caption1>
          <ul className={styles.scrubList}>
            {items.map((it, i) => (
              <li key={`${it.placeholder}-${i}`} className={styles.scrubRow}>
                <Caption1 className={styles.scrubLabel} title={hiddenKind(it.label)}>
                  {hiddenKind(it.label)}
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

  /* With focus inside the card, Ctrl+Enter allows once and Esc declines. Only
     from inside it: a key pressed anywhere else must never approve anything. */
  const onCardKey = (e: React.KeyboardEvent) => {
    if (request.resolved || busy !== null) return;
    const has = (id: string) => request.options.some((o) => o.id === id);
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && has('allow_once')) {
      e.preventDefault();
      e.stopPropagation();
      void choose('allow_once');
    } else if (e.key === 'Escape' && has('deny')) {
      e.preventDefault();
      e.stopPropagation();
      void choose('deny');
    }
  };

  return (
    <div className={styles.card} onKeyDown={onCardKey}>
      <div className={styles.cardHead}>
        <PnxShield />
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
            {/* Declining comes first, so Tab reaches the safe choice first. */}
            {[...request.options].sort((x, y) => Number(y.id === 'deny') - Number(x.id === 'deny')).map((o) => (
              <Button
                key={o.id}
                appearance={o.id === 'allow_once' ? 'primary' : 'secondary'}
                disabled={busy !== null}
                onClick={() => choose(o.id)}
                title={o.id === 'allow_once' ? 'Ctrl+Enter' : o.id === 'deny' ? 'Esc' : undefined}
              >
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
 * (the broker checks the option id against the question's own options).
 *
 * The options are the model's guess at the alternatives, so the card always
 * lets the person answer in their own words (`__text__` + text) or say none
 * of them fit. Each option is a whole row, numbered: 1–9 picks one while the
 * card has focus, ↑/↓ move between them.
 */
export const ANSWER_TEXT = '__text__';
export const ANSWER_UNCLEAR = '__unclear__';
const ENDED: Record<string, string> = {
  [ANSWER_UNCLEAR]: 'None of these',
  __timeout__: 'No answer in time',
  __cancelled__: 'Stopped before an answer',
  none: 'None of these',
};

const useAskStyles = makeStyles({
  rows: { display: 'flex', flexDirection: 'column', gap: '6px', marginTop: tokens.spacingVerticalS },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    width: '100%',
    textAlign: 'left',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: 'color-mix(in srgb, var(--colorNeutralBackground1) 70%, transparent)',
    color: tokens.colorNeutralForeground1,
    cursor: 'pointer',
    font: 'inherit',
    transition: 'border-color 0.16s ease, background-color 0.16s ease, transform 0.28s cubic-bezier(0.22, 1, 0.36, 1)',
    ':hover': {
      border: `${tokens.strokeWidthThin} solid color-mix(in srgb, var(--pnx-main, #8e95e1) 55%, transparent)`,
      backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 10%, transparent)',
      transform: 'translateX(2px)',
    },
    ':focus-visible': {
      outline: `2px solid ${tokens.colorBrandStroke1}`,
      outlineOffset: '1px',
    },
    ':disabled': { cursor: 'default', opacity: 0.6, transform: 'none' },
    '@media (prefers-reduced-motion: reduce)': { transition: 'none', ':hover': { transform: 'none' } },
  },
  picked: {
    border: `${tokens.strokeWidthThin} solid var(--pnx-main, #8e95e1)`,
    backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 16%, transparent)',
  },
  key: {
    flexShrink: 0,
    display: 'inline-grid',
    placeItems: 'center',
    width: '22px',
    height: '22px',
    borderRadius: '8px',
    fontSize: tokens.fontSizeBase200,
    fontWeight: tokens.fontWeightSemibold,
    color: 'var(--pnx-light, #c2c4ef)',
    backgroundColor: 'color-mix(in srgb, var(--pnx-main, #8e95e1) 18%, transparent)',
  },
  rowText: { display: 'flex', flexDirection: 'column', minWidth: 0 },
  rowHint: { color: tokens.colorNeutralForeground3 },
  own: { display: 'flex', gap: tokens.spacingHorizontalS, marginTop: tokens.spacingVerticalS, alignItems: 'flex-end' },
  ownInput: {
    flex: 1,
    minWidth: 0,
    resize: 'none',
    // As tall as the answer: a long one was written through a single line.
    fieldSizing: 'content',
    maxHeight: '160px',
    font: 'inherit',
    fontSize: tokens.fontSizeBase300,
    lineHeight: tokens.lineHeightBase300,
    color: tokens.colorNeutralForeground1,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} dashed ${tokens.colorNeutralStroke1}`,
    backgroundColor: 'transparent',
    outline: 'none',
    ':focus': { border: `${tokens.strokeWidthThin} solid var(--pnx-main, #8e95e1)` },
  },
  foot: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: tokens.spacingHorizontalS,
    marginTop: tokens.spacingVerticalXS,
    color: tokens.colorNeutralForeground3,
  },
  said: { display: 'flex', alignItems: 'baseline', gap: tokens.spacingHorizontalXS, color: tokens.colorNeutralForeground2 },
});

export function QuestionPrompt({
  question,
  onAnswer,
}: {
  question: UserQuestion;
  onAnswer: (questionId: string, optionId: string, text?: string) => Promise<unknown>;
}) {
  const styles = useStyles();
  const ask = useAskStyles();
  const [busy, setBusy] = useState<string | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [own, setOwn] = useState('');
  const card = useRef<HTMLDivElement>(null);
  const choices = question.options.filter((o) => o.id !== ANSWER_UNCLEAR && o.id !== 'none');

  const answer = async (optionId: string, text?: string) => {
    if (busy) return;
    setBusy(optionId);
    setFailed(null);
    try {
      await (text === undefined ? onAnswer(question.id, optionId) : onAnswer(question.id, optionId, text));
    } catch (e) {
      setFailed(e instanceof Error ? e.message : 'Could not send that answer.');
    } finally {
      setBusy(null);
    }
  };
  const sendOwn = () => {
    const words = own.trim();
    if (words) void answer(ANSWER_TEXT, words);
  };

  const onKey = (e: KeyboardEvent) => {
    if (question.answered || busy) return;
    const inText = (e.target as HTMLElement).tagName === 'TEXTAREA';
    if (!inText && /^[1-9]$/.test(e.key) && !e.ctrlKey && !e.metaKey && !e.altKey) {
      const o = choices[Number(e.key) - 1];
      if (o) {
        e.preventDefault();
        void answer(o.id);
      }
      return;
    }
    if (!inText && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      const rows = Array.from(card.current?.querySelectorAll<HTMLElement>('[data-ask-row], textarea') ?? []);
      const at = rows.indexOf(document.activeElement as HTMLElement);
      const next = rows[Math.max(0, Math.min(rows.length - 1, at + (e.key === 'ArrowDown' ? 1 : -1)))];
      if (next) {
        e.preventDefault();
        next.focus();
      }
    }
  };

  if (question.answered) {
    const chosen = question.options.find((o) => o.id === question.answered)?.label;
    return (
      <div className={mergeClasses('pnx-ask', 'pnx-pop', styles.card)} role="group" aria-label="Answered question">
        <div className={styles.cardHead}>
          <PnxHelp />
          <Body1Strong>{question.question}</Body1Strong>
        </div>
        <Caption1 className={ask.said}>
          {question.answered === ANSWER_TEXT && question.answeredText ? (
            <>You said · “{question.answeredText}”</>
          ) : chosen && question.answered !== ANSWER_UNCLEAR ? (
            <>You chose · {chosen}</>
          ) : (
            ENDED[question.answered] ?? `You chose · ${question.answered}`
          )}
        </Caption1>
      </div>
    );
  }

  return (
    <div
      ref={card}
      className={mergeClasses('pnx-ask', styles.card)}
      role="group"
      aria-label={`Question: ${question.question}`}
      onKeyDown={onKey}
    >
      {/* A drop resting on the card, hopping now and then: your turn, not "busy". */}
      {!busy && <WaitingPip />}
      <div className={styles.cardHead}>
        <PnxHelp />
        <Body1Strong>{question.question}</Body1Strong>
      </div>
      <div className={mergeClasses('pnx-flow', ask.rows)}>
        {choices.map((o, i) => (
          <button
            key={o.id}
            type="button"
            data-ask-row=""
            className={mergeClasses(ask.row, busy === o.id && ask.picked)}
            disabled={busy !== null}
            onClick={() => void answer(o.id)}
            aria-keyshortcuts={i < 9 ? String(i + 1) : undefined}
          >
            {i < 9 && <span className={ask.key} aria-hidden>{i + 1}</span>}
            <span className={ask.rowText}>
              <Body1>{o.label}</Body1>
              {o.description && <Caption1 className={ask.rowHint}>{o.description}</Caption1>}
            </span>
          </button>
        ))}
      </div>
      <div className={ask.own}>
        <textarea
          className={ask.ownInput}
          rows={1}
          value={own}
          disabled={busy !== null}
          placeholder="Or answer in your own words…"
          aria-label="Answer in your own words"
          onChange={(e) => setOwn(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              sendOwn();
            }
          }}
        />
        <Button appearance="primary" disabled={busy !== null || !own.trim()} onClick={sendOwn}>
          Send
        </Button>
      </div>
      <div className={ask.foot}>
        <Caption1>{choices.length > 1 ? `Press 1–${Math.min(choices.length, 9)} to choose` : ''}</Caption1>
        <Button appearance="subtle" size="small" disabled={busy !== null} onClick={() => void answer(ANSWER_UNCLEAR)}>
          None of these
        </Button>
      </div>
      {failed && (
        <MessageBar intent="error" layout="multiline" style={{ marginTop: tokens.spacingVerticalS }}>
          <MessageBarBody>{failed}</MessageBarBody>
        </MessageBar>
      )}
    </div>
  );
}
