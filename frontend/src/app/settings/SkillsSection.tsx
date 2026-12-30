/* Skills, on the Tools page: what Primnox has, what you added, and finding
 * more in known collections, or behind a GitHub link. Adding always shows the whole
 * text first, its scripts' too: once added, Primnox follows it. */
import { useEffect, useState } from 'react';
import {
  Badge,
  Body1,
  Button,
  Caption1,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  SearchBox,
  Text,
  makeStyles,
  mergeClasses,
  tokens,
} from '@fluentui/react-components';
import { Dialog } from '../Dialog';
import { GooSpinner } from '@primnox/ui';
import { api, errorText, type DownloadedSkill, type FoundSkills } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { useSettingsStyles } from './shared';
import { failed } from '../../lib/notice';
import { isComposing } from '../../lib/keys';

const edge = '1px solid var(--pnx-edge, rgba(255,255,255,.07))';

const useStyles = makeStyles({
  wrap: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalS, marginTop: tokens.spacingVerticalL },
  head: { fontSize: tokens.fontSizeBase300, color: tokens.colorNeutralForeground2 },
  list: {
    display: 'flex',
    flexDirection: 'column',
    borderRadius: tokens.borderRadiusXLarge,
    border: edge,
    backgroundColor: tokens.colorNeutralBackground2,
    overflow: 'hidden',
  },
  row: {
    display: 'flex',
    alignItems: 'center',
    gap: tokens.spacingHorizontalM,
    padding: `${tokens.spacingVerticalM} ${tokens.spacingHorizontalL}`,
    ':not(:first-child)': { borderTop: edge },
  },
  main: { flex: 1, minWidth: 0, display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXXS },
  line: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS, flexWrap: 'wrap', minWidth: 0 },
  about: {
    color: tokens.colorNeutralForeground3,
    display: '-webkit-box',
    WebkitLineClamp: 2,
    WebkitBoxOrient: 'vertical',
    overflow: 'hidden',
  },
  own: { display: 'flex', flexWrap: 'wrap', gap: tokens.spacingHorizontalXS },
  find: { display: 'flex', gap: tokens.spacingHorizontalS, alignItems: 'center' },
  text: {
    margin: `${tokens.spacingVerticalS} 0 0`,
    maxHeight: '46vh',
    overflow: 'auto',
    padding: tokens.spacingHorizontalM,
    borderRadius: tokens.borderRadiusMedium,
    border: edge,
    backgroundColor: tokens.colorNeutralBackground2,
    fontFamily: tokens.fontFamilyMonospace,
    fontSize: tokens.fontSizeBase200,
    lineHeight: tokens.lineHeightBase300,
    whiteSpace: 'pre-wrap',
    overflowWrap: 'anywhere',
  },
});

type Preview = { name: string; description: string; body: string; source: string; url: string; files: string[]; scripts?: { name: string; text: string }[] };

export function SkillsSection({ findOnly = false, onAdded }: { /** On the Skills page, which lists them itself: just the finding. */ findOnly?: boolean; onAdded?: () => void } = {}) {
  const s = useSettingsStyles();
  const st = useStyles();
  const [own, setOwn] = useState<{ name: string; description: string }[] | null>(null);
  const [mine, setMine] = useState<DownloadedSkill[]>([]);
  const [collections, setCollections] = useState<string[]>([]);
  const [query, setQuery] = useState('');
  const [found, setFound] = useState<FoundSkills | null>(null);
  const [searching, setSearching] = useState(false);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);
  const [unread, setUnread] = useState<string | null>(null);

  const load = () =>
    api
      .skills()
      .then((r) => {
        setOwn(r.skills);
        setMine(r.downloaded);
        setCollections(r.collections);
        setUnread(null);
      })
      .catch((e) => setUnread(errorText(e)));
  useEffect(() => {
    void load();
  }, []);

  const search = async () => {
    if (!query.trim()) return;
    setSearching(true);
    setError(null);
    setAdded(null);
    try {
      setFound(await api.searchSkills(query.trim()));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSearching(false);
    }
  };

  const open = async (url: string) => {
    setError(null);
    try {
      setPreview(await api.previewSkill(url));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  const add = async () => {
    if (!preview) return;
    setBusy(true);
    try {
      const done = await api.installSkill(preview.url);
      setPreview(null);
      setFound(null);
      setAdded(done.name);
      await load();
      onAdded?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (name: string) => {
    await api.removeSkill(name).catch(failed(`Could not remove the skill “${name}”.`));
    await load();
  };

  const scripts = preview?.scripts ?? [];
  const others = (preview?.files.length ?? 0) - scripts.length;

  return (
    <section className={st.wrap} aria-label="Skills">
      <Text weight="semibold" className={st.head}>
        {findOnly ? 'Find more' : 'Skills'}
      </Text>
      <Caption1 className={s.lead}>
        {findOnly ? 'Skills other people wrote.' : 'Instructions Primnox reads when a task needs them. Make your own in Library › Skills.'} When none fits, it can look in{' '}
        {collections.length ? collections.join(', ') : 'known collections'} and asks before adding one. You can also
        paste a link to a skill on GitHub. Adding runs nothing.
      </Caption1>
      {!findOnly && unread && <CouldntLoad what="your skills" error={unread} retry={() => void load()} />}
      {findOnly || (unread && own === null) ? null : own === null ? (
        <GooSpinner size="small" />
      ) : (
        <div className={st.own} aria-label="Primnox's skills">
          {own.map((k) => (
            <Badge key={k.name} appearance="outline" color="informative" size="medium" title={k.description}>
              {k.name}
            </Badge>
          ))}
        </div>
      )}

      {!findOnly && mine.length > 0 && (
        <div className={st.list} aria-label="Skills you added">
          {mine.map((k) => (
            <div key={k.name} className={st.row}>
              <div className={st.main}>
                <div className={st.line}>
                  <Text weight="semibold">{k.name}</Text>
                  <Badge appearance="tint" size="small" color="informative">
                    Downloaded
                  </Badge>
                </div>
                <Caption1 className={st.about}>{k.description}</Caption1>
                <Caption1 className={mergeClasses(s.mono, s.sub)}>{k.source.replace(/^https:\/\/raw\.githubusercontent\.com\/([^/]+\/[^/]+)\/.*$/, '$1')}</Caption1>
              </div>
              <Button size="small" appearance="subtle" onClick={() => void remove(k.name)} aria-label={`Remove ${k.name}`}>
                Remove
              </Button>
            </div>
          ))}
        </div>
      )}

      <div className={st.find}>
        <SearchBox
          placeholder="What for, or a GitHub link"
          aria-label="Find a skill"
          value={query}
          onChange={(_, d) => setQuery(d.value)}
          onKeyDown={(e) => e.key === 'Enter' && !isComposing(e) && void search()}
        />
        <Button appearance="secondary" disabled={!query.trim() || searching} onClick={() => void search()}>
          {searching ? 'Looking…' : 'Find'}
        </Button>
      </div>
      {error && <Caption1 className={s.bad}>{error}</Caption1>}
      {added && <Caption1 className={s.ok}>Added {added}. Primnox will use it when a task needs it.</Caption1>}
      {found && (
        <>
          {(found.here ?? []).length > 0 && (
            <Caption1 className={s.sub}>Already in Primnox: {found.here!.map((k) => `${k.name} (by ${k.by})`).join(', ')}.</Caption1>
          )}
          {found.results.length > 0 ? (
            <div className={st.list} aria-label="Skills found">
              {found.results.map((k) => (
                <div key={k.url} className={st.row}>
                  <div className={st.main}>
                    <Text weight="semibold">{k.name}</Text>
                    <Caption1 className={st.about}>{k.description}</Caption1>
                    <Caption1 className={mergeClasses(s.mono, s.sub)}>{k.source}</Caption1>
                  </div>
                  <Button size="small" appearance="secondary" onClick={() => void open(k.url)}>
                    Look at it
                  </Button>
                </div>
              ))}
            </div>
          ) : (
            <Caption1 className={s.sub}>
              {found.errors.length
                ? found.link
                  ? `${found.link} couldn’t be opened. Check the link, and that the repository is public.`
                  : 'The collections couldn’t be reached. Check your connection and try again.'
                : found.link
                  ? `No skill to add in ${found.link}.`
                  : (found.here ?? []).length
                    ? 'Nothing more to add for that.'
                    : 'Nothing fits that.'}
            </Caption1>
          )}
          {found.skipped > 0 && (
            <Caption1 className={s.sub}>
              Can’t work here: {(found.refused ?? []).map((r) => `${r.name} (needs ${r.why.join(' and ')})`).join(', ')}
              {found.skipped > (found.refused ?? []).length ? ' and others' : ''}.
            </Caption1>
          )}
        </>
      )}

      <Dialog open={!!preview} onOpenChange={(_, d) => !d.open && setPreview(null)}>
        <DialogSurface style={{ maxWidth: 680 }}>
          <DialogBody>
            <DialogTitle>Add “{preview?.name}”?</DialogTitle>
            <DialogContent>
              <Body1 className={s.sub}>
                From {preview?.source} on GitHub. Primnox will follow these instructions when a task needs them. Read them
                first: a skill can tell it to do anything.
                {others ? ` ${others} more ${others === 1 ? 'file comes' : 'files come'} with it.` : ''}
                {scripts.length
                  ? ` It brings ${scripts.length} ${scripts.length === 1 ? 'script' : 'scripts'}, shown below. In a Code session Primnox asks each time before it runs one.`
                  : ''}
              </Body1>
              <pre className={st.text} aria-label={`The text of ${preview?.name}`}>
                {[preview?.body, ...scripts.map((k) => `──── ${k.name} ────\n${k.text}`)].join('\n\n')}
              </pre>
            </DialogContent>
            <DialogActions>
              <Button appearance="secondary" onClick={() => setPreview(null)}>
                Cancel
              </Button>
              <Button appearance="primary" disabled={busy} onClick={() => void add()}>
                {busy ? 'Adding…' : 'Add skill'}
              </Button>
            </DialogActions>
          </DialogBody>
        </DialogSurface>
      </Dialog>
    </section>
  );
}
