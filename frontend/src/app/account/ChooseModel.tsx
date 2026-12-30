/* After the first sign-in, when nothing can answer yet: the ways to get a model, each said by what it costs you.
 * Primnox used to start with OmniRoute chosen, a program most people didn't have, so a new person's first message failed
 * or was repeated back at them. Now the first screen asks, and anything found on this PC is one press away. */
import { useCallback, useEffect, useState } from 'react';
import { Body1, Button, Link, MessageBar, MessageBarBody, Title1, makeStyles, mergeClasses, tokens } from '@fluentui/react-components';
import { GooSpinner } from '@primnox/ui';
import { api, friendlyError, type ModelProfiles, type SubscriptionCli } from '../../lib/crs';
import { IS_WEB } from '../../lib/platform';
import { COLOURS, INK } from '../desk/colours';
import { Motif, type MotifName } from '../desk/Motif';
import { ProfileDialog } from '../settings/ProfileDialog';
import { onAnotherPc, useAiCredits } from './credits';

const [TEAL, LAVENDER, BONE, AMBER] = COLOURS;

const useStyles = makeStyles({
  page: { margin: 'auto', width: 'min(1080px, 100%)', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXL },
  head: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, maxWidth: '60ch' },
  title: { margin: 0, letterSpacing: '-0.03em' },
  lead: { color: tokens.colorNeutralForeground2 },
  tiles: { display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(236px, 1fr))', gap: tokens.spacingHorizontalM, '@media (max-width: 860px)': { gridTemplateColumns: 'minmax(0, 1fr)' } },
  tile: {
    position: 'relative',
    overflow: 'hidden',
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalS,
    minHeight: '320px',
    padding: tokens.spacingHorizontalXXL,
    borderRadius: '24px',
    color: INK,
    '@media (max-width: 860px)': { minHeight: '196px' },
  },
  name: { margin: 0, fontWeight: 600, fontSize: '30px', lineHeight: 1.02, letterSpacing: '-0.045em', textWrap: 'balance' },
  words: { margin: 0, maxWidth: '26ch', fontSize: tokens.fontSizeBase300, lineHeight: tokens.lineHeightBase300 },
  picture: { position: 'absolute', right: '-8%', bottom: '-6%', width: '60%', height: 'auto', opacity: 0.9, '@media (max-width: 860px)': { width: '44%' } },
  // One under the other: side by side the second ran into the drawing.
  acts: { position: 'relative', zIndex: 1, display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalXS, marginTop: 'auto' },
  // Ink on the tile's colour, whichever theme the app is in: a themed button was grey on amber.
  act: {
    backgroundColor: INK,
    color: '#fff',
    border: 0,
    borderRadius: tokens.borderRadiusCircular,
    ':hover': { backgroundColor: '#26262f', color: '#fff' },
    ':hover:active': { backgroundColor: '#000', color: '#fff' },
    ':disabled': { backgroundColor: 'rgba(12,12,20,.32)', color: '#fff' },
    ':disabled:hover': { backgroundColor: 'rgba(12,12,20,.32)', color: '#fff' },
  },
  again: { color: INK, ':hover': { color: INK, backgroundColor: 'rgba(12,12,20,.1)' }, ':hover:active': { color: INK, backgroundColor: 'rgba(12,12,20,.16)' } },
  foot: { color: tokens.colorNeutralForeground3 },
  pageList: { margin: 0, width: '100%', gap: tokens.spacingVerticalM },
  tilesList: { gridTemplateColumns: 'minmax(0, 1fr)', gap: tokens.spacingVerticalS },
  row: { minHeight: 0, padding: '14px 16px', gap: '4px', borderRadius: '16px', '@media (max-width: 860px)': { minHeight: 0 } },
  nameList: { fontSize: '20px', letterSpacing: '-0.035em' },
  wordsList: { maxWidth: 'calc(100% - 78px)', fontSize: tokens.fontSizeBase200, lineHeight: tokens.lineHeightBase200 },
  pictureList: { width: '116px', right: '-22px', bottom: '-22px', '@media (max-width: 860px)': { width: '116px' } },
  actsList: { flexDirection: 'row', alignItems: 'center', marginTop: tokens.spacingVerticalXS },
});

type OllamaModel = string | { name: string };
const nameOf = (m: OllamaModel) => (typeof m === 'string' ? m : m.name);

/** What may be pressed for a ChatGPT plan, by how far this PC has got with it. */
const PLAN: Record<SubscriptionCli['state'], { words: string; label: string; action: 'install' | 'sign-in' | 'use' }> = {
  not_installed: { words: 'It goes through OpenAI’s Codex program, which isn’t on this PC yet.', label: 'Install Codex', action: 'install' },
  needs_sign_in: { words: 'Codex is here. Sign in to it once with your ChatGPT account.', label: 'Sign in', action: 'sign-in' },
  ready: { words: 'You’re signed in to Codex, so this is one press.', label: 'Use my plan', action: 'use' },
  in_use: { words: 'You’re signed in to Codex, so this is one press.', label: 'Use my plan', action: 'use' },
  problem: { words: 'Codex is here, and something is wrong with it.', label: 'Try it', action: 'use' },
};

export function ChooseModel({ onDone, list = false }: { onDone: () => void; /** Among the first screens (setup/Setup.tsx): one under the other, without a heading of its own. */ list?: boolean }) {
  const s = useStyles();
  const [models, setModels] = useState<ModelProfiles | null>(null);
  const [plan, setPlan] = useState<SubscriptionCli | null>(null);
  const [looking, setLooking] = useState(!IS_WEB);
  const [busy, setBusy] = useState<'ollama' | 'plan' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const ai = useAiCredits();

  const look = useCallback(async () => {
    setLooking(true);
    // Either may fail alone: a PC without Codex must still be offered Ollama.
    const [m, c] = await Promise.allSettled([api.models() as Promise<ModelProfiles>, api.subscriptionClis()]);
    if (m.status === 'fulfilled') setModels(m.value);
    if (c.status === 'fulfilled') setPlan(c.value.clis.find((x) => x.id === 'codex') ?? null);
    if (m.status === 'rejected') setError(friendlyError(m.reason));
    setLooking(false);
  }, []);
  useEffect(() => void (!IS_WEB && look()), [look]);

  const act = async (what: 'ollama' | 'plan', run: () => Promise<unknown>, done: boolean) => {
    setBusy(what);
    setError(null);
    try {
      await run();
      if (done) onDone();
      else await look();
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setBusy(null);
    }
  };

  const here = ((models?.ollama?.models ?? []) as OllamaModel[]).map(nameOf);
  const row = models?.profiles.find((p) => p.kind === 'ollama');
  const step = plan ? PLAN[plan.state] : null;
  const Look = <Button appearance="subtle" className={s.again} disabled={looking || busy !== null} onClick={() => void look()}>Look again</Button>;

  return (
    <div className={mergeClasses(s.page, list && s.pageList)}>
      {!list && <div className={s.head}>
        <Title1 as="h1" className={s.title}>What should answer you?</Title1>
        <Body1 className={s.lead}>Primnox works with the model you choose. You can add more and switch at any time.</Body1>
      </div>}

      {(error ?? ai.error) && (
        <MessageBar intent={!error && onAnotherPc(ai.error) ? 'info' : 'error'} layout="multiline">
          <MessageBarBody>{error ?? ai.error}</MessageBarBody>
        </MessageBar>
      )}

      <div className={mergeClasses(s.tiles, list && s.tilesList)}>
        {/* A browser reaches neither a program on the PC nor a plan signed in to there. */}
        {!IS_WEB && <Choice list={list} colour={TEAL} picture="home" name="A model on this PC" words={
          here.length ? 'Free, and nothing you write leaves this computer. Ollama is here and ready.'
            : models?.ollama?.running ? 'Free, and nothing you write leaves this computer. Ollama is running, with no model in it yet.'
              : 'Free, and nothing you write leaves this computer. It needs the Ollama program and some memory.'}>
          {looking && !models ? <GooSpinner size="tiny" /> : here.length ? (
            <Button className={s.act} disabled={busy !== null || !row} onClick={() => void act('ollama', async () => { await api.useModel(row!.name, here[0]); await api.activateModel(row!.name); }, true)}>
              {busy === 'ollama' ? 'Starting…' : `Use ${here[0]}`}
            </Button>
          ) : (
            <>
              <Button as="a" className={s.act} href={models?.ollama?.running ? 'https://ollama.com/search' : 'https://ollama.com/download'} target="_blank" rel="noreferrer">
                {models?.ollama?.running ? 'Find a model' : 'Get Ollama'}
              </Button>
              {Look}
            </>
          )}
        </Choice>}

        {!IS_WEB && <Choice list={list} colour={LAVENDER} picture="chat" name="Your ChatGPT plan" words={step ? step.words : 'Use the plan you already pay for, through OpenAI’s Codex program.'}>
          {looking && !plan ? <GooSpinner size="tiny" /> : step && (
            <>
              <Button className={s.act} disabled={busy !== null} onClick={() => void act('plan', () => api.subscriptionCliAction('codex', step.action), step.action === 'use')}>
                {busy === 'plan' ? (step.action === 'use' ? 'Trying it…' : 'Opening…') : step.label}
              </Button>
              {step.action !== 'use' && Look}
            </>
          )}
        </Choice>}

        {/* Not there at all when Primnox's server didn't answer: a tile that can do nothing is worse than none. */}
        {ai.credits && (ai.credits.has || ai.credits.can_ask || ai.credits.request) && (
          <Choice list={list} colour={BONE} picture="idea" name="AI credits from Primnox" words={
            ai.credits.has ? 'You have them: Primnox pays for your replies.'
              : ai.credits.request?.state === 'pending' ? 'You’ve asked. The answer shows up in Settings › Account.'
                : 'Primnox pays for your replies. Ask, and somebody on the team answers.'}>
            {ai.credits.has ? (
              <Button className={s.act} disabled={busy !== null || ai.busy !== null} onClick={() => void ai.use(onAnotherPc(ai.error)).then((ok) => ok && onDone())}>
                {ai.busy === 'use' ? 'Setting up…' : onAnotherPc(ai.error) ? 'Use them here instead' : 'Use my credits'}
              </Button>
            ) : ai.credits.can_ask && (
              <Button className={s.act} disabled={busy !== null || ai.busy !== null} onClick={() => void ai.ask('')}>
                {ai.busy === 'ask' ? 'Sending…' : 'Ask for credits'}
              </Button>
            )}
          </Choice>
        )}

        <Choice list={list} colour={AMBER} picture="work" name="A service, with your key" words={`OpenRouter, OpenAI, Anthropic, Groq and most others. ${IS_WEB ? 'The key is encrypted before it leaves this browser.' : 'The key stays in this PC’s own keychain.'}`}>
          <Button className={s.act} disabled={busy !== null} onClick={() => setAdding(true)}>Add a key</Button>
        </Choice>
      </div>

      {!list && <Body1 className={s.foot}>
        <Link as="button" inline onClick={onDone}>Later</Link>. You can look around, and nothing answers until you choose one in Settings › Models.
      </Body1>}

      <ProfileDialog open={adding} editing={null} onClose={() => setAdding(false)} onSaved={(next) => (next.active ? onDone() : setModels(next))} />
    </div>
  );
}

function Choice({ colour, picture, name, words, list, children }: { list?: boolean; colour: string; picture: MotifName; name: string; words: string; children: React.ReactNode }) {
  const s = useStyles();
  return (
    <section className={mergeClasses(s.tile, list && s.row)} style={{ backgroundColor: colour }} aria-label={name}>
      <h2 className={mergeClasses(s.name, list && s.nameList)}>{name}</h2>
      <p className={mergeClasses(s.words, list && s.wordsList)}>{words}</p>
      <Motif name={picture} className={mergeClasses(s.picture, list && s.pictureList)} />
      <div className={mergeClasses(s.acts, list && s.actsList)}>{children}</div>
    </section>
  );
}
