import { useMemo, useState } from 'react';
import {
  Button,
  Checkbox,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  MessageBarTitle,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { PnxCheck, PnxCopy } from '@primnox/ui';
import { COPY_FEEDBACK_MS } from './context';
import { IS_WEB } from '../../lib/platform';

const useStyles = makeStyles({
  words: {
    display: 'grid',
    gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
    gap: tokens.spacingHorizontalS,
    margin: `${tokens.spacingVerticalS} 0`,
    padding: 0,
    listStyle: 'none',
  },
  word: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    fontFamily: tokens.fontFamilyMonospace,
  },
  wordIndex: { color: tokens.colorNeutralForeground3, width: '18px', textAlign: 'right' },
  actions: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: tokens.spacingHorizontalS },
  checks: { display: 'grid', gap: tokens.spacingVerticalS, margin: `${tokens.spacingVerticalS} 0` },
});

/* Three distinct positions, chosen so nobody can pass by memorising "the
   first three". Tests pass `positions` to make the check deterministic. */
function pickPositions(count: number): number[] {
  const out = new Set<number>();
  const buf = new Uint32Array(1);
  while (out.size < 3) {
    crypto.getRandomValues(buf);
    out.add(buf[0] % count);
  }
  return [...out].sort((a, b) => a - b);
}

/* The recovery words, shown exactly once: twelve for a desktop backup, and
 * twenty-four for Primnox Web's vault (web/client/src/crypto).
 *
 * `requireConfirm` asks for three of them back before continuing. Backup
 * setup uses it: a backup whose words were never written down is a file
 * nobody can open, and finding that out after the laptop dies is too late.
 * Without it (Settings › Privacy) an explicit acknowledgement closes it. */
export function RecoveryWords({
  words,
  onDone,
  requireConfirm = false,
  positions,
}: {
  words: string;
  onDone: () => void;
  requireConfirm?: boolean;
  positions?: number[];
}) {
  const styles = useStyles();
  const list = useMemo(() => words.trim().split(/\s+/), [words]);
  const asked = useMemo(() => positions ?? pickPositions(list.length), [positions, list.length]);
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const [phase, setPhase] = useState<'show' | 'confirm'>('show');
  const [answers, setAnswers] = useState<string[]>(['', '', '']);
  const [wrong, setWrong] = useState(false);

  const check = () => {
    const ok = asked.every((pos, i) => answers[i].trim().toLowerCase() === list[pos]);
    if (ok) onDone();
    else setWrong(true);
  };

  return (
    <MessageBar intent="warning" layout="multiline">
      <MessageBarBody>
        <MessageBarTitle>Write down these {list.length} words now</MessageBarTitle>
        {IS_WEB
          ? 'This is the only time Primnox shows them. If you forget your passphrase, what you write down is the only way to open your chats.'
          : 'This is the only time Primnox shows them. This computer\u2019s keychain keeps a copy so Primnox can unlock by itself \u2014 but if this computer is lost or reset, what you write down is the only way to open your encrypted data and your backup.'}
        {phase === 'show' ? (
          <>
            <ol className={styles.words} aria-label={`Recovery phrase, ${list.length} words in order`}>
              {list.map((w, i) => (
                <li key={i} className={styles.word}>
                  <span className={styles.wordIndex}>{i + 1}</span>
                  <span>{w}</span>
                </li>
              ))}
            </ol>
            <div className={styles.actions}>
              <Button
                size="small"
                icon={copied ? <PnxCheck className="pnx-pop" /> : <PnxCopy />}
                onClick={async () => {
                  try {
                    await navigator.clipboard.writeText(list.join(' '));
                    setCopied(true);
                    window.setTimeout(() => setCopied(false), COPY_FEEDBACK_MS);
                  } catch {
                    // A refused clipboard must not read as "copied" — the words
                    // are on screen right now and this is the only time they are.
                    setCopyFailed(true);
                  }
                }}
              >
                {copied ? 'Copied' : 'Copy'}
              </Button>
              {copyFailed && <span>Copying is blocked here — write them down from the screen.</span>}
            </div>
            <Checkbox
              checked={saved}
              onChange={(_, d) => setSaved(!!d.checked)}
              label="I've written this down somewhere that isn't this screen."
            />
            <div className={styles.actions}>
              <Button
                appearance="primary"
                disabled={!saved}
                onClick={() => (requireConfirm ? setPhase('confirm') : onDone())}
              >
                {requireConfirm ? 'Continue' : 'Done'}
              </Button>
            </div>
          </>
        ) : (
          <>
            <div className={styles.checks}>
              {asked.map((pos, i) => (
                <Field key={pos} label={`Word ${pos + 1}`}>
                  <Input
                    value={answers[i]}
                    autoComplete="off"
                    spellCheck={false}
                    onChange={(_, d) => {
                      setWrong(false);
                      setAnswers((a) => a.map((v, j) => (j === i ? d.value : v)));
                    }}
                  />
                </Field>
              ))}
            </div>
            {wrong && (
              <MessageBar intent="error">
                <MessageBarBody>Those don't match. Check what you wrote down.</MessageBarBody>
              </MessageBar>
            )}
            <div className={styles.actions}>
              <Button onClick={() => setPhase('show')}>Show the words again</Button>
              <Button appearance="primary" disabled={answers.some((a) => !a.trim())} onClick={check}>
                Confirm
              </Button>
            </div>
          </>
        )}
      </MessageBarBody>
    </MessageBar>
  );
}
