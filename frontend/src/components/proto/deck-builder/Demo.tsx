import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Body1, Button, Caption1, Divider, Radio, RadioGroup, Switch, Tab, TabList,
  Text, Title3, makeStyles, tokens,
} from '@fluentui/react-components';
import { ArrowClockwise20Regular, Stop16Regular } from '@fluentui/react-icons';
import { PrimnoxFluentProvider } from '@primnox/ui';
import { BusyModelBar } from './BusyModelBar';
import { DeckCard, type DeckStatus, type OutlineItem } from './DeckCard';
import { SlideView, useDeckPlayer, type Job } from './DeckStage';
import { OPEN_PROBLEMS, OUTLINE, TOPIC, buildDeck } from './sample';
import { THEMES, type SceneSlide } from './scene';

/* Dev-only prototype for .planning/design/screens/deck-builder.md.
 *
 * The events below are simulated, with the timing a local 9B roughly has:
 * an outline after a moment, then a slide every couple of seconds. Nothing
 * else is faked — the card, stage and cursor consume them exactly as they
 * would consume deck.* events off the socket.
 */

type Scenario = 'live' | 'fast' | 'done' | 'problems' | 'stopped' | 'failed' | 'busy';

const SCENARIOS: { id: Scenario; label: string; note: string }[] = [
  { id: 'live', label: 'Live build', note: 'A slide every ~2.6 s, like a local 9B. Slide 3 overflows, is circled, and is fixed.' },
  { id: 'fast', label: 'Fast model', note: 'Slides arrive every 0.5 s. The animation speeds up to catch up instead of holding the build back.' },
  { id: 'done', label: 'Done', note: 'Reopening a finished deck: no animation, the stage is a viewer.' },
  { id: 'problems', label: 'Done, with problems', note: 'A finding survived the fix round. Files are ready; the slide is named.' },
  { id: 'stopped', label: 'Stopped', note: 'Stop pressed after slide 4. Finished slides are kept and exported.' },
  { id: 'failed', label: 'Failed', note: 'The outline never came back usable. No files are made.' },
  { id: 'busy', label: 'Model busy', note: 'A second message while the local model builds the deck.' },
];

const useStyles = makeStyles({
  page: {
    minHeight: '100%',
    backgroundColor: tokens.colorNeutralBackground3,
    color: tokens.colorNeutralForeground1,
    padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalXXL}`,
    boxSizing: 'border-box',
  },
  controls: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    columnGap: tokens.spacingHorizontalXL,
    rowGap: tokens.spacingVerticalS,
    marginTop: tokens.spacingVerticalM,
  },
  note: { color: tokens.colorNeutralForeground3, marginTop: tokens.spacingVerticalS, display: 'block' },
  transcript: {
    marginTop: tokens.spacingVerticalXL,
    marginLeft: 'auto',
    marginRight: 'auto',
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalL,
  },
  userBubble: {
    alignSelf: 'flex-end',
    maxWidth: '80%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderRadius: tokens.borderRadiusXLarge,
    backgroundColor: tokens.colorNeutralBackground4,
  },
  variantLabel: { color: tokens.colorNeutralForeground3 },
  sheet: {
    marginTop: tokens.spacingVerticalXXL,
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fill, minmax(420px, 1fr))',
    gap: tokens.spacingHorizontalL,
  },
  sheetSlide: {
    borderRadius: tokens.borderRadiusLarge,
    overflow: 'hidden',
    boxShadow: tokens.shadow8,
    width: 'fit-content',
  },
});

function useScenario(scenario: Scenario, runId: number, reducedMotion: boolean, themeName: 'paper' | 'midnight') {
  const deck = useMemo(() => buildDeck(THEMES[themeName]), [themeName]);
  const { slides: SLIDES, findings: SLIDE3_FINDINGS, fixed: SLIDE3_FIXED, fixedBoxIds } = deck;
  const [status, setStatus] = useState<DeckStatus>('planning');
  const [outline, setOutline] = useState<OutlineItem[] | null>(null);
  const [finished, setFinished] = useState<(SceneSlide | undefined)[]>([]);
  const [current, setCurrent] = useState(0);
  const [skipped, setSkipped] = useState(false);
  const timers = useRef<number[]>([]);
  const remaining = useRef(0);

  const onJobStart = useCallback((job: Job) => {
    if (job.kind === 'slide') { setCurrent(job.slide.index); setStatus('building'); }
    if (job.kind === 'check') setStatus('checking');
    if (job.kind === 'fix') setStatus('fixing');
  }, []);

  const onJobDone = useCallback((job: Job) => {
    // Slide 3 is not finished until its fix has been drawn.
    if (job.kind === 'fix' || (job.kind === 'slide' && job.slide.index !== 2)) {
      setFinished((f) => { const n = [...f]; n[job.slide.index] = job.slide; return n; });
    }
    if (job.kind === 'slide' || job.kind === 'fix') {
      remaining.current -= job.kind === 'fix' || job.slide.index !== 2 ? 1 : 0;
      if (remaining.current <= 0) setStatus('done');
    }
  }, []);

  const player = useDeckPlayer({ instant: skipped || reducedMotion, onJobStart, onJobDone });

  const clear = () => { timers.current.forEach(window.clearTimeout); timers.current = []; };
  const at = (ms: number, fn: () => void) => { timers.current.push(window.setTimeout(fn, ms)); };

  useEffect(() => {
    clear();
    player.reset();
    setSkipped(false);
    setFinished([]);
    setCurrent(0);
    setOutline(null);
    remaining.current = deck.slides.length;

    if (scenario === 'done' || scenario === 'problems') {
      const all = SLIDES.map((sl, i) => (i === 2 ? SLIDE3_FIXED : sl));
      setOutline(OUTLINE);
      setFinished(all);
      setStatus(scenario);
      return;
    }
    setStatus('planning');
    if (scenario === 'failed') { at(2400, () => setStatus('failed')); return; }

    const gap = scenario === 'fast' ? 500 : 2600;
    at(1600, () => { setOutline(OUTLINE); setStatus('building'); });
    SLIDES.forEach((slide, i) => {
      const t = 1600 + 1400 + i * gap;
      at(t, () => player.push({ kind: 'slide', slide }));
      if (i === 2) {
        at(t + 200, () => player.push({ kind: 'check', slide, findings: SLIDE3_FINDINGS }));
        at(t + 200 + (scenario === 'fast' ? 400 : 2000),
           () => player.push({ kind: 'fix', slide: SLIDE3_FIXED, boxIds: fixedBoxIds }));
      }
    });
    if (scenario === 'stopped') at(1600 + 1400 + 3 * 2600 + 1200, () => stop());
    return clear;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [scenario, runId, themeName]);

  const stop = () => {
    clear();
    player.flush();
    setStatus('stopped');
  };

  return { status, outline, finished, current, skipped, setSkipped, player, stop, deck };
}

const params = new URLSearchParams(typeof window !== 'undefined' ? window.location.search : '');

export function DeckBuilderDemo() {
  const s = useStyles();
  // ?scenario=done&theme=midnight&motion=on&width=narrow open a state directly.
  const [scenario, setScenario] = useState<Scenario>(
    (SCENARIOS.find((x) => x.id === params.get('scenario'))?.id) ?? 'live');
  const [runId, setRunId] = useState(0);
  const [narrow, setNarrow] = useState(params.get('width') === 'narrow');
  const systemReduced = useMemo(
    () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches,
    []);
  const [reducedMotion, setReducedMotion] = useState(
    params.get('motion') === 'on' ? false : params.get('motion') === 'off' ? true : !!systemReduced);
  const [themeName, setThemeName] = useState<'paper' | 'midnight'>(
    params.get('theme') === 'midnight' ? 'midnight' : 'paper');
  const sim = useScenario(scenario, runId, reducedMotion, themeName);
  const width = narrow ? 360 : 680;
  const note = SCENARIOS.find((x) => x.id === scenario)?.note;
  const working = !['done', 'problems', 'stopped', 'failed'].includes(sim.status);

  const card = (
    <DeckCard
      topic={TOPIC}
      themeName={themeName}
      outline={sim.outline}
      status={sim.status}
      finished={sim.finished}
      current={sim.current}
      player={sim.player}
      reducedMotion={reducedMotion}
      skipped={sim.skipped}
      onSkip={() => sim.setSkipped(true)}
      problems={scenario === 'problems' ? OPEN_PROBLEMS : []}
      onRetry={() => setRunId((n) => n + 1)}
      narrow={narrow}
    />
  );

  return (
    <PrimnoxFluentProvider>
      <div className={s.page}>
        <Title3 as="h1" block>Deck builder</Title3>
        <Body1 block>Prototype for the deck card, the agent cursor and the busy-model notice.</Body1>
        <TabList selectedValue={scenario} onTabSelect={(_, d) => setScenario(d.value as Scenario)}>
          {SCENARIOS.map((x) => <Tab key={x.id} value={x.id}>{x.label}</Tab>)}
        </TabList>
        <Caption1 className={s.note}>{note}</Caption1>
        <div className={s.controls}>
          <RadioGroup layout="horizontal" value={narrow ? 'narrow' : 'chat'}
                      onChange={(_, d) => setNarrow(d.value === 'narrow')} aria-label="Width">
            <Radio value="chat" label="Chat width (680px)" />
            <Radio value="narrow" label="Narrow window (360px)" />
          </RadioGroup>
          <RadioGroup layout="horizontal" value={themeName}
                      onChange={(_, d) => setThemeName(d.value as 'paper' | 'midnight')} aria-label="Deck theme">
            <Radio value="paper" label="Paper theme" />
            <Radio value="midnight" label="Midnight theme" />
          </RadioGroup>
          <Switch checked={reducedMotion} onChange={(_, d) => setReducedMotion(d.checked)}
                  label="Reduced motion" />
          <Button icon={<ArrowClockwise20Regular />} onClick={() => setRunId((n) => n + 1)}>Replay</Button>
          {(scenario === 'live' || scenario === 'fast') && working && (
            <Button icon={<Stop16Regular />} onClick={sim.stop}>Press Stop</Button>
          )}
        </div>
        <Divider style={{ marginTop: tokens.spacingVerticalL }} />

        <div className={s.transcript} style={{ width }}>
          {scenario === 'busy' ? (
            <>
              <div className={s.userBubble}><Text>Make me a 6-slide deck on putting solar panels on our schools, for the board</Text></div>
              {card}
              <div className={s.userBubble}><Text>Also draft a short email to parents about it</Text></div>
              <BusyModelBar busyWith="building your deck (slide 4 of 6)"
                            options={[{ profile: 'Aerolink', model: 'claude-haiku-4-5' }]} />
              <Caption1 className={s.variantLabel}>Variant: several cloud profiles</Caption1>
              <BusyModelBar busyWith="building your deck (slide 4 of 6)"
                            options={[{ profile: 'Aerolink', model: 'claude-haiku-4-5' },
                                      { profile: 'OmniRoute', model: 'auto' }]} />
              <Caption1 className={s.variantLabel}>Variant: no cloud model set up</Caption1>
              <BusyModelBar busyWith="building your deck (slide 4 of 6)" options={[]} />
            </>
          ) : card}
        </div>
        {(scenario === 'done' || scenario === 'problems') && (
          <>
            <Caption1 className={s.note}>Slide sheet: the whole deck at a glance, as the layout engine placed it.</Caption1>
            <div className={s.sheet}>
              {sim.deck.slides.map((sl, i) => (
                <div key={sl.index} className={s.sheetSlide}>
                  <SlideView slide={i === 2 ? sim.deck.fixed : sl} width={420} />
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </PrimnoxFluentProvider>
  );
}
