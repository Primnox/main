import { useEffect, useState } from 'react';
import {
  Body1,
  Button,
  Caption1,
  Dialog,
  Menu,
  MenuButton,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  MessageBar,
  MessageBarBody,
  Spinner,
  Subtitle2,
  Tab,
  TabList,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { ArrowDownloadRegular, HistoryRegular } from '@fluentui/react-icons';
import { API, api, type AssetVersions } from '../lib/crs';

export interface PreviewTarget {
  id: string;
  name: string;
}

const useStyles = makeStyles({
  surface: { width: 'min(960px, 92vw)', maxWidth: 'none' },
  body: { height: '72vh', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  content: { flex: 1, minHeight: 0, overflow: 'auto' },
  frame: { width: '100%', height: '100%', border: 0, backgroundColor: '#fff', borderRadius: tokens.borderRadiusMedium },
  image: { display: 'block', maxWidth: '100%', maxHeight: '100%', margin: '0 auto', objectFit: 'contain' },
  pre: {
    margin: 0,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
  },
  note: { color: tokens.colorNeutralForeground3 },
  article: { maxWidth: '680px', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS },
  bullet: { paddingLeft: tokens.spacingHorizontalL },
  slide: {
    padding: tokens.spacingHorizontalM,
    marginBottom: tokens.spacingVerticalM,
    borderRadius: tokens.borderRadiusLarge,
    border: `${tokens.strokeWidthThin} solid ${tokens.colorNeutralStroke2}`,
    backgroundColor: tokens.colorNeutralBackground2,
    display: 'flex',
    flexDirection: 'column',
    gap: tokens.spacingVerticalXS,
  },
  slideImage: { maxWidth: '240px', borderRadius: tokens.borderRadiusMedium },
  center: { display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', gap: tokens.spacingHorizontalS },
});

type Sheet = { name: string; header: string[]; rows: string[][]; total_rows: number; truncated: boolean };

function SheetView({ sheet }: { sheet: Sheet }) {
  const styles = useStyles();
  return (
    <>
      <Table size="small">
        {sheet.header?.length > 0 && (
          <TableHeader>
            <TableRow>
              {sheet.header.map((h, i) => (
                <TableHeaderCell key={i}>{h}</TableHeaderCell>
              ))}
            </TableRow>
          </TableHeader>
        )}
        <TableBody>
          {sheet.rows.map((row, r) => (
            <TableRow key={r}>
              {row.map((cell, c) => (
                <TableCell key={c}>{cell}</TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {sheet.truncated && (
        <Caption1 className={styles.note}>
          Showing {sheet.rows.length} of {sheet.total_rows} rows.
        </Caption1>
      )}
    </>
  );
}

/* Opening a file without leaving the app.
 *
 * The backend's preview layer already parses every format Primnox produces —
 * Word, Excel and PowerPoint by the same libraries that wrote them — and says
 * which kind of preview it built. This renders each kind with Fluent
 * components. PDFs and images go straight to the webview, which already knows
 * them, through the `inline` download URL: the plain one is served as an
 * attachment, which a frame saves to disk instead of showing.
 *
 * Read-only by construction: nothing here writes, and there is no endpoint
 * behind it that could.
 */
export function FilePreviewDialog({ target, onClose }: { target: PreviewTarget | null; onClose: () => void }) {
  const styles = useStyles();
  const [preview, setPreview] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  const [sheet, setSheet] = useState(0);
  const [versions, setVersions] = useState<AssetVersions | null>(null);
  const [versionNote, setVersionNote] = useState<string | null>(null);

  useEffect(() => {
    if (!target) return;
    let live = true;
    setPreview(null);
    setError(null);
    setSheet(0);
    setVersions(null);
    setVersionNote(null);
    api
      .preview(target.id)
      .then((p) => live && setPreview(p))
      .catch((e: Error) => live && setError(e.message));
    // Empty for anything never regenerated, which is most files.
    api
      .assetVersions(target.id)
      .then((v) => live && setVersions(v))
      .catch(() => live && setVersions(null));
    return () => {
      live = false;
    };
  }, [target?.id]);

  if (!target) return null;
  const inlineSrc = api.assetUrl(target.id, true);

  let content: React.ReactNode;
  if (error) {
    content = (
      <MessageBar intent="error" layout="multiline">
        <MessageBarBody>Could not load a preview: {error}</MessageBarBody>
      </MessageBar>
    );
  } else if (!preview) {
    content = (
      <div className={styles.center}>
        <Spinner size="tiny" />
        <Caption1>Reading…</Caption1>
      </div>
    );
  } else if (preview.kind === 'pdf') {
    content = <iframe src={inlineSrc} title={target.name} className={styles.frame} />;
  } else if (preview.kind === 'image') {
    content = <img src={inlineSrc} alt={target.name} className={styles.image} />;
  } else if (preview.kind === 'video') {
    content = <video src={inlineSrc} controls className={styles.image} aria-label={target.name} />;
  } else if (preview.kind === 'text' || preview.kind === 'web') {
    content = (
      <pre className={styles.pre}>
        {preview.text}
        {preview.truncated ? '\n\n… truncated' : ''}
      </pre>
    );
  } else if (preview.kind === 'sheets' && preview.sheets?.length) {
    const sheets: Sheet[] = preview.sheets;
    content = (
      <>
        {sheets.length > 1 && (
          <TabList size="small" selectedValue={sheet} onTabSelect={(_, d) => setSheet(d.value as number)}>
            {sheets.map((s, i) => (
              <Tab key={`${s.name}-${i}`} value={i}>
                {s.name}
              </Tab>
            ))}
          </TabList>
        )}
        <SheetView sheet={sheets[Math.min(sheet, sheets.length - 1)]} />
      </>
    );
  } else if (preview.kind === 'document') {
    content = (
      <article className={styles.article}>
        {preview.blocks.length === 0 && <Body1 className={styles.note}>This document has no text in it.</Body1>}
        {preview.blocks.map((b: any, i: number) =>
          b.type === 'heading' ? (
            <Subtitle2 key={i}>{b.text}</Subtitle2>
          ) : b.type === 'bullet' ? (
            <Body1 key={i} className={styles.bullet}>
              • {b.text}
            </Body1>
          ) : b.type === 'table' ? (
            <SheetView
              key={i}
              sheet={{ name: '', header: b.rows[0] ?? [], rows: b.rows.slice(1), total_rows: b.rows.length - 1, truncated: false }}
            />
          ) : (
            <Body1 key={i}>{b.text}</Body1>
          ),
        )}
      </article>
    );
  } else if (preview.kind === 'slides') {
    /* The deck's positioned layout needs the old CRT stylesheet; this reads
       the same slides as an outline — each slide's text in order, its
       pictures beside it — which is what someone checking a generated deck
       is actually reading for. */
    content =
      preview.slides.length === 0 ? (
        <Body1 className={styles.note}>This deck has no slides.</Body1>
      ) : (
        preview.slides.map((slide: any) => (
          <section key={slide.index} className={styles.slide}>
            <Caption1 className={styles.note}>Slide {slide.index}</Caption1>
            {slide.shapes
              .filter((s: any) => s.type !== 'image' && s.text)
              .map((s: any, i: number) =>
                s.title ? <Subtitle2 key={i}>{s.text}</Subtitle2> : <Body1 key={i}>{s.text}</Body1>,
              )}
            {slide.shapes
              .filter((s: any) => s.type === 'image' && s.ref)
              .map((s: any, i: number) => (
                <img
                  key={`img-${i}`}
                  src={`${API}/assets/${target.id}/slide-image/${s.ref}`}
                  alt={s.alt || ''}
                  className={styles.slideImage}
                />
              ))}
          </section>
        ))
      );
  } else {
    content = (
      <div className={styles.center}>
        <Body1>
          {preview.kind === 'missing'
            ? 'The stored file is gone.'
            : preview.kind === 'unreadable'
              ? `This file could not be read${preview.error ? `: ${preview.error}` : '.'}`
              : 'No built-in viewer for this format. Download it to open it elsewhere.'}
        </Body1>
      </div>
    );
  }

  return (
    <Dialog open onOpenChange={(_, d) => !d.open && onClose()}>
      <DialogSurface className={styles.surface}>
        <DialogBody className={styles.body}>
          <DialogTitle>{target.name}</DialogTitle>
          <DialogContent className={styles.content}>{content}</DialogContent>
          <DialogActions>
            {versionNote && <Caption1>{versionNote}</Caption1>}
            {versions && versions.versions.length > 1 && (
              <Menu>
                <MenuTrigger disableButtonEnhancement>
                  <MenuButton icon={<HistoryRegular />}>Versions ({versions.versions.length})</MenuButton>
                </MenuTrigger>
                <MenuPopover>
                  <MenuList>
                    {versions.versions.map((v) => (
                      <MenuItem
                        key={v.version}
                        /* Restore is only offered when the old bytes are kept;
                           under "history" retention the record survives but
                           the file may not. */
                        disabled={versions.retention !== 'keep' || v.asset_id === versions.head}
                        onClick={async () => {
                          try {
                            await api.revertAsset(target.id, v.version);
                            setVersionNote(`Restored v${v.version} as a new version.`);
                            setVersions(await api.assetVersions(target.id));
                            setPreview(null);
                            setPreview(await api.preview(target.id));
                          } catch (e) {
                            setVersionNote(e instanceof Error ? e.message : 'Could not restore that version.');
                          }
                        }}
                      >
                        v{v.version}
                        {v.summary ? ` · ${v.summary}` : ''}
                        {v.asset_id === versions.head ? ' (current)' : ''}
                      </MenuItem>
                    ))}
                  </MenuList>
                </MenuPopover>
              </Menu>
            )}
            <Button
              appearance="primary"
              icon={<ArrowDownloadRegular />}
              as="a"
              href={api.assetUrl(target.id)}
              download={target.name}
            >
              Download
            </Button>
            <Button appearance="secondary" onClick={onClose}>
              Close
            </Button>
          </DialogActions>
        </DialogBody>
      </DialogSurface>
    </Dialog>
  );
}
