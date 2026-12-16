import { useEffect, useMemo, useRef, useState } from 'react';
import { Button, Caption1, Dialog, DialogSurface, DialogTitle, makeStyles, mergeClasses, Text, Title2, tokens, Tooltip } from '@fluentui/react-components';
import { PnxDismiss, PnxSpeaker } from '@primnox/ui';
import { face } from './engine';
import { Face, useStrip } from './Face';
import { setFaceSound, useFaceSound } from './facePref';
import type { Mood } from './faceMood';
import { MOOD_INFO } from './moods';
import { placeInTime, spanOf } from './timeline';

/* Primnox's face, filling the window: every mood it has, and the time machine, where the
 * loop is your own chats from the first to now. */

const OPEN = 'pnx-face-stage';
export const openFaceStage = (mood: Mood = 'home') => window.dispatchEvent(new CustomEvent(OPEN, { detail: mood }));

const GROUPS: [string, Mood[]][] = [
  ['Every day', ['home', 'rest', 'idle', 'listening', 'night', 'bored', 'curious']],
  ['At work', ['thinking', 'writing', 'tools', 'web', 'sandbox', 'busy', 'needs', 'done', 'error', 'stopped']],
  ['Memory', ['gathering', 'found', 'saved', 'update', 'forget', 'topics', 'unsure']],
  ['Privacy', ['local', 'cloud', 'incognito', 'backup']],
  ['Life', ['ideas', 'week', 'loose', 'growing', 'anniversary', 'birth']],
  ['Character', ['laughing', 'proud', 'serious', 'confused', 'cheeky', 'inverted']],
];

const useStyles = makeStyles({
  surface: {
    width: '100vw', maxWidth: '100vw', height: ['100vh', '100dvh'], maxHeight: '100vh', margin: 0, border: 'none', borderRadius: 0, boxSizing: 'border-box',
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalL} ${tokens.spacingVerticalL}`,
    display: 'flex', flexDirection: 'column', backgroundColor: tokens.colorNeutralBackground3, backgroundImage: 'none',
  },
  top: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  grow: { flex: 1 },
  stage: { flex: 1, minHeight: '160px', position: 'relative', cursor: 'grab', touchAction: 'none', userSelect: 'none', ':active': { cursor: 'grabbing' } },
  still: { cursor: 'default', touchAction: 'auto', ':active': { cursor: 'default' } },
  words: { textAlign: 'center', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: tokens.spacingVerticalXS, minHeight: '84px' },
  about: { color: tokens.colorNeutralForeground3, textAlign: 'center' },
  slider: { width: 'min(520px, 86vw)', accentColor: 'var(--pnx-main)', marginTop: tokens.spacingVerticalS },
  /* Side by side where they all fit; otherwise one line to push sideways. */
  moods: { display: 'flex', gap: tokens.spacingHorizontalXL, overflowX: 'auto', paddingTop: tokens.spacingVerticalM, paddingBottom: tokens.spacingVerticalXS },
  group: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, flex: '1 0 190px', maxWidth: '300px', ':first-child': { marginLeft: 'auto' }, ':last-child': { marginRight: 'auto' } },
  groupName: { color: tokens.colorNeutralForeground3 },
  chips: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS },
  chip: {
    padding: `${tokens.spacingVerticalXS} ${tokens.spacingHorizontalM}`, borderRadius: tokens.borderRadiusCircular, fontSize: tokens.fontSizeBase200,
    border: `1px solid ${tokens.colorNeutralStroke2}`, color: tokens.colorNeutralForeground2,
    ':hover': { color: tokens.colorNeutralForeground1, backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  chipOn: { color: tokens.colorNeutralForeground1, backgroundColor: 'var(--pnx-brand-soft)', border: '1px solid var(--pnx-main)' },
});

type Chat = { id: string; title: string; updated_at: string | number; incognito?: boolean };
const msOf = (c: Chat) => (typeof c.updated_at === 'number' ? c.updated_at : new Date(c.updated_at).getTime());

export function FaceStage({ chats, onOpen }: { chats: Chat[]; onOpen: (id: string) => void }) {
  const s = useStyles();
  const can = useStrip();
  const [mood, setMood] = useState<Mood | null>(null);
  useEffect(() => {
    const on = (e: Event) => setMood((e as CustomEvent<Mood>).detail);
    window.addEventListener(OPEN, on);
    return () => window.removeEventListener(OPEN, on);
  }, []);
  if (!mood) return null;
  return (
    <Dialog open onOpenChange={(_, d) => !d.open && setMood(null)}>
      <DialogSurface className={s.surface} data-no-swipe>
        {can ? (
          <Stage mood={mood} setMood={setMood} chats={chats} onOpen={(id) => { setMood(null); onOpen(id); }} onClose={() => setMood(null)} />
        ) : (
          <>
            <div className={s.top}><DialogTitle>Primnox</DialogTitle><span className={s.grow} /><Close onClick={() => setMood(null)} /></div>
            <Text>The strip can’t be drawn on this device. Primnox is wearing the drop instead.</Text>
          </>
        )}
      </DialogSurface>
    </Dialog>
  );
}

const Close = ({ onClick }: { onClick: () => void }) => (
  <Tooltip content="Close" relationship="label"><Button appearance="subtle" icon={<PnxDismiss />} onClick={onClick} /></Tooltip>
);

function Stage({ mood, setMood, chats, onOpen, onClose }: { mood: Mood; setMood: (m: Mood) => void; chats: Chat[]; onOpen: (id: string) => void; onClose: () => void }) {
  const s = useStyles();
  const sound = useFaceSound();
  const box = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; d: number } | null>(null);
  const [back, setBack] = useState(0.06);
  const kept = useMemo(() => chats.filter((c) => !c.incognito && msOf(c) > 0).sort((a, b) => msOf(b) - msOf(a)), [chats]);
  const span = useMemo(() => spanOf(kept.map((c) => msOf(c)), Date.now()), [kept]);
  const marks = useMemo(() => kept.slice(0, 120).map((c) => placeInTime(msOf(c), span)), [kept, span]);
  const travelling = mood === 'time';
  const here = travelling ? kept.reduce<Chat | null>((a, c) => (!a || Math.abs(placeInTime(msOf(c), span) - back) < Math.abs(placeInTime(msOf(a), span) - back) ? c : a), null) : null;

  useEffect(() => face.marks(marks), [marks, mood]);
  useEffect(() => face.time(back), [back, mood]);

  return (
    <>
      <div className={s.top}>
        <DialogTitle as="h2">Primnox</DialogTitle>
        <span className={s.grow} />
        {kept.length > 0 && (
          <Button appearance={travelling ? 'primary' : 'secondary'} onClick={() => setMood(travelling ? 'home' : 'time')}>Time machine</Button>
        )}
        <Tooltip content={sound ? 'Turn its sounds off' : 'Turn its sounds on'} relationship="label">
          <Button appearance={sound ? 'primary' : 'subtle'} aria-pressed={sound} icon={<PnxSpeaker />} onClick={() => { setFaceSound(!sound); face.sound(!sound); }} />
        </Tooltip>
        <Close onClick={onClose} />
      </div>
      <div
        ref={box}
        className={mergeClasses(s.stage, !travelling && s.still)}
        onPointerDown={(e) => {
          if (!travelling) return void face.poke();
          drag.current = { x: e.clientX, d: back };
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          if (drag.current) setBack(Math.max(0.02, Math.min(0.96, drag.current.d + ((e.clientX - drag.current.x) / r.width) * 1.1)));
          else face.look((e.clientX - r.left) / r.width - 0.5, (e.clientY - r.top) / r.height - 0.5);
        }}
        onPointerUp={() => { drag.current = null; }}
        onPointerCancel={() => { drag.current = null; }}
        onPointerLeave={() => face.look(0, 0)}
      >
        <Face mood={mood} width="100%" height="100%" rank={10} style={{ position: 'absolute', inset: 0 }} />
      </div>
      <div className={s.words} aria-live="polite">
        {here ? (
          <>
            <Caption1 className={s.about}>{new Date(msOf(here)).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}</Caption1>
            <Button size="large" appearance="subtle" onClick={() => onOpen(here.id)}>{here.title}</Button>
            <input
              className={s.slider} type="range" min={0.02} max={0.96} step={0.005} value={0.98 - back} aria-label="Travel through your chats"
              aria-valuetext={here.title} onChange={(e) => setBack(0.98 - Number(e.target.value))}
            />
          </>
        ) : (
          <>
            <Title2 as="h3">{MOOD_INFO[mood].name}</Title2>
            <Text className={s.about}>{MOOD_INFO[mood].about}</Text>
          </>
        )}
      </div>
      {!travelling && (
        <div className={s.moods} role="group" aria-label="Its moods">
          {GROUPS.map(([name, moods]) => (
            <div key={name} className={s.group}>
              <Caption1 className={s.groupName}>{name}</Caption1>
              <div className={s.chips}>
                {moods.map((m) => (
                  <button key={m} type="button" aria-pressed={m === mood} className={mergeClasses(s.chip, m === mood && s.chipOn)} onClick={() => setMood(m)}>
                    {MOOD_INFO[m].name}
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
