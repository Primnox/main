/* Under a finished reply: what is still open on the list the model made for itself. A list that said "3 of 4"
 * and then scrolled away was a step nobody did and nobody mentioned. */
import { Body1Strong, Button, makeStyles, tokens } from '@fluentui/react-components';
import { TaskList, type Task } from './SessionPanes';

const useStyles = makeStyles({
  card: { display: 'flex', flexDirection: 'column', gap: '10px', marginTop: '14px', padding: '16px 18px', borderRadius: '16px', backgroundColor: 'var(--pnx-desk)', color: tokens.colorNeutralForeground1 },
  head: { display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: '8px' },
});

export function StillToDo({ open, onCarryOn }: { open: Task[]; onCarryOn?: () => void }) {
  const s = useStyles();
  if (!open.length) return null;
  return (
    <section className={s.card} aria-label="Still to do">
      <div className={s.head}>
        <Body1Strong>{open.length === 1 ? 'One thing is still to do' : `${open.length} things are still to do`}</Body1Strong>
        {onCarryOn && (
          <Button size="small" appearance="primary" onClick={onCarryOn}>
            Carry on
          </Button>
        )}
      </div>
      <TaskList tasks={open.map((t) => ({ ...t, status: 'todo' }))} />
    </section>
  );
}
