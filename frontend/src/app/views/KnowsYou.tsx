import { useCallback, useEffect, useState } from 'react';
import { Button, Caption1, Card, Dropdown, MessageBar, MessageBarBody, Option, Switch, Text, Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { PnxDismiss } from '@primnox/ui';
import { api, errorText, type LatelyLine, type Like, type QuietWish } from '../../lib/crs';

/* What Primnox has picked up about the person without being told to remember it: how they
 * like to be answered (memory/likes.py) and what is going on in their life (memory/lately.py).
 * And what it was asked never to bring up (memory/kept_out.py), which nobody could see or end here.
 * It never says so in a chat, so this is where they see it, with the reason beside each line
 * and a way to change it. */
const useStyles = makeStyles({
  card: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, padding: tokens.spacingHorizontalM, marginBottom: tokens.spacingVerticalL },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  title: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  row: { display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: tokens.spacingHorizontalS, minHeight: '40px' },
  words: { flex: '1 1 180px', minWidth: 0, display: 'flex', flexDirection: 'column' },
  pick: { minWidth: '200px' },
  muted: { color: tokens.colorNeutralForeground3 },
  more: { alignSelf: 'flex-start' },
});

const LABEL: Record<string, string> = {
  length: 'Length', words: 'Words', tone: 'Tone', lists: 'Bullet points', emoji: 'Emoji', asking: 'Questions back', jokes: 'Jokes',
};
const EITHER = 'No preference';
const day = new Intl.DateTimeFormat(undefined, { day: 'numeric', month: 'short' });

export function KnowsYou({ hidden = false, onChanged }: { hidden?: boolean; onChanged?: () => void }) {
  const styles = useStyles();
  const [likes, setLikes] = useState<Like[]>([]);
  const [likesOn, setLikesOn] = useState(true);
  const [lately, setLately] = useState<LatelyLine[]>([]);
  const [latelyOn, setLatelyOn] = useState(true);
  const [quiet, setQuiet] = useState<QuietWish[]>([]);
  const [all, setAll] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const load = useCallback(() => {
    api.likes().then((r) => { setLikes(r.likes ?? []); setLikesOn(r.on !== false); }, () => undefined);
    api.quiet().then((r) => setQuiet(r.quiet ?? []), () => undefined);
    api.lately().then((r) => { setLately(r.lately ?? []); setLatelyOn(r.on !== false); }, () => undefined);
  }, []);
  useEffect(load, [load]);

  const doing = async (work: () => Promise<unknown>) => {
    setProblem(null);
    try {
      await work();
      onChanged?.();
    } catch (e) {
      setProblem(errorText(e, 'Could not change that. Try again.'));
    }
    load();
  };

  if (hidden || likes.length === 0) return null;
  const learned = likes.filter((l) => l.side);
  const shown = all ? likes : learned;

  return (
    <>
      <Card className={styles.card} aria-labelledby="pnx-likes-title">
        <div className={styles.head}>
          <div className={styles.title}>
            <Text id="pnx-likes-title" weight="semibold">How you like your answers</Text>
            <Caption1 className={styles.muted}>
              {!likesOn ? 'Off: everybody is answered the same way. What was learned is kept.'
                : learned.length ? 'Learned from what you ask for and how you write. Once Primnox is sure, it stays that way.'
                  : 'Nothing yet. Primnox learns it from what you ask for and how you write, and then it stays that way.'}
            </Caption1>
          </div>
          <Switch checked={likesOn} aria-label="Learn how I like my answers"
            onChange={(_, d) => { setLikesOn(d.checked); void doing(() => api.setTunables({ 'memory.likes': d.checked ? 1 : 0 })); }} />
        </div>
        {likesOn && shown.map((l) => (
          <div key={l.trait} className={styles.row}>
            <div className={styles.words}>
              <Text>{LABEL[l.trait] ?? l.trait}</Text>
              {l.side && <Caption1 className={styles.muted}>{l.why}{l.settled ? '' : ' Still learning.'}</Caption1>}
            </div>
            <Dropdown className={styles.pick} aria-label={LABEL[l.trait] ?? l.trait} value={l.words || EITHER} selectedOptions={[l.side ?? '']}
              onOptionSelect={(_, d) => d.optionValue !== undefined && void doing(() => api.chooseLike(l.trait, d.optionValue || null))}>
              {[...l.choices, { side: '', words: EITHER }].map((c) => <Option key={c.side} value={c.side}>{c.words}</Option>)}
            </Dropdown>
            {l.side && (
              <Tooltip content="Forget this, and learn it again" relationship="label">
                <Button appearance="subtle" size="small" icon={<PnxDismiss />} onClick={() => void doing(() => api.learnLikeAgain(l.trait))} />
              </Tooltip>
            )}
          </div>
        ))}
        {likesOn && learned.length < likes.length && (
          <Button className={styles.more} size="small" appearance="transparent" onClick={() => setAll((v) => !v)}>
            {all ? 'Show only what was learned' : 'Choose for yourself'}
          </Button>
        )}
      </Card>

      {(lately.length > 0 || !latelyOn) && (
        <Card className={styles.card} aria-labelledby="pnx-lately-title">
          <div className={styles.head}>
            <div className={styles.title}>
              <Text id="pnx-lately-title" weight="semibold">Lately</Text>
              <Caption1 className={styles.muted}>
                {latelyOn ? 'What is going on with you, from your chats. It fades by itself, and goes when you delete the chat.' : 'Off: nothing of what you talk about is kept for the next chats.'}
              </Caption1>
            </div>
            <Switch checked={latelyOn} aria-label="Remember what is going on lately"
              onChange={(_, d) => { setLatelyOn(d.checked); void doing(() => api.setTunables({ 'memory.lately': d.checked ? 1 : 0 })); }} />
          </div>
          {latelyOn && lately.map((l) => (
            <div key={l.id} className={styles.row}>
              <div className={styles.words}>
                <Text>{l.text}</Text>
                <Caption1 className={styles.muted}>{`Said ${day.format(new Date(l.said))} · gone after ${day.format(new Date(l.until))}`}</Caption1>
              </div>
              <Tooltip content="Forget this" relationship="label">
                <Button appearance="subtle" size="small" icon={<PnxDismiss />} onClick={() => void doing(() => api.forgetLately(l.id))} />
              </Tooltip>
            </div>
          ))}
        </Card>
      )}
      {quiet.length > 0 && (
        <Card className={styles.card} aria-labelledby="pnx-quiet-title">
          <div className={styles.title}>
            <Text id="pnx-quiet-title" weight="semibold">Never brought up</Text>
            <Caption1 className={styles.muted}>You asked for it. Primnox keeps what it knows, and speaks of it only when you do.</Caption1>
          </div>
          {quiet.map((q) => (
            <div key={q.id} className={styles.row}>
              <div className={styles.words}>
                <Text>{q.text}</Text>
                <Caption1 className={styles.muted}>{`Since ${day.format(new Date(q.at))}`}</Caption1>
              </div>
              <Tooltip content="It may be brought up again" relationship="label">
                <Button appearance="subtle" size="small" icon={<PnxDismiss />} onClick={() => void doing(() => api.bringUpAgain(q.id))} />
              </Tooltip>
            </div>
          ))}
        </Card>
      )}
      {problem && <MessageBar intent="error" layout="multiline"><MessageBarBody>{problem}</MessageBarBody></MessageBar>}
    </>
  );
}
