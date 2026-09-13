import { useEffect, useRef, useState } from 'react';
import { Button, Text, Title2, Title3, Toolbar, ToolbarButton, ToolbarDivider, makeStyles, tokens } from '@fluentui/react-components';
import {
  AddRegular,
  TextBoldRegular,
  TextBulletListRegular,
  TextItalicRegular,
  TextNumberListLtrRegular,
  TextStrikethroughRegular,
  TextUnderlineRegular,
} from '@fluentui/react-icons';
import { PinFilled } from '@fluentui/react-icons';
import { MOCK_NOTES } from '../mock-data';

const useStyles = makeStyles({
  root: { display: 'flex', height: '100%' },
  list: {
    width: '300px',
    flex: 'none',
    borderRight: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke1}`,
    display: 'flex',
    flexDirection: 'column',
    overflowY: 'auto',
  },
  listHeader: { display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: tokens.spacingHorizontalM },
  row: {
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXXS,
    padding: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalM}`,
    textAlign: 'left',
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  rowActive: { backgroundColor: tokens.colorNeutralBackground1 },
  preview: {
    color: tokens.colorNeutralForeground3,
    fontSize: tokens.fontSizeBase200,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
  pane: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column' },
  paneHeader: { padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalXXL} 0` },
  toolbar: {
    margin: `${tokens.spacingVerticalS} ${tokens.spacingHorizontalXXL} 0`,
    borderBottom: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
  },
  editor: {
    flex: 1,
    minHeight: 0,
    overflowY: 'auto',
    padding: `${tokens.spacingVerticalL} ${tokens.spacingHorizontalXXL}`,
    lineHeight: tokens.lineHeightBase300,
    color: tokens.colorNeutralForeground2,
    outline: 'none',
    ':focus-visible': { outline: 'none' },
  },
});

/* A real editable surface, not a preview pane: the toolbar drives
 * document.execCommand against a contentEditable, so bold/italic/lists
 * actually format text. Edits live in component state keyed by note id —
 * there is no notes endpoint in lib/crs.ts to persist them to, so they
 * survive navigation within the session and no further, same honest
 * boundary as the rest of the mock-backed screens.
 */
export function NotesView() {
  const styles = useStyles();
  const [activeId, setActiveId] = useState(MOCK_NOTES[0].id);
  const [bodies, setBodies] = useState<Record<string, string>>(() =>
    Object.fromEntries(MOCK_NOTES.map((n) => [n.id, n.preview.replace(/\n/g, '<br />')])),
  );
  const editorRef = useRef<HTMLDivElement>(null);
  const active = MOCK_NOTES.find((n) => n.id === activeId) ?? MOCK_NOTES[0];

  // Only re-seed the editor's DOM when switching notes — writing innerHTML on
  // every keystroke would reset the caret to the start of the document.
  useEffect(() => {
    if (editorRef.current) editorRef.current.innerHTML = bodies[activeId] ?? '';
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeId]);

  const format = (command: string) => {
    editorRef.current?.focus();
    document.execCommand(command);
    if (editorRef.current) {
      setBodies((b) => ({ ...b, [activeId]: editorRef.current?.innerHTML ?? '' }));
    }
  };

  return (
    <div className={styles.root}>
      <div className={styles.list}>
        <div className={styles.listHeader}>
          <Title2>Notes</Title2>
          <Button appearance="primary" icon={<AddRegular />} size="small">
            New note
          </Button>
        </div>
        {MOCK_NOTES.map((n) => (
          <button
            key={n.id}
            type="button"
            className={`${styles.row} ${n.id === activeId ? styles.rowActive : ''}`}
            onClick={() => setActiveId(n.id)}
          >
            <Text weight="semibold">
              {n.pinned && <PinFilled fontSize={10} />} {n.title}
            </Text>
            <span className={styles.preview}>{n.preview}</span>
            <Text size={100} style={{ color: tokens.colorNeutralForeground3 }}>
              {n.updatedAt}
            </Text>
          </button>
        ))}
      </div>

      <div className={styles.pane}>
        <div className={styles.paneHeader}>
          <Title3>{active.title}</Title3>
        </div>
        <Toolbar size="small" className={styles.toolbar}>
          <ToolbarButton icon={<TextBoldRegular />} aria-label="Bold" onClick={() => format('bold')} />
          <ToolbarButton icon={<TextItalicRegular />} aria-label="Italic" onClick={() => format('italic')} />
          <ToolbarButton icon={<TextUnderlineRegular />} aria-label="Underline" onClick={() => format('underline')} />
          <ToolbarButton icon={<TextStrikethroughRegular />} aria-label="Strikethrough" onClick={() => format('strikeThrough')} />
          <ToolbarDivider />
          <ToolbarButton icon={<TextBulletListRegular />} aria-label="Bulleted list" onClick={() => format('insertUnorderedList')} />
          <ToolbarButton icon={<TextNumberListLtrRegular />} aria-label="Numbered list" onClick={() => format('insertOrderedList')} />
        </Toolbar>
        <div
          ref={editorRef}
          className={styles.editor}
          contentEditable
          suppressContentEditableWarning
          role="textbox"
          aria-multiline="true"
          aria-label={`${active.title} body`}
          onInput={(e) => setBodies((b) => ({ ...b, [activeId]: e.currentTarget.innerHTML }))}
        />
      </div>
    </div>
  );
}
