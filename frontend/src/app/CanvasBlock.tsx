import { useEffect, useState } from 'react';
import {
  Body1Strong,
  Button,
  Caption1,
  Menu,
  MenuButton,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  MessageBar,
  MessageBarBody,
  Tooltip,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { GooSpinner, PnxChevronRight, PnxDownload, PnxOpen, PnxRefreshBack } from '@primnox/ui';
import { PnxDocument } from '@primnox/ui';
import { api } from '../lib/crs';
import { CompareVersionsDialog } from './CompareVersionsDialog';
import { MarkdownMessage } from './MarkdownMessage';
import { stamp } from './stamp';

interface Workspace {
  id: string;
  title: string;
  kind: string;
  current_version: number;
  version: number;
  files: Record<string, string>;
  versions: { version: number; summary: string | null; created_at: number }[];
}

const PROSE_EXT = /\.(md|markdown|txt|rst)$/i;
const PROSE_KINDS = new Set(['markdown', 'doc', 'text']);

/* Prose renders as prose and code renders as code. Guessing from the kind
 * alone mislabels a .py in a workspace whose kind is "doc", so the filename
 * wins when it has an extension to go on. */
function isProse(path: string | undefined, kind: string | undefined): boolean {
  if (path && /\.[a-z0-9]+$/i.test(path)) return PROSE_EXT.test(path);
  return PROSE_KINDS.has((kind ?? '').toLowerCase());
}

const useStyles = makeStyles({
  root: {
    marginTop: tokens.spacingVerticalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    overflow: 'hidden',
  },
  bar: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  behind: { display: 'flex', width: 'fit-content', maxWidth: '100%', marginTop: tokens.spacingVerticalXS, marginLeft: '-6px', paddingLeft: tokens.spacingHorizontalXS, color: tokens.colorNeutralForeground3, fontWeight: tokens.fontWeightRegular },
  title: { flex: 1, minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  meta: { color: tokens.colorNeutralForeground3 },
  body: { padding: tokens.spacingHorizontalM, maxHeight: '420px', overflowY: 'auto' },
  rootFill: { marginTop: 0, height: '100%', display: 'flex', flexDirection: 'column' },
  bodyFill: { maxHeight: 'none', flex: 1, minHeight: 0 },
  pre: {
    margin: 0,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    whiteSpace: 'pre-wrap',
  },
  loading: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, padding: tokens.spacingHorizontalM },
});

/* The text is already here, so the file is made in the browser — the reply
   said "you can download it" and nothing on screen could. */
export function downloadDocument(ws: { title: string; files?: Record<string, string> }) {
  const path = Object.keys(ws.files ?? {})[0] as string | undefined;
  const name = path ?? `${ws.title.replace(/[\\/:*?"<>|]+/g, ' ').trim() || 'document'}.md`;
  const url = URL.createObjectURL(new Blob([path ? ws.files![path] : ''], { type: 'text/plain;charset=utf-8' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  stamp('Exported', `${name} exported.`);
}

/* A document the model authored, rendered in the turn that produced it.
 *
 * Everything behind this already existed — versions, revert and diff on the
 * backend, workspace() and revert() in lib/crs.ts, and reduce() filling
 * turn.workspaces from workspace.created/updated. What was missing was any
 * surface: the rewritten chat rendered none of it, so authoring a document
 * produced nothing visible at all.
 *
 * Restoring is a FORWARD move, as the API documents — reverting to v1 writes a
 * new v3 carrying v1's content, so the version you left is still on the list
 * and nothing is destroyed by looking.
 */
/* `fill` is the Notes screen: the document is the whole page there, so it
   takes the height it is given instead of capping itself like an inline
   block in a transcript. */
export function CanvasBlock({
  id,
  title,
  version,
  fill = false,
  pinned = false,
  behind,
  onOpen,
}: {
  id: string;
  title: string;
  version: number;
  fill?: boolean;
  /* In a transcript the card shows the version ITS turn produced. It always
     loaded the latest, so after a revision the first turn's card showed the
     second draft beneath the words describing the first. */
  pinned?: boolean;
  /** The file this script made: the file is the answer, so the script waits behind one line. */
  behind?: string;
  /** Open the document where it can be read in full (Notes). */
  onOpen?: () => void;
}) {
  const styles = useStyles();
  const [ws, setWs] = useState<Workspace | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [comparing, setComparing] = useState<number | null>(null);
  const [shownScript, setShownScript] = useState(false);
  const folded = !!behind && !shownScript;

  const load = (v?: number) => {
    setError(null);
    api
      .workspace(id, v)
      .then(setWs)
      .catch(() => setError('Could not open this document.'));
  };

  useEffect(() => {
    if (folded) return;
    load(pinned ? version : undefined);
    // Reload when the turn reports a new version, so an update to a document
    // already on screen is not left showing the superseded text.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, version, folded]);

  /* Throws so the comparison dialog can keep itself open and say why. */
  const revert = async (to: number) => {
    setBusy(true);
    setError(null);
    try {
      await api.revert(id, to);
      load();
    } finally {
      setBusy(false);
    }
  };

  const path = ws ? Object.keys(ws.files ?? {})[0] : undefined;
  const content = ws && path ? ws.files[path] : '';
  const versions = ws?.versions ?? [];
  const latest = ws?.current_version ?? version;
  const shown = ws?.version ?? version;

  if (folded) {
    return (
      <Button className={styles.behind} appearance="subtle" size="small" icon={<PnxChevronRight />} aria-expanded={false} onClick={() => setShownScript(true)}>
        How {behind} was made
      </Button>
    );
  }

  return (
    <div className={mergeClasses(styles.root, fill && styles.rootFill)}>
      <div className={styles.bar}>
        <PnxDocument />
        <Body1Strong className={styles.title}>{ws?.title ?? title}</Body1Strong>
        <Caption1 className={styles.meta}>
          {path ?? ws?.kind ?? ''} · v{shown}
          {pinned && latest > shown ? ` · latest is v${latest}` : ''}
        </Caption1>
        {ws && (
          <Tooltip content="Download" relationship="label">
            <Button appearance="subtle" size="small" icon={<PnxDownload />} onClick={() => downloadDocument(ws)} aria-label={`Download ${ws.title}`} />
          </Tooltip>
        )}
        {onOpen && (
          <Button appearance="subtle" size="small" icon={<PnxOpen />} onClick={onOpen}>
            Open
          </Button>
        )}
        {behind && (
          <Button appearance="subtle" size="small" onClick={() => setShownScript(false)}>
            Hide
          </Button>
        )}
        {!pinned && versions.length > 1 && (
          <Menu>
            <MenuTrigger disableButtonEnhancement>
              <MenuButton appearance="subtle" size="small" icon={<PnxRefreshBack />} disabled={busy}>
                History
              </MenuButton>
            </MenuTrigger>
            <MenuPopover>
              <MenuList>
                {versions.map((v) => (
                  <MenuItem key={v.version} disabled={v.version === (ws?.current_version ?? version)} onClick={() => setComparing(v.version)}>
                    v{v.version}
                    {v.summary ? ` · ${v.summary}` : ''}
                  </MenuItem>
                ))}
              </MenuList>
            </MenuPopover>
          </Menu>
        )}
      </div>

      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      {!ws && !error ? (
        <div className={styles.loading}>
          <GooSpinner size="tiny" />
          <Caption1>Opening…</Caption1>
        </div>
      ) : (
        ws && (
          <div className={mergeClasses(styles.body, fill && styles.bodyFill)}>
            {isProse(path, ws.kind) ? (
              <MarkdownMessage text={content} />
            ) : (
              <pre className={styles.pre}>
                <code>{content}</code>
              </pre>
            )}
          </div>
        )
      )}
      <CompareVersionsDialog
        workspaceId={id}
        current={ws?.current_version ?? version}
        target={comparing}
        onClose={() => setComparing(null)}
        onRestore={revert}
      />
    </div>
  );
}
