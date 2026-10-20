import { useState } from 'react';
import {
  Body1,
  Caption1,
  Switch,
  ToggleButton,
  Title3,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { PrimnoxFluentProvider, StudyStage, sampleAvlLesson, type StudyStyle } from '@primnox/ui';

/* The study drawing pipeline's renderer, playing a real lesson.
 *
 * The lesson is the backend pipeline's output without the model: the AVL
 * engine ran the inserts, the skeleton split its steps into beats and wrote
 * the captions and the prediction, the validator passed it, and the layout
 * placed every node. Gemma's part (rewording captions, adding notes) only ever
 * replaces text on top of this, so what you see here is the floor a lesson
 * falls back to, not a mock. Regenerate it with
 * scripts/study_suite/sample_lesson.py.
 */

const useStyles = makeStyles({
  page: {
    minHeight: '100%',
    backgroundColor: tokens.colorNeutralBackground1,
    color: tokens.colorNeutralForeground1,
  },
  panel: {
    maxWidth: '880px',
    margin: '0 auto',
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalXL,
    padding: `${tokens.spacingVerticalXXL} ${tokens.spacingHorizontalL}`,
  },
  head: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    columnGap: tokens.spacingHorizontalL,
    rowGap: tokens.spacingVerticalS,
  },
  intro: { display: 'flex', flexDirection: 'column', rowGap: tokens.spacingVerticalXS, maxWidth: '60ch' },
  muted: { color: tokens.colorNeutralForeground3 },
  facts: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))',
    gap: tokens.spacingHorizontalM,
    margin: 0,
    padding: 0,
    listStyleType: 'none',
  },
  fact: {
    display: 'flex',
    flexDirection: 'column',
    rowGap: tokens.spacingVerticalXXS,
    paddingTop: tokens.spacingVerticalS,
    borderTop: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
});

const FACTS = [
  ['Engine', 'Ran the six inserts and every rotation. Positions and balances come from its states.'],
  ['Skeleton', 'Split the 13 steps into 9 beats, wrote each caption, and built the three predictions.'],
  ['Validator', 'Checked every id, step range and prediction answer against the engine before layout.'],
  ['Renderer', 'Draws the frames it is given and glides nodes by id. It decides nothing about the tree.'],
] as const;

export function StudyPipelineDemo() {
  const s = useStyles();
  const [mode, setMode] = useState<'dark' | 'light'>('dark');
  // The provider remounts on a theme change; these keep the learner's place.
  const [beat, setBeat] = useState(0);
  const [style, setStyle] = useState<StudyStyle>('clean');

  return (
    <PrimnoxFluentProvider key={mode} mode={mode}>
      <div className={s.page}>
        <div className={s.panel}>
          <div className={s.head}>
            <div className={s.intro}>
              <Title3 as="h1">Drawing pipeline</Title3>
              <Body1 className={s.muted}>
                An AVL lesson as the backend builds it before the model touches it. Try the predictions, then switch
                to the clean style: the strokes change, the positions don't.
              </Body1>
            </div>
            <Switch
              checked={mode === 'light'}
              onChange={(_, data) => setMode(data.checked ? 'light' : 'dark')}
              label={mode === 'dark' ? 'Dark theme' : 'Light theme'}
            />
            <ToggleButton size="small" checked={style === 'whiteboard'} onClick={() => setStyle(style === 'clean' ? 'whiteboard' : 'clean')}>
              Hand-drawn
            </ToggleButton>
          </div>

          <StudyStage
            lesson={sampleAvlLesson}
            initialBeat={beat}
            onBeatChange={setBeat}
            style={style}
          />

          <ul className={s.facts} aria-label="Who did what">
            {FACTS.map(([name, text]) => (
              <li key={name} className={s.fact}>
                <Caption1><strong>{name}</strong></Caption1>
                <Caption1 className={s.muted}>{text}</Caption1>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </PrimnoxFluentProvider>
  );
}
