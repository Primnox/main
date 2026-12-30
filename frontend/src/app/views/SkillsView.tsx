/* Library › Skills. You say what Primnox should be good at and it writes the skill; nothing is kept
 * until you have read it and pressed Save (backend skills/maker.py). Below: every skill there is, as
 * tiles, each with something to try. */
import { useCallback, useEffect, useRef, useState } from 'react';
import { Button, Caption1, DialogActions, DialogBody, DialogContent, DialogSurface, DialogTitle, Input, MessageBar, MessageBarBody, SearchBox, Subtitle1, Switch, Textarea } from '@fluentui/react-components';
import { GooSpinner, PnxArrowUp, PnxDismiss, PnxEdit, SkeletonRows } from '@primnox/ui';
import { api, errorText, type Skill, type SkillDetail, type SkillDraft } from '../../lib/crs';
import { CouldntLoad } from '../CouldntLoad';
import { Dialog } from '../Dialog';
import { COLOURS, INK } from '../desk/colours';
import { DeskArt } from '../desk/DeskArt';
import { seedOf, TileSkin } from '../liquid/Skin';
import { MarkdownMessage } from '../MarkdownMessage';
import { Page, PageHeader } from '../PageChrome';
import { SkillsSection } from '../settings/SkillsSection';
import { isComposing } from '../../lib/keys';

const IDEAS = ['Write my captions the way I talk', 'Mark my answers like a strict teacher', 'Turn my rambling into a to-do list', 'Reply to customers politely in Kannada'];
const TEAL = COLOURS[0];
const PERI = COLOURS[1];

type Open = { draft: SkillDraft; name?: string };

/** Words as chips you can take off, and a place to type another. */
function Words({ value, onChange }: { value: string[]; onChange: (next: string[]) => void }) {
  const [next, setNext] = useState('');
  const add = () => {
    const w = next.trim().toLowerCase().replace(/,/g, ' ');
    if (w && !value.includes(w)) onChange([...value, w]);
    setNext('');
  };
  return (
    <div className="pnx-words">
      {value.map((w) => (
        <button key={w} type="button" className="pnx-trigger-word" onClick={() => onChange(value.filter((x) => x !== w))} aria-label={`Remove “${w}”`}>
          {w}
          <PnxDismiss fontSize={12} />
        </button>
      ))}
      <input
        value={next}
        placeholder="Add words…"
        aria-label="Add words that bring it in"
        onChange={(e) => setNext(e.target.value)}
        onBlur={add}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !isComposing(e) || e.key === ',') {
            e.preventDefault();
            add();
          }
        }}
      />
    </div>
  );
}

/** The ones other people wrote, which came along: over a hundred, so lines by author and not tiles, and closed until you look for one. */
function ByOthers({ list, onOpen }: { list: Skill[]; onOpen: (name: string) => void }) {
  const [find, setFind] = useState('');
  if (list.length === 0) return null;
  const words = find.toLowerCase().split(/\s+/).filter(Boolean);
  const fits = list.filter((s) => words.every((w) => `${s.name} ${s.title} ${s.by} ${s.description}`.toLowerCase().includes(w)));
  return (
    <section aria-label="By other people" className="pnx-skill-group">
      <Subtitle1 as="h2" block>By other people</Subtitle1>
      <p className="pnx-others-about">{list.length} skills, as their authors wrote them. They are ready: say “use the … skill”, or let Primnox find one that fits.</p>
      <SearchBox value={find} placeholder="Find one: security, tests, plans…" aria-label="Find a skill by other people" onChange={(_, d) => setFind(d.value)} />
      {fits.length === 0 && <p className="pnx-others-about" role="status">None of them fits that.</p>}
      {[...new Set(fits.map((s) => s.by ?? ''))].map((by) => {
        const theirs = fits.filter((s) => (s.by ?? '') === by);
        return (
          <details key={by} className="pnx-others" open={words.length > 0 || undefined}>
            <summary>{by} <span>{theirs.length}</span></summary>
            <ul>
              {theirs.map((s) => (
                <li key={s.name}>
                  <button type="button" data-off={!s.on || undefined} onClick={() => onOpen(s.name)}>
                    <b>{s.title}</b>
                    <span>{s.on ? s.description : 'Off'}</span>
                  </button>
                </li>
              ))}
            </ul>
          </details>
        );
      })}
    </section>
  );
}

export function SkillsView({ onTry }: { /** Puts a message in a new chat's box, unsent. */ onTry: (text: string) => void }) {
  const [skills, setSkills] = useState<Skill[] | null>(null);
  const [ask, setAsk] = useState('');
  const [open, setOpen] = useState<Open | null>(null);
  const [change, setChange] = useState('');
  const [busy, setBusy] = useState<'design' | 'save' | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [unread, setUnread] = useState<string | null>(null);
  const [look, setLook] = useState<SkillDetail | null>(null);
  const [removing, setRemoving] = useState(false);
  const top = useRef<HTMLDivElement>(null);
  // A draft that comes back after you left it, or asked for another, is dropped.
  const turn = useRef(0);

  const load = useCallback(async () => {
    try {
      setSkills((await api.skills()).all ?? []);
      setUnread(null);
    } catch (e) {
      setSkills((s) => s ?? []);
      setUnread(errorText(e));
    }
  }, []);
  useEffect(() => {
    void load();
    return () => {
      turn.current += 1;
    };
  }, [load]);

  const design = async (text: string, current?: SkillDraft) => {
    if (!text.trim() || busy) return;
    const mine = (turn.current += 1);
    setBusy('design');
    setError(null);
    try {
      const draft = await api.designSkill(text.trim(), current);
      if (mine !== turn.current) return;
      setOpen((o) => ({ draft, name: current ? o?.name : undefined }));
      setChange('');
    } catch (e) {
      if (mine === turn.current) setError(errorText(e, 'The skill could not be written. Try again.'));
    } finally {
      if (mine === turn.current) setBusy(null);
    }
  };

  const stop = () => {
    turn.current += 1;
    setBusy(null);
  };

  const save = async () => {
    if (!open) return;
    setBusy('save');
    setError(null);
    try {
      await api.saveSkill(open.draft, open.name);
      setOpen(null);
      setAsk('');
      await load();
    } catch (e) {
      setError(errorText(e, 'The skill could not be saved.'));
    } finally {
      setBusy(null);
    }
  };

  const show = async (name: string) => {
    setRemoving(false);
    try {
      setLook(await api.skill(name));
    } catch (e) {
      setError(errorText(e, 'That skill could not be opened.'));
    }
  };

  const turnTo = async (skill: Skill, on: boolean) => {
    const set = (v: boolean) => {
      setSkills((all) => (all ?? []).map((s) => (s.name === skill.name ? { ...s, on: v } : s)));
      setLook((l) => (l?.name === skill.name ? { ...l, on: v } : l));
    };
    set(on);
    try {
      await api.switchSkill(skill.name, on);
    } catch (e) {
      set(!on);
      setError(errorText(e, 'That could not be changed.'));
    }
  };

  const edit = (s: SkillDetail) => {
    setLook(null);
    setError(null);
    setOpen({ name: s.name, draft: { title: s.title, description: s.description, triggers: s.triggers, example: s.example, body: s.body } });
    top.current?.scrollIntoView?.({ block: 'start', behavior: 'smooth' });
  };

  const remove = async (name: string) => {
    try {
      await api.removeSkill(name);
      setLook(null);
      await load();
    } catch (e) {
      setError(errorText(e, 'That skill could not be removed.'));
    }
  };

  const set = (part: Partial<SkillDraft>) => setOpen((o) => o && { ...o, draft: { ...o.draft, ...part } });
  const hue = (s: Skill) => COLOURS[Math.max(0, (skills ?? []).filter((x) => group(x) === group(s)).indexOf(s)) % COLOURS.length];

  const tiles = (title: string, list: Skill[]) =>
    list.length > 0 && (
      <section aria-label={title} className="pnx-skill-group">
        <Subtitle1 as="h2" block>{title}</Subtitle1>
        <ul className="pnx-skill-grid pnx-stagger">
          {list.map((s, i) => (
            <li key={s.name}>
              <button type="button" className="pnx-tile pnx-skill" data-off={!s.on || undefined} style={s.on ? { backgroundColor: hue(s), color: INK } : undefined} onClick={() => void show(s.name)}>
                {s.on && <TileSkin colour={hue(s)} seed={seedOf(s.name)} stirs />}
                {s.on && <DeskArt seed={s.name} drawn={i} />}
                <span className="pnx-tile-title">{s.title}</span>
                <span className="pnx-skill-about">{s.on ? s.description : 'Off'}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    );

  const of = (g: string) => (skills ?? []).filter((s) => group(s) === g);

  return (
    <Page>
      <div ref={top} />
      <PageHeader title="Skills" description="What Primnox knows how to do well. A skill comes in by itself when a message needs it." />
      {unread && <CouldntLoad what="your skills" error={unread} retry={() => void load()} className="pnx-unread" />}
      {error && (
        <MessageBar intent="error" layout="multiline" style={{ marginBottom: 12 }}>
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      {open ? (
        <section className="pnx-draft" aria-label={open.name ? 'Change a skill' : 'Your new skill'}>
          <div className="pnx-draft-head" style={{ backgroundColor: TEAL, color: INK }}>
            <TileSkin colour={TEAL} seed={4} />
            <DeskArt seed={open.name ?? open.draft.title} drawn={0} />
            <input className="pnx-draft-title" value={open.draft.title} maxLength={60} aria-label="Skill name" onChange={(e) => set({ title: e.target.value })} />
            <input className="pnx-draft-about" value={open.draft.description} maxLength={160} aria-label="What it does" onChange={(e) => set({ description: e.target.value })} />
          </div>
          <div className="pnx-draft-part">
            <span className="pnx-draft-label">Comes in when you say</span>
            <Words value={open.draft.triggers} onChange={(triggers) => set({ triggers })} />
          </div>
          <div className="pnx-draft-part">
            <span className="pnx-draft-label" id="skill-body">What Primnox will follow</span>
            <Textarea aria-labelledby="skill-body" value={open.draft.body} resize="vertical" rows={14} onChange={(_, d) => set({ body: d.value })} />
          </div>
          <form
            className="pnx-draft-change"
            onSubmit={(e) => {
              e.preventDefault();
              void design(change, open.draft);
            }}
          >
            <Input value={change} disabled={busy !== null} placeholder="Ask for a change, like “make it funnier”" aria-label="Ask for a change" onChange={(_, d) => setChange(d.value)} />
            <Button type="submit" disabled={!change.trim() || busy !== null} icon={busy === 'design' ? <GooSpinner size="tiny" /> : undefined}>
              {busy === 'design' ? 'Changing…' : 'Change it'}
            </Button>
          </form>
          <div className="pnx-draft-end">
            <Button appearance="primary" size="large" disabled={busy !== null} onClick={() => void save()}>
              {busy === 'save' ? 'Saving…' : open.name ? 'Save changes' : 'Save skill'}
            </Button>
            <Button
              appearance="subtle"
              size="large"
              onClick={() => {
                stop();
                setOpen(null);
              }}
            >
              {open.name ? 'Cancel' : 'Throw it away'}
            </Button>
            {!open.name && <Caption1 className="pnx-draft-note">Nothing is kept until you save it.</Caption1>}
          </div>
        </section>
      ) : (
        <form
          className="pnx-skill-ask"
          style={{ backgroundColor: PERI, color: INK }}
          aria-busy={busy === 'design'}
          onSubmit={(e) => {
            e.preventDefault();
            void design(ask);
          }}
        >
          <TileSkin colour={PERI} seed={6} />
          <DeskArt key={busy ? 'busy' : 'still'} seed="new-skill" drawn={1} />
          <label className="pnx-skill-q" htmlFor="skill-ask">What should Primnox get good at?</label>
          <textarea
            id="skill-ask"
            value={ask}
            readOnly={busy !== null}
            rows={2}
            maxLength={4000}
            placeholder="Say it how you’d tell a friend…"
            onChange={(e) => setAsk(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void design(ask);
              }
            }}
          />
          <div className="pnx-skill-foot">
            {busy === 'design' ? (
              <>
                <span role="status" className="pnx-skill-busy"><i className="pnx-tile-live" />Writing your skill. It can take a minute.</span>
                <Button type="button" onClick={stop}>Stop</Button>
              </>
            ) : (
              <>
                <div className="pnx-skill-ideas">
                  {IDEAS.map((t) => (
                    <button key={t} type="button" onClick={() => setAsk(t)}>{t}</button>
                  ))}
                </div>
                <Button type="submit" size="large" disabled={!ask.trim()} icon={<PnxArrowUp />} iconPosition="after">Design it</Button>
              </>
            )}
          </div>
        </form>
      )}

      {skills === null ? (
        <SkeletonRows rows={4} label="Loading skills…" />
      ) : (
        <>
          {tiles('Yours', of('yours'))}
          {tiles('Everyday', of('everyday'))}
          {tiles('Making things', of('primnox'))}
          {tiles('For code', of('code'))}
          {tiles('Added', of('added'))}
          <ByOthers list={of('others')} onOpen={(name) => void show(name)} />
          <SkillsSection findOnly onAdded={() => void load()} />
        </>
      )}

      <Dialog open={!!look} onOpenChange={(_, d) => !d.open && setLook(null)}>
        <DialogSurface style={{ maxWidth: 680 }}>
          {look && (
            <DialogBody>
              <DialogTitle>{look.title}</DialogTitle>
              <DialogContent className="pnx-look">
                <p className="pnx-look-about">{look.description}</p>
                {look.kind === 'others' && (
                  <p className="pnx-look-by">
                    By {look.by}, under {look.licence}. <a href={look.source} target="_blank" rel="noreferrer">See it on GitHub</a>
                    {look.scripts ? `. It has ${look.scripts} ${look.scripts === 1 ? 'script' : 'scripts'}: in a Code session Primnox asks each time before it runs one.` : ''}
                  </p>
                )}
                <Switch checked={look.on} label={look.on ? 'On' : 'Off. Primnox won’t use it.'} onChange={(_, d) => void turnTo(look, d.checked)} />
                {look.example && (
                  <div className="pnx-look-try">
                    <span>“{look.example}”</span>
                  </div>
                )}
                <span className="pnx-draft-label">Comes in when you say</span>
                <p className="pnx-look-words">{look.triggers.slice(0, 8).join(', ') || 'Nothing yet. Primnox picks it when it fits.'}{look.triggers.length > 8 ? `, and ${look.triggers.length - 8} more` : ''}</p>
                <details>
                  <summary>Read the whole skill</summary>
                  <div className="pnx-look-body"><MarkdownMessage text={look.body} /></div>
                </details>
              </DialogContent>
              <DialogActions>
                {look.kind === 'yours' && <Button appearance="subtle" icon={<PnxEdit />} onClick={() => edit(look)}>Change</Button>}
                {(look.kind === 'yours' || look.kind === 'added') && (
                  <Button appearance="subtle" onClick={() => (removing ? void remove(look.name) : setRemoving(true))}>{removing ? 'Remove for good?' : 'Remove'}</Button>
                )}
                {look.example && <Button appearance="primary" disabled={!look.on} onClick={() => { setLook(null); onTry(look.example); }}>Try it</Button>}
              </DialogActions>
            </DialogBody>
          )}
        </DialogSurface>
      </Dialog>
    </Page>
  );
}

const group = (s: Skill) => (s.kind !== 'primnox' ? s.kind : s.topic === 'code' ? 'code' : s.everyday ? 'everyday' : 'primnox');
