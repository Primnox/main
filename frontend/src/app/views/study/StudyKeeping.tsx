import { useState } from 'react';
import { Button, Caption1, Input, makeStyles, mergeClasses } from '@fluentui/react-components';
import { STUDY_FONT, studyVar as v } from '@primnox/ui';
import type { LessonState, LessonStateItem } from '../../../lib/crs';

const useStyles = makeStyles({
  card: {
    backgroundColor: v('card'),
    border: `1px solid ${v('cardBorder')}`,
    borderRadius: '16px',
    boxShadow: v('cardShadow'),
    padding: '14px 16px',
    boxSizing: 'border-box',
    fontFamily: STUDY_FONT,
    color: v('text'),
    display: 'flex',
    flexDirection: 'column',
    gap: '10px',
    maxHeight: '340px',
    overflowY: 'auto',
  },
  head: { display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: '8px' },
  title: { fontSize: '13px', fontWeight: 600 },
  lbl: { fontSize: '11px', letterSpacing: '.08em', textTransform: 'uppercase', color: v('text3'), fontWeight: 600 },
  group: { display: 'flex', flexDirection: 'column', gap: '4px' },
  item: { display: 'flex', flexDirection: 'column', gap: '2px', padding: '6px 0', borderTop: `1px solid ${v('cardBorder')}` },
  text: { fontSize: '13px', lineHeight: '1.4', overflowWrap: 'anywhere' },
  replaced: { fontSize: '11px', color: v('text3'), textDecoration: 'line-through' },
  meta: { display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap' },
  origin: { fontSize: '11px', color: v('text3') },
  actions: { display: 'flex', gap: '4px', marginLeft: 'auto' },
  editRow: { display: 'flex', gap: '6px', alignItems: 'center' },
  empty: { color: v('text3'), fontSize: '12px' },
  muted: { color: v('text3') },
});

/* Where an item came from, in words the learner reads. The origin is set by
   the lesson's code, never by a model, so this only names it. */
export function originLabel(origin: string): string {
  if (origin === 'user') return 'You';
  if (origin === 'lesson') return 'Lesson';
  if (origin.startsWith('lesson:step ')) return origin.replace('lesson:', 'Lesson, ');
  if (origin.startsWith('engine:')) return `Engine · ${origin.slice('engine:'.length).replace(/_/g, ' ')}`;
  return origin;
}

const KIND_LABEL: Record<LessonStateItem['kind'], string> = {
  goal: 'Goal',
  focus: 'Focus',
  level: 'Level',
  question: 'Questions',
  fact: 'Facts on the drawing',
};
/* What the lesson worked out itself: it can be left out, but not reworded. */
const computed = (item: LessonStateItem) => item.kind === 'fact' || item.key.startsWith('predict:');
const KIND_ORDER: LessonStateItem['kind'][] = ['goal', 'focus', 'level', 'question', 'fact'];

/* "Keeping in mind" for a lesson: what the tutor is working from, grouped,
   each with where it came from. The learner can change the wording, remove an
   item, or put a removed one back, and the next answer is built from what is
   left (study/state.py `kept`). Nothing here is deleted. */
export function StudyKeeping({ state, onEdit, onRemove, onRestore }: {
  state: LessonState | null;
  onEdit: (key: string, text: string) => void;
  onRemove: (key: string) => void;
  onRestore: (key: string) => void;
}) {
  const s = useStyles();
  const [editing, setEditing] = useState<{ key: string; text: string } | null>(null);
  if (!state) return null;

  const groups = KIND_ORDER
    .map((kind) => ({ kind, items: state.items.filter((i) => i.kind === kind) }))
    .filter((g) => g.items.length > 0);

  return (
    <section className={s.card} aria-label="Keeping in mind" data-keeping="">
      <div className={s.head}>
        <span className={s.title}>Keeping in mind</span>
        <Caption1 className={s.muted}>{state.items.length} {state.items.length === 1 ? 'item' : 'items'}</Caption1>
      </div>

      <Caption1 className={s.muted}>What your tutor answers from. Change something here and the next answer follows it.</Caption1>

      {groups.length === 0 && <Caption1 className={s.empty}>Nothing yet. It fills in as you go.</Caption1>}

      {groups.map((g) => (
        <div key={g.kind} className={s.group}>
          <span className={s.lbl}>{KIND_LABEL[g.kind]}</span>
          {g.items.map((item) => (
            <div key={item.key} className={s.item} data-keeping-item={item.key}>
              {editing?.key === item.key ? (
                <form
                  className={s.editRow}
                  onSubmit={(e) => { e.preventDefault(); onEdit(item.key, editing.text); setEditing(null); }}
                >
                  <Input
                    aria-label={`Wording for ${item.text}`}
                    value={editing.text}
                    onChange={(_, d) => setEditing({ key: item.key, text: d.value })}
                    maxLength={300}
                    style={{ flex: 1 }}
                  />
                  <Button size="small" appearance="primary" type="submit" disabled={!editing.text.trim()}>Save</Button>
                  <Button size="small" appearance="subtle" type="button" onClick={() => setEditing(null)}>Cancel</Button>
                </form>
              ) : (
                <>
                  <span className={s.text}>{item.text}</span>
                  {item.replaces && <span className={s.replaced}>{item.replaces}</span>}
                  <div className={s.meta}>
                    <span className={s.origin}>{originLabel(item.origin)}</span>
                    {item.status === 'answered' && <span className={s.origin}>answered</span>}
                    {item.status === 'edited' && <span className={s.origin}>your wording</span>}
                    <span className={s.actions}>
                      {!computed(item) && (
                        <Button size="small" appearance="subtle" onClick={() => setEditing({ key: item.key, text: item.text })}>
                          Edit
                        </Button>
                      )}
                      <Button size="small" appearance="subtle" onClick={() => onRemove(item.key)}>Remove</Button>
                    </span>
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      ))}

      {state.removed.length > 0 && (
        <div className={s.group}>
          <span className={s.lbl}>Removed</span>
          {state.removed.map((item) => (
            <div key={item.key} className={mergeClasses(s.item, s.muted)} data-keeping-removed={item.key}>
              <span className={s.text}>{item.text}</span>
              <span className={s.actions}>
                <Button size="small" appearance="subtle" onClick={() => onRestore(item.key)}>Put back</Button>
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
