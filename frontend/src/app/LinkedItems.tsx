import { useCallback, useEffect, useId, useState } from 'react';
import {
  Button, Caption1, Input, InteractionTag, InteractionTagPrimary, InteractionTagSecondary, Spinner, TagGroup, Tooltip, makeStyles, mergeClasses, tokens,
} from '@fluentui/react-components';
import {
  AlertRegular, CalendarLtrRegular, ChatRegular, DismissRegular, DocumentTextRegular, LinkRegular, TaskListLtrRegular,
} from '@fluentui/react-icons';
import { api, type LinkKind, type LinkedItem } from '../lib/crs';
import { useOpenItem } from './data/openItem';

const useStyles = makeStyles({
  root: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS },
  head: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  label: { color: tokens.colorNeutralForeground3, fontWeight: tokens.fontWeightSemibold },
  chips: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS },
  chip: { cursor: 'pointer', maxWidth: '100%' },
  done: { textDecorationLine: 'line-through' },
  picker: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  result: {
    display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, textAlign: 'left', border: 'none',
    background: 'none', color: tokens.colorNeutralForeground1, cursor: 'pointer', font: 'inherit',
    padding: `${tokens.spacingVerticalXXS} ${tokens.spacingHorizontalXS}`, borderRadius: tokens.borderRadiusMedium,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  muted: { color: tokens.colorNeutralForeground3 },
});

export const KIND_ICON: Record<LinkKind, JSX.Element> = {
  task: <TaskListLtrRegular />,
  event: <CalendarLtrRegular />,
  reminder: <AlertRegular />,
  note: <DocumentTextRegular />,
  conversation: <ChatRegular />,
};
const HOW: Record<string, string> = {
  made_in: 'made in this chat', made_here: 'made here', reminder: 'its reminder', about: 'what it is about',
  step: 'a step', part_of: 'part of', linked: 'linked',
};

/* Everything connected to one item, each a chip that opens it, and a way to
 * link something else. Links someone made can be removed here; the ones that
 * are facts (the chat it was made in, its reminders, its steps) cannot. */
export function LinkedItems({ id, label = 'Linked', only, refresh }: {
  id: string;
  label?: string;
  /** Show only these kinds of connection (e.g. what a chat made). */
  only?: string[];
  /** Changes when the list may have changed (a new turn), to read it again. */
  refresh?: unknown;
}) {
  const styles = useStyles();
  const open = useOpenItem();
  const uid = useId();
  const [items, setItems] = useState<LinkedItem[] | null>(null);
  const [picking, setPicking] = useState(false);
  const [query, setQuery] = useState('');
  const [found, setFound] = useState<LinkedItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setItems((await api.linked(id)).items ?? []);
    } catch {
      setItems([]);
    }
  }, [id]);
  useEffect(() => {
    load();
  }, [load, refresh]);

  useEffect(() => {
    if (!picking || !query.trim()) {
      setFound([]);
      return;
    }
    let live = true;
    const t = setTimeout(() => {
      api.linkSearch(query.trim())
        .then((d) => live && setFound((d.items ?? []).filter((i) => i.id !== id && !items?.some((x) => x.id === i.id))))
        .catch(() => live && setFound([]));
    }, 200);
    return () => {
      live = false;
      clearTimeout(t);
    };
  }, [query, picking, id, items]);

  const add = async (other: LinkedItem) => {
    try {
      setError(null);
      await api.link(id, other.id);
      setPicking(false);
      setQuery('');
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };
  const remove = async (other: LinkedItem) => {
    await api.unlink(id, other.id).catch(() => undefined);
    await load();
  };

  if (items === null) return <Spinner size="extra-tiny" />;
  const shown = only ? items.filter((i) => i.how && only.includes(i.how)) : items;
  return (
    <div className={styles.root}>
      <div className={styles.head}>
        <Caption1 className={styles.label}>{label}</Caption1>
        <Button size="small" appearance="subtle" icon={<LinkRegular />} onClick={() => setPicking((p) => !p)}>
          Link to…
        </Button>
      </div>
      {shown.length === 0 && !picking && <Caption1 className={styles.muted}>Nothing yet.</Caption1>}
      {shown.length > 0 && (
        <TagGroup className={mergeClasses(styles.chips, 'pmx-stagger')} aria-label={label}>
          {shown.map((i) => (
            /* Two buttons, not one: opening the item and (for a link someone
               made) removing it. A dismissible Tag is a single button, so
               clicking to open it would also have been the way to unlink it. */
            <InteractionTag key={i.id} size="small" appearance="outline" value={i.id} className={styles.chip}>
              <Tooltip content={`${i.kind}${i.detail ? ` · ${i.detail}` : ''} · ${HOW[i.how ?? 'linked']}`} relationship="description">
                <InteractionTagPrimary
                  icon={KIND_ICON[i.kind]}
                  hasSecondaryAction={i.how === 'linked'}
                  onClick={() => open({ kind: i.kind, id: i.id, start: i.start })}
                >
                  <span className={i.done ? styles.done : undefined}>{i.title}</span>
                </InteractionTagPrimary>
              </Tooltip>
              {/* Labelled by itself: Fluent's default prefixes the chip's
                  title, which read "Viva Unlink Viva". */}
              {i.how === 'linked' && (
                <InteractionTagSecondary
                  id={`${uid}-${i.id}`}
                  aria-labelledby={`${uid}-${i.id}`}
                  aria-label={`Unlink ${i.title}`}
                  onClick={() => remove(i)}
                />
              )}
            </InteractionTag>
          ))}
        </TagGroup>
      )}
      {picking && (
        <div className={styles.picker}>
          <Input
            size="small"
            autoFocus
            value={query}
            placeholder="Search tasks, events, notes, chats…"
            aria-label="Find something to link"
            contentAfter={<Button size="small" appearance="transparent" icon={<DismissRegular />} aria-label="Close" onClick={() => setPicking(false)} />}
            onChange={(_, d) => setQuery(d.value)}
          />
          {found.map((i) => (
            <button key={i.id} type="button" className={styles.result} onClick={() => add(i)}>
              {KIND_ICON[i.kind]} <span>{i.title}</span>
              {i.detail && <Caption1 className={styles.muted}>{i.detail}</Caption1>}
            </button>
          ))}
          {error && <Caption1 role="alert">{error}</Caption1>}
        </div>
      )}
    </div>
  );
}
