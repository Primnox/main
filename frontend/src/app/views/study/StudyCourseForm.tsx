import { useEffect, useState } from 'react';
import {
  Button,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Select,
  makeStyles,
} from '@fluentui/react-components';
import { Dialog } from '../../Dialog';
import type { CourseInput, StudyCourse } from '../../../lib/crs';
import { errorText } from '../../../lib/crs';

/* Making or editing a course: its name, a code like MA 204, the subject the
 * lessons are planned for, and the exam date if there is one. */

const useStyles = makeStyles({
  form: { display: 'flex', flexDirection: 'column', rowGap: '14px' },
  row: { display: 'flex', columnGap: '12px', '& > *': { flex: 1, minWidth: 0 } },
});

/* A date input's value is a local calendar day; the course keeps the start of
   that day as UTC milliseconds, and shows it back in local time. */
const toDay = (ms: number | null) => {
  if (ms === null) return '';
  const d = new Date(ms);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const fromDay = (day: string): number | null => {
  if (!day) return null;
  const [y, m, d] = day.split('-').map(Number);
  return new Date(y, m - 1, d).getTime();
};

/* An exam that has already happened cannot be counted down to. A date that was
   already on the course is left alone, so an old course can still be saved. */
export const examHasPassed = (day: string, original: string, now = new Date()): boolean => {
  if (!day || day === original) return false;
  const start = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  return (fromDay(day) ?? start) < start;
};
export const todayDay = (now = new Date()) => toDay(now.getTime());

export function StudyCourseForm({
  open, course, subjects, onSave, onClose,
}: {
  open: boolean;
  /* The course being edited; none for a new one. */
  course: StudyCourse | null;
  subjects: { key: string; label: string }[];
  onSave: (input: CourseInput) => Promise<void>;
  onClose: () => void;
}) {
  const s = useStyles();
  const [name, setName] = useState('');
  const [code, setCode] = useState('');
  const [subject, setSubject] = useState('other');
  const [exam, setExam] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setName(course?.name ?? '');
    setCode(course?.code ?? '');
    setSubject(course?.subject ?? 'other');
    setExam(toDay(course?.exam_at ?? null));
    setError(null);
  }, [open, course]);

  const save = async () => {
    if (!name.trim() || saving) return;
    if (examHasPassed(exam, toDay(course?.exam_at ?? null))) {
      setError('That exam date has already passed. Pick today or a later day.');
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await onSave({ name: name.trim(), code: code.trim(), subject, exam_at: fromDay(exam) });
      onClose();
    } catch (e) {
      setError(errorText(e, 'The course couldn’t be saved.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface>
        <form onSubmit={(e) => { e.preventDefault(); void save(); }}>
          <DialogBody>
            <DialogTitle>{course ? 'Edit course' : 'New course'}</DialogTitle>
            <DialogContent className={s.form}>
              <Field label="Name" required>
                <Input value={name} onChange={(_, d) => setName(d.value)} placeholder="Discrete maths" maxLength={80} autoFocus />
              </Field>
              <div className={s.row}>
                <Field label="Code" hint="Optional">
                  <Input value={code} onChange={(_, d) => setCode(d.value)} placeholder="MA 204" maxLength={16} />
                </Field>
                <Field label="Subject" hint="Lessons are planned for it">
                  <Select value={subject} onChange={(_, d) => setSubject(d.value)}>
                    {subjects.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
                  </Select>
                </Field>
              </div>
              <Field label="Exam date" hint="Optional; Study counts down to it">
                <Input type="date" min={todayDay()} value={exam} onChange={(_, d) => setExam(d.value)} />
              </Field>
              {error && <MessageBar intent="error"><MessageBarBody>{error}</MessageBarBody></MessageBar>}
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={onClose}>Cancel</Button>
              <Button appearance="primary" type="submit" disabled={!name.trim() || saving}>
                {saving ? 'Saving…' : course ? 'Save' : 'Create course'}
              </Button>
            </DialogActions>
          </DialogBody>
        </form>
      </DialogSurface>
    </Dialog>
  );
}
