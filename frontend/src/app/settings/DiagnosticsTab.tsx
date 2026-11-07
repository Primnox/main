import { useCallback, useEffect, useState } from 'react';
import {
  Button,
  Caption1,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Text,
  Title2,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { api, type DriftSummary } from '../../lib/crs';
import { useSettingsStyles } from './shared';

/* What the anti-drift checks have found, from the record kept on this device
 * (cognition/drift.py). Only counts are shown: the replies and the questions
 * they answered are not part of it. */

/* The checks, in the order a reader meets them: the two judged ones that apply to
   every reply, then the rules a lesson's answers are held to. The words are the
   learner's, not the check's name in code. */
const CHECKS: { key: string; label: string; what: string }[] = [
  { key: 'answers', label: 'Answers the question', what: 'The reply addresses what was asked, not a nearby question.' },
  { key: 'contradiction', label: 'Agrees with the facts', what: 'The reply does not contradict a fact established earlier.' },
  { key: 'focus', label: 'About what was selected', what: 'In a lesson, the answer is about the object you selected.' },
  { key: 'convention', label: "Keeps the board's convention", what: 'In a lesson, the answer does not reverse a convention the board states.' },
  { key: 'citation', label: 'Quotes its sources correctly', what: 'A quote the answer cites is on the page it names.' },
  { key: 'format', label: 'Right length', what: 'The answer is not empty and not longer than a lesson answer should be.' },
  { key: 'grounded', label: 'Uses only what is on the board', what: 'The answer names only objects, ids and numbers the lesson has.' },
];

const useStyles = makeStyles({
  num: { fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap', textAlign: 'right', justifyContent: 'flex-end' },
  what: { color: tokens.colorNeutralForeground3, display: 'block' },
  note: { marginTop: tokens.spacingVerticalM },
  empty: { marginTop: tokens.spacingVerticalL },
});

const days = (n: number) => (n === 1 ? 'the last day' : `the last ${n} days`);

/* Passed out of those that could be judged. A check the local model did not answer
   says nothing either way, so it is left out; with nothing judged there is no rate. */
const rate = (passed: number, failed: number) =>
  passed + failed === 0 ? '—' : `${Math.round((passed / (passed + failed)) * 100)}%`;

export function DiagnosticsTab() {
  const s = useSettingsStyles();
  const styles = useStyles();
  const [data, setData] = useState<DriftSummary | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  const load = useCallback(() => {
    setFailed(false);
    setData(null);
    setAttempt((n) => n + 1);
  }, []);

  useEffect(() => {
    let current = true;
    api
      .driftSummary()
      .then((d) => current && setData(d))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
    };
  }, [attempt]);

  const known = new Set(CHECKS.map((c) => c.key));
  const rows = data
    ? [
        ...CHECKS,
        // A check this screen has no words for yet still gets its row, under its own name.
        ...Object.keys(data.checks)
          .filter((k) => !known.has(k))
          .map((k) => ({ key: k, label: k, what: '' })),
      ].map((c) => ({ ...c, ...(data.checks[c.key] ?? { passed: 0, failed: 0, not_judged: 0 }) }))
    : [];
  const recorded = rows.reduce((n, r) => n + r.passed + r.failed + r.not_judged, 0);

  return (
    <>
      <Title2>Diagnostics</Title2>
      <Caption1 className={s.lead}>
        How each check on a reply has come out over {data ? days(data.days) : 'the days results are kept'}. The checks
        run on this device and only their counts are kept here.
      </Caption1>

      {failed && (
        <MessageBar intent="error" layout="multiline" className={styles.empty}>
          <MessageBarBody>Couldn't read the check results.</MessageBarBody>
          <MessageBarActions>
            <Button size="small" onClick={load}>
              Try again
            </Button>
          </MessageBarActions>
        </MessageBar>
      )}

      {!data && !failed && <Spinner size="small" label="Reading the check results" className={styles.empty} />}

      {data && recorded === 0 && (
        <Text block className={styles.empty}>
          No checks have been recorded in {days(data.days)}.
        </Text>
      )}

      {data && recorded > 0 && (
        <div className={mergeClasses(s.tableWrap, styles.empty)}>
          <Table size="small" aria-label="Check results">
            <TableHeader>
              <TableRow>
                <TableHeaderCell>Check</TableHeaderCell>
                <TableHeaderCell className={styles.num} style={{ width: 90 }}>Passed</TableHeaderCell>
                <TableHeaderCell className={styles.num} style={{ width: 90 }}>Failed</TableHeaderCell>
                <TableHeaderCell className={styles.num} style={{ width: 110 }}>Not judged</TableHeaderCell>
                <TableHeaderCell className={styles.num} style={{ width: 100 }}>Pass rate</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.key}>
                  <TableCell>
                    <Text weight="semibold">{r.label}</Text>
                    {r.what && <Caption1 className={styles.what}>{r.what}</Caption1>}
                  </TableCell>
                  <TableCell className={styles.num}>{r.passed}</TableCell>
                  <TableCell className={styles.num}>{r.failed}</TableCell>
                  <TableCell className={styles.num}>{r.not_judged}</TableCell>
                  <TableCell className={styles.num}>{rate(r.passed, r.failed)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {data && recorded > 0 && (
        <Caption1 className={mergeClasses(s.lead, styles.note)}>
          Pass rate is passed out of passed and failed. A check the local model could not judge, because it was busy or
          gave no answer, is counted as not judged and left out of the rate.
        </Caption1>
      )}

      {data && !data.chat_checks && (
        <Caption1 className={mergeClasses(s.lead, styles.note)}>
          Replies in the main chat are not being checked. Turn on <span className={s.mono}>drift.chat_checks</span> in
          Tuning to check them; it adds a local model call after each reply.
        </Caption1>
      )}
    </>
  );
}
