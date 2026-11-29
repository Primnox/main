import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Button,
  Caption1,
  Card,
  CardHeader,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  Subtitle2,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import {
  AddRegular,
  ChatRegular,
  DeleteRegular,
  FolderRegular,
  MoreHorizontalRegular,
  RenameRegular,
} from '@fluentui/react-icons';
import { api, type ProjectSuggestion } from '../../lib/crs';
import type { ChatApi } from '../data/useChat';
import { InstructionsEditor } from '../settings/InstructionsEditor';
import { NameDialog } from '../NameDialog';
import { EmptyState, Page, PageHeader } from '../PageChrome';

const useStyles = makeStyles({
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))',
    gap: tokens.spacingHorizontalM,
  },
  card: { cursor: 'pointer' },
  cardSelected: { outline: `${tokens.strokeWidthThick} solid ${tokens.colorBrandStroke1}` },
  icon: {
    width: '32px',
    height: '32px',
    display: 'grid',
    placeItems: 'center',
    borderRadius: tokens.borderRadiusMedium,
    backgroundColor: tokens.colorBrandBackground2,
    color: tokens.colorBrandForeground2,
  },
  meta: { color: tokens.colorNeutralForeground3 },
  section: { marginTop: tokens.spacingVerticalXXL },
  convo: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    width: '100%',
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalS}`,
    borderRadius: tokens.borderRadiusMedium,
    textAlign: 'left',
    color: tokens.colorNeutralForeground1,
    ':hover': { backgroundColor: tokens.colorNeutralBackground1Hover },
  },
  suggestion: { marginBottom: tokens.spacingVerticalM },
  instructions: { margin: `${tokens.spacingVerticalM} 0 ${tokens.spacingVerticalL}` },
  convoTitle: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
});

const relative = new Intl.RelativeTimeFormat(undefined, { numeric: 'auto' });

function ago(ms: number): string {
  const minutes = Math.round((ms - Date.now()) / 60000);
  if (Math.abs(minutes) < 60) return relative.format(minutes, 'minute');
  const hours = Math.round(minutes / 60);
  if (Math.abs(hours) < 24) return relative.format(hours, 'hour');
  return relative.format(Math.round(hours / 24), 'day');
}

/* Projects are the backend's folders: a named group of conversations, and
 * the instructions that apply to every chat filed in one.
 *
 * There is no per-project file store yet, so the card says what is true of a
 * folder (how many conversations, when one last moved, whether it has
 * instructions) and nothing it would have to invent. Deleting one returns its conversations to the top level; nothing in
 * them is lost, and the confirmation says so.
 */
export function ProjectsView({ chat, onOpenConversation }: { chat: ChatApi; onOpenConversation: (id: string) => void }) {
  const styles = useStyles();
  const { folders, conversations } = chat;
  const [selected, setSelected] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [renaming, setRenaming] = useState<{ id: string; name: string } | null>(null);
  const [deleting, setDeleting] = useState<{ id: string; name: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const byFolder = useMemo(() => {
    const map = new Map<string, any[]>();
    for (const c of conversations) {
      if (!c.folder_id) continue;
      map.set(c.folder_id, [...(map.get(c.folder_id) ?? []), c]);
    }
    return map;
  }, [conversations]);

  const [suggestions, setSuggestions] = useState<ProjectSuggestion[]>([]);
  const loadSuggestions = useCallback(() => {
    api
      .projectSuggestions()
      .then((d) => setSuggestions(d?.suggestions ?? []))
      .catch(() => setSuggestions([]));
  }, []);
  useEffect(() => loadSuggestions(), [loadSuggestions]);
  const titleOf = (id: string) => conversations.find((c) => c.id === id)?.title ?? 'A chat';

  const selectedFolder = folders.find((f) => f.id === selected);
  const loadInstructions = useCallback(() => api.folderInstructions(selected ?? ''), [selected]);
  const saveInstructions = useCallback(
    async (text: string) => {
      const saved = await api.setFolderInstructions(selected ?? '', text);
      await chat.refreshList().catch(() => undefined);
      return saved;
    },
    [selected, chat],
  );
  const selectedConversations = selected ? byFolder.get(selected) ?? [] : [];

  return (
    <Page>
      <PageHeader
        title="Projects"
        meta={folders.length > 0 ? `${folders.length}` : undefined}
        description="Group related conversations together. Move a chat into a project from its menu in the sidebar."
        actions={
          <Button className="pnx-jelly pnx-drop" appearance="primary" icon={<AddRegular />} onClick={() => setCreating(true)}>
            New project
          </Button>
        }
      />

      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      {suggestions.map((sg) => (
        <MessageBar key={sg.id} intent="info" layout="multiline" className={styles.suggestion}>
          <MessageBarBody>
            <Text weight="semibold">Make “{sg.name}” a project?</Text>{' '}
            {sg.conversation_ids.length} chats keep coming back to it:{' '}
            {sg.conversation_ids.slice(0, 3).map(titleOf).join(', ')}
            {sg.conversation_ids.length > 3 ? '…' : ''}
          </MessageBarBody>
          <MessageBarActions>
            <Button
              size="small"
              appearance="primary"
              onClick={async () => {
                try {
                  const { folder_id } = await api.acceptProjectSuggestion(sg.id);
                  await chat.refreshList().catch(() => undefined);
                  setSelected(folder_id);
                } catch (e) {
                  setError(e instanceof Error ? e.message : 'Could not make that project.');
                }
                loadSuggestions();
              }}
            >
              Create project
            </Button>
            <Button
              size="small"
              onClick={async () => {
                await api.declineProjectSuggestion(sg.id).catch(() => undefined);
                loadSuggestions();
              }}
            >
              No thanks
            </Button>
          </MessageBarActions>
        </MessageBar>
      ))}

      {folders.length === 0 ? (
        <EmptyState
          icon={<FolderRegular />}
          title="No projects yet"
          action={
            <Button appearance="secondary" icon={<AddRegular />} onClick={() => setCreating(true)}>
              Create a project
            </Button>
          }
        >
          A project keeps the chats about one thing together, like a trip, a course or a codebase.
        </EmptyState>
      ) : (
        <div className={`pnx-stagger ${styles.grid}`}>
          {folders.map((f) => {
            const members = byFolder.get(f.id) ?? [];
            const last = members.reduce((m, c) => Math.max(m, c.updated_at ?? 0), 0);
            const count = f.conversation_count ?? members.length;
            return (
              <Card
                key={f.id}
                className={mergeClasses(styles.card, selected === f.id && styles.cardSelected)}
                onClick={() => setSelected((s) => (s === f.id ? null : f.id))}
                selected={selected === f.id}
                aria-label={f.name}
              >
                <CardHeader
                  image={
                    <span className={styles.icon}>
                      <FolderRegular fontSize={16} />
                    </span>
                  }
                  header={<Text weight="semibold">{f.name}</Text>}
                  description={
                    <Caption1 className={styles.meta}>
                      {count} {count === 1 ? 'conversation' : 'conversations'}
                      {last ? ` · active ${ago(last)}` : ''}
                      {f.has_instructions ? ' · has instructions' : ''}
                    </Caption1>
                  }
                  action={
                    <Menu>
                      <MenuTrigger disableButtonEnhancement>
                        <Button
                          appearance="transparent"
                          icon={<MoreHorizontalRegular />}
                          aria-label={`${f.name} options`}
                          onClick={(e) => e.stopPropagation()}
                        />
                      </MenuTrigger>
                      {/* React events bubble through the portal, so without
                          this a menu choice would also toggle the card. */}
                      <MenuPopover onClick={(e) => e.stopPropagation()}>
                        <MenuList>
                          <MenuItem icon={<RenameRegular />} onClick={() => setRenaming({ id: f.id, name: f.name })}>
                            Rename
                          </MenuItem>
                          <MenuItem icon={<DeleteRegular />} onClick={() => setDeleting({ id: f.id, name: f.name })}>
                            Delete
                          </MenuItem>
                        </MenuList>
                      </MenuPopover>
                    </Menu>
                  }
                />
              </Card>
            );
          })}
        </div>
      )}

      {selectedFolder && (
        <div className={styles.section}>
          <Subtitle2>{selectedFolder.name}</Subtitle2>
          <div className={styles.instructions}>
            <InstructionsEditor
              key={selectedFolder.id}
              label="Project instructions"
              hint="Used in every chat in this project, after your own instructions from Settings › Personalization."
              placeholder={'This is my final-year thesis on federated learning.\nCite sources in APA. Assume I know ML basics.'}
              load={loadInstructions}
              save={saveInstructions}
            />
          </div>
          {selectedConversations.length === 0 ? (
            <EmptyState compact title="Nothing in this project yet">
              Open a chat's menu in the sidebar and choose Move to folder.
            </EmptyState>
          ) : (
            selectedConversations.map((c) => (
              <button key={c.id} type="button" className={styles.convo} onClick={() => onOpenConversation(c.id)}>
                <ChatRegular fontSize={16} />
                <span className={styles.convoTitle}>{c.title}</span>
                <Caption1 className={styles.meta}>{ago(c.updated_at)}</Caption1>
              </button>
            ))
          )}
        </div>
      )}

      <NameDialog
        open={creating}
        title="New project"
        label="Name"
        submitLabel="Create"
        onSubmit={async (name) => {
          const folder = await chat.createFolder(name);
          setSelected(folder.id);
        }}
        onClose={() => setCreating(false)}
      />
      <NameDialog
        open={!!renaming}
        title="Rename project"
        label="Name"
        initial={renaming?.name}
        onSubmit={(name) => chat.renameFolder(renaming!.id, name)}
        onClose={() => setRenaming(null)}
      />
      <Dialog open={!!deleting} onOpenChange={(_, d) => !d.open && setDeleting(null)}>
        <DialogSurface>
          <DialogBody>
            <DialogTitle>Delete "{deleting?.name}"?</DialogTitle>
            <DialogContent>
              Its conversations move back to the sidebar, and nothing in them is deleted. The project's instructions
              are deleted with it.
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setDeleting(null)}>
                Cancel
              </Button>
              <Button
                appearance="primary"
                onClick={async () => {
                  const target = deleting;
                  setDeleting(null);
                  if (!target) return;
                  try {
                    await chat.deleteFolder(target.id);
                    if (selected === target.id) setSelected(null);
                  } catch (e) {
                    setError(e instanceof Error ? e.message : 'Could not delete that project.');
                  }
                }}
              >
                Delete
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </Page>
  );
}
