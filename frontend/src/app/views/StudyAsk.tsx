import { useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Input,
  Spinner,
  Tag,
  TagGroup,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { DismissRegular, SendRegular } from '@fluentui/react-icons';
import { objectLabel, type StudyObject } from '@primnox/ui';
import { api, type LessonBranch } from '../../lib/crs';

/* Asking about the drawing: the selection as chips, a question box, and the
 * answers for this step as numbered cards. The same numbers mark the objects
 * on the drawing, so an answer reads as attached to what it is about.
 *
 * Answers to questions about something else are kept, but folded under
 * "Outside this lesson" so they don't push the lesson off the screen. */

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', rowGap: tokens.spacingVerticalM },
  bar: {
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalS,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  hint: { color: tokens.colorNeutralForeground3 },
  form: { display: 'flex', columnGap: tokens.spacingHorizontalS },
  input: { flex: 1, minWidth: 0 },
  thinking: { display: 'flex', alignItems: 'center', columnGap: tokens.spacingHorizontalS, color: tokens.colorNeutralForeground3 },
  error: { color: tokens.colorPaletteRedForeground1 },
  cards: { display: 'flex', flexDirection: 'column', rowGap: tokens.spacingVerticalS, margin: 0, padding: 0, listStyleType: 'none' },
  card: {
    display: 'grid',
    gridTemplateColumns: 'auto 1fr auto',
    columnGap: tokens.spacingHorizontalM,
    rowGap: tokens.spacingVerticalXS,
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground1,
  },
  number: {
    gridRow: 'span 3',
    width: '22px',
    height: '22px',
    borderRadius: tokens.borderRadiusCircular,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: tokens.fontSizeBase200,
    fontWeight: tokens.fontWeightSemibold,
    backgroundColor: tokens.colorBrandBackground,
    color: tokens.colorNeutralForegroundOnBrand,
  },
  question: { gridColumn: 2 },
  remove: { gridColumn: 3, gridRow: 1, alignSelf: 'start' },
  answer: { gridColumn: '2 / span 2', whiteSpace: 'pre-wrap' },
  meta: { gridColumn: '2 / span 2', display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalXS, color: tokens.colorNeutralForeground3 },
  facts: { color: tokens.colorPaletteMarigoldForeground2 },
  aside: { display: 'flex', flexDirection: 'column', rowGap: tokens.spacingVerticalXS },
  asideRow: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', columnGap: tokens.spacingHorizontalS },
});

interface StudyAskProps {
  lessonId: string;
  step: number;
  /* Everything drawn at this step, for labelling chips and answers. */
  objects: Map<string, StudyObject>;
  selection: string[];
  onSelectionChange: (ids: string[]) => void;
  branches: LessonBranch[];
  onBranchAdded: (branch: LessonBranch) => void;
  onBranchRemoved: (id: string) => void;
  onGoToStep: (step: number) => void;
}

/* The order answers are numbered in, which the pins on the drawing share. */
export function answersAt(branches: LessonBranch[], step: number): LessonBranch[] {
  return branches.filter((b) => b.step === step && b.on_topic);
}

export function StudyAsk({
  lessonId, step, objects, selection, onSelectionChange, branches, onBranchAdded, onBranchRemoved, onGoToStep,
}: StudyAskProps) {
  const s = useStyles();
  const [question, setQuestion] = useState('');
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const label = (id: string) => {
    const obj = objects.get(id);
    return obj ? objectLabel(obj) : id;
  };
  const here = answersAt(branches, step);
  const outside = branches.filter((b) => !b.on_topic);
  const elsewhere = branches.filter((b) => b.on_topic && b.step !== step);

  const submit = async () => {
    const q = question.trim();
    if (!q || asking) return;
    setAsking(true);
    setError(null);
    try {
      const branch = await api.askLesson(lessonId, { question: q, selected: selection, step });
      onBranchAdded(branch);
      setQuestion('');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Couldn’t ask that just now.');
    } finally {
      setAsking(false);
    }
  };

  const remove = (id: string) => {
    onBranchRemoved(id);
    api.deleteLessonBranch(lessonId, id).catch(() => undefined);
  };

  return (
    <div className={s.root}>
      <section className={s.bar} aria-label="Ask about this step">
        {selection.length ? (
          <TagGroup
            aria-label="Selected on the drawing"
            onDismiss={(_, data) => onSelectionChange(selection.filter((x) => x !== data.value))}
          >
            {selection.map((id) => (
              // A dismissible Tag is itself the button, so the name goes on it.
              <Tag key={id} value={id} size="small" dismissible aria-label={`Remove ${label(id)}`}>
                {label(id)}
              </Tag>
            ))}
          </TagGroup>
        ) : (
          <Caption1 className={s.hint}>Click anything on the drawing to ask about it, or just ask about this step.</Caption1>
        )}
        <form
          className={s.form}
          onSubmit={(e) => { e.preventDefault(); void submit(); }}
        >
          <Input
            className={s.input}
            value={question}
            onChange={(_, d) => setQuestion(d.value)}
            placeholder={selection.length ? `Ask about ${label(selection[0])}${selection.length > 1 ? ' and more' : ''}…` : 'Why does this happen?'}
            aria-label="Your question"
            maxLength={500}
            disabled={asking}
          />
          <Button appearance="primary" type="submit" icon={<SendRegular />} disabled={asking || !question.trim()}>
            Ask
          </Button>
        </form>
        {asking && (
          <div className={s.thinking} role="status">
            <Spinner size="extra-tiny" />
            <Caption1>Your local model is answering from what the drawing shows…</Caption1>
          </div>
        )}
        {error && <Caption1 className={s.error} role="alert">{error}</Caption1>}
      </section>

      {here.length > 0 && (
        <ol className={s.cards} aria-label="Answers for this step">
          {here.map((b, i) => (
            <li key={b.id} className={s.card}>
              <span className={s.number} aria-hidden="true">{i + 1}</span>
              <Text weight="semibold" className={s.question}>{b.question}</Text>
              <Button
                className={s.remove}
                size="small"
                appearance="subtle"
                icon={<DismissRegular />}
                aria-label={`Remove the answer to “${b.question}”`}
                onClick={() => remove(b.id)}
              />
              <Body1 className={s.answer} aria-live="polite">{b.answer}</Body1>
              {(b.refers_to.length > 0 || !b.checked) && (
                <div className={s.meta}>
                  {!b.checked && (
                    <Caption1 className={s.facts}>
                      The model’s answer didn’t pass the checks, so this is what the drawing shows.
                    </Caption1>
                  )}
                  {b.refers_to.length > 0 && <Caption1>About:</Caption1>}
                  {b.refers_to.map((id) => (
                    <Button key={id} size="small" appearance="transparent" onClick={() => onSelectionChange([id])}>
                      {label(id)}
                    </Button>
                  ))}
                </div>
              )}
            </li>
          ))}
        </ol>
      )}

      {elsewhere.length > 0 && (
        <details>
          <summary><Caption1>Answers on other steps ({elsewhere.length})</Caption1></summary>
          <div className={s.aside}>
            {elsewhere.map((b) => (
              <div key={b.id} className={s.asideRow}>
                <Caption1>{b.question}</Caption1>
                <Button size="small" appearance="transparent" onClick={() => onGoToStep(b.step)}>
                  Go to step {b.step + 1}
                </Button>
              </div>
            ))}
          </div>
        </details>
      )}

      {outside.length > 0 && (
        <details>
          <summary><Caption1>Outside this lesson ({outside.length})</Caption1></summary>
          <div className={s.aside}>
            {outside.map((b) => (
              <div key={b.id} className={mergeClasses(s.card)}>
                <span className={s.number} aria-hidden="true">?</span>
                <Text weight="semibold" className={s.question}>{b.question}</Text>
                <Button
                  className={s.remove}
                  size="small"
                  appearance="subtle"
                  icon={<DismissRegular />}
                  aria-label={`Remove the answer to “${b.question}”`}
                  onClick={() => remove(b.id)}
                />
                <Body1 className={s.answer}>{b.answer}</Body1>
              </div>
            ))}
          </div>
        </details>
      )}
    </div>
  );
}
