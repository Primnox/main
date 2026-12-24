import { useMemo, useState } from 'react';
import {
  Button,
  Caption1,
  Card,
  CardHeader,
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
  MessageBarBody,
  Subtitle2,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { PnxAdd, PnxChat, PnxDelete, PnxFolder, PnxMore, PnxRename } from '@primnox/ui';
import type { ChatApi } from '../data/useChat';
import { NameDialog } from '../NameDialog';
import { EmptyState, Page, PageHeader } from '../PageChrome';
import { errorText } from '../../lib/crs';
import { ago } from '../../lib/ago';
import { morph } from '../../lib/morph';
import { failed, notice } from '../../lib/notice';
import { IS_WEB } from '../../lib/platform';
import { useDressed } from '../liquid/Painted';
import { ProjectMenu } from '../ProjectMenu';
import { ProjectPage } from '../projects/ProjectPage';
import { projectColours, projectsOf, type Project } from '../projects/project';
import { ProjectWall, WallComing } from '../projects/ProjectWall';
import { useChatDrop } from '../projects/useChatDrop';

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
  sectionHead: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: tokens.spacingHorizontalM, marginBottom: tokens.spacingVerticalS },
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
  convoTitle: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
});

/* lib/ago, as the rest of the app. This page had its own, which said "in 3
 * minutes" when the clock was a little behind the server's, "this minute" for
 * a change just made, and "340 days ago" where a date can be placed. */

/* Projects are the backend's folders: a named group of conversations.
 *
 * That is all a project is today — there is no per-project file store or
 * instruction set on the server — so the card says what is true of a folder
 * (how many conversations, when one last moved) and nothing it would have to
 * invent. Deleting one returns its conversations to the top level; nothing in
 * them is lost, and the confirmation says so.
 */
export function ProjectsView({ chat, onOpenConversation, onNewChat }: { chat: ChatApi; onOpenConversation: (id: string) => void; onNewChat?: (folderId: string) => void }) {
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

  const selectedFolder = folders.find((f) => f.id === selected);
  const selectedConversations = selected ? byFolder.get(selected) ?? [] : [];

  /* In Poured and Liquid the projects are a wall of tiles, and one that is pressed becomes the page (app/projects). Which
     one is open is kept here, so changing the style with one open leaves it open. */
  const dressed = useDressed();
  const projects = useMemo(() => (dressed ? projectsOf(folders, conversations) : []), [dressed, folders, conversations]);
  const colours = useMemo(() => projectColours(projects.map((p) => p.id)), [projects]);
  const [back, setBack] = useState<string | null>(null);
  const onDrop = useChatDrop((folderId, id) => {
    const to = folders.find((f) => f.id === folderId);
    if (conversations.find((c) => c.id === id)?.folder_id === folderId) return notice(`That chat is already in ${to?.name ?? 'this project'}.`);
    chat.moveToFolder(id, folderId).then(() => notice(`Moved to ${to?.name ?? 'the project'}.`), failed('Could not move that chat into the project.'));
  });
  const menu = (p: Project) => (
    <ProjectMenu
      project={p}
      onRename={(name) => chat.renameFolder(p.id, name)}
      onInstructions={(text) => chat.setFolderInstructions(p.id, text)}
      onMemoryOff={IS_WEB ? undefined : (off) => chat.setFolderMemoryOff(p.id, off).catch(failed('Could not change memory for that project.'))}
      onNewChat={onNewChat && (() => onNewChat(p.id))}
      onDelete={async () => {
        await chat.deleteFolder(p.id);
        setSelected((s) => (s === p.id ? null : s));
      }}
    />
  );
  const opened = projects.find((p) => p.id === selected);

  const wall = !dressed ? null : folders.length > 0 ? (
    <ProjectWall
      projects={projects}
      colours={colours}
      menu={menu}
      onDrop={onDrop}
      onOpen={(id, tile) => morph(tile, '.pnx-project-head', () => setSelected(id))}
      back={back}
    />
  ) : chat.conversationsLoaded === false ? (
    chat.listError ? (
      <EmptyState scene="offline" title="Your projects didn’t load" action={<Button onClick={() => void chat.refreshList().catch(() => undefined)}>Try again</Button>}>
        {chat.listError}
      </EmptyState>
    ) : <WallComing />
  ) : null;

  return (
    <>
    {opened ? (
    <Page key={opened.id}>
      <ProjectPage
        project={opened}
        colour={colours.get(opened.id)!}
        menu={menu(opened)}
        onDrop={onDrop}
        onBack={(head) => morph(head, `.pnx-wall-tile[data-thing="${CSS.escape(opened.id)}"]`, () => { setBack(opened.id); setSelected(null); })}
        onOpenConversation={onOpenConversation}
        onNewChat={onNewChat}
      />
    </Page>
    ) : (
    <Page key="all">
      <PageHeader
        title="Projects"
        meta={folders.length > 0 ? `${folders.length}` : undefined}
        description="Group related conversations together. Move a chat into a project from its menu in the sidebar."
        actions={
          <Button className="pnx-jelly pnx-drop" appearance="primary" icon={<PnxAdd />} onClick={() => setCreating(true)}>
            New project
          </Button>
        }
      />

      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      {wall ?? (folders.length === 0 ? (
        <EmptyState
          scene="projects"
          title="No projects yet"
          action={
            <Button appearance="secondary" icon={<PnxAdd />} onClick={() => setCreating(true)}>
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
                      <PnxFolder fontSize={16} />
                    </span>
                  }
                  header={<Text weight="semibold">{f.name}</Text>}
                  description={
                    <Caption1 className={styles.meta}>
                      {count} {count === 1 ? 'conversation' : 'conversations'}
                      {last ? ` · active ${ago(last)}` : ''}
                    </Caption1>
                  }
                  action={
                    <Menu>
                      <MenuTrigger disableButtonEnhancement>
                        <Button
                          appearance="transparent"
                          icon={<PnxMore />}
                          aria-label={`${f.name} options`}
                          onClick={(e) => e.stopPropagation()}
                        />
                      </MenuTrigger>
                      {/* React events bubble through the portal, so without
                          this a menu choice would also toggle the card. */}
                      <MenuPopover onClick={(e) => e.stopPropagation()}>
                        <MenuList>
                          <MenuItem icon={<PnxRename />} onClick={() => setRenaming({ id: f.id, name: f.name })}>
                            Rename
                          </MenuItem>
                          <MenuItem icon={<PnxDelete />} onClick={() => setDeleting({ id: f.id, name: f.name })}>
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
      ))}

      {!dressed && selectedFolder && (
        <div className={styles.section}>
          <div className={styles.sectionHead}>
            <Subtitle2>{selectedFolder.name}</Subtitle2>
            {onNewChat && selectedConversations.length > 0 && (
              <Button icon={<PnxAdd />} onClick={() => onNewChat(selectedFolder.id)}>New chat in this project</Button>
            )}
          </div>
          {selectedConversations.length === 0 ? (
            <EmptyState
              scene="projects"
              compact
              title="Nothing in this project yet"
              action={onNewChat && <Button icon={<PnxAdd />} onClick={() => onNewChat(selectedFolder.id)}>New chat in this project</Button>}
            >
              To bring in a chat you already have, open its menu in the sidebar and choose Move to project.
            </EmptyState>
          ) : (
            selectedConversations.map((c) => (
              <button key={c.id} type="button" className={styles.convo} onClick={() => onOpenConversation(c.id)}>
                <PnxChat fontSize={16} />
                <span className={styles.convoTitle}>{c.title}</span>
                <Caption1 className={styles.meta}>{ago(c.updated_at)}</Caption1>
              </button>
            ))
          )}
        </div>
      )}
    </Page>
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
            <DialogContent>Its conversations move back to the sidebar. Nothing in them is deleted.</DialogContent>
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
                    setError(errorText(e, 'Could not delete that project.'));
                  }
                }}
              >
                Delete
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </>
  );
}
