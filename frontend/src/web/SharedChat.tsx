/* The page a shared link opens, for anybody, signed in or not (lib/shareChat.ts). Somebody wrote what is on it, on Primnox's own address:
 * so it says that, asks for nothing, and draws the replies with what draws every model's reply, which trusts none of it. */
import { useEffect, useState } from 'react';
import { Body1, Button, Caption1, Link, Spinner, Title2, makeStyles, tokens } from '@fluentui/react-components';
import { PnxPrimnox } from '@primnox/ui';
import { MarkdownMessage } from '../app/MarkdownMessage';
import { openShare, reportShare, type ShareLink, type SharedChat as Chat } from '../lib/shareChat';

const useStyles = makeStyles({
  page: { height: '100vh', overflowY: 'auto', backgroundColor: tokens.colorNeutralBackground1 },
  in: { maxWidth: '760px', margin: '0 auto', padding: '32px 20px 64px', display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXL },
  top: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalS },
  grow: { flex: 1 },
  dim: { color: tokens.colorNeutralForeground3 },
  head: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalXS, paddingBottom: tokens.spacingVerticalL, borderBottom: `1px solid ${tokens.colorNeutralStroke2}`, overflowWrap: 'anywhere' },
  turn: { display: 'flex', flexDirection: 'column', gap: tokens.spacingVerticalL },
  you: { alignSelf: 'flex-end', maxWidth: '85%', padding: '10px 16px', borderRadius: tokens.borderRadiusXLarge, backgroundColor: tokens.colorBrandBackground2, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' },
  foot: { display: 'flex', alignItems: 'center', gap: tokens.spacingHorizontalL, flexWrap: 'wrap', paddingTop: tokens.spacingVerticalL, borderTop: `1px solid ${tokens.colorNeutralStroke2}` },
  middle: { display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: tokens.spacingVerticalM, paddingTop: '15vh' },
});

export function SharedChat({ link, base }: { link: ShareLink | 'broken'; base: string }) {
  const s = useStyles();
  const [chat, setChat] = useState<Chat | null>(null);
  const [error, setError] = useState<string | null>(link === 'broken' ? 'This link isn’t whole. Ask for it again, and copy all of it.' : null);
  const [tries, setTries] = useState(0);
  const [report, setReport] = useState<'no' | 'sure' | 'busy' | 'done' | 'failed'>('no');
  useEffect(() => {
    // Not for a search engine, whatever finds the link.
    const m = document.createElement('meta');
    m.name = 'robots';
    m.content = 'noindex, nofollow';
    document.head.append(m);
    return () => m.remove();
  }, []);
  useEffect(() => {
    if (link === 'broken') return;
    let gone = false;
    setError(null);
    openShare(base, link).then(
      (c) => {
        if (gone) return;
        setChat(c);
        document.title = `${c.title} · Primnox`;
      },
      (e: Error) => !gone && setError(e.message),
    );
    return () => {
      gone = true;
    };
  }, [link, base, tries]);
  const home = () => window.location.assign(window.location.pathname);
  const send = () => {
    if (link === 'broken') return;
    setReport('busy');
    reportShare(base, link).then(() => setReport('done'), () => setReport('failed'));
  };
  return (
    <div className={s.page}>
      <main className={s.in}>
        <div className={s.top}>
          <PnxPrimnox fontSize={24} />
          <Body1><b>Primnox</b></Body1>
          <span className={s.grow} />
          <Button onClick={home}>Open Primnox</Button>
        </div>
        {error && (
          <div className={s.middle}>
            <Title2 as="h1">This chat can’t be opened</Title2>
            <Body1>{error}</Body1>
            {link !== 'broken' && <Button onClick={() => setTries((n) => n + 1)}>Try again</Button>}
          </div>
        )}
        {!chat && !error && <Spinner label="Opening the chat…" />}
        {chat && !error && (
          <>
            <header className={s.head}>
              <Title2 as="h1">{chat.title}</Title2>
              <Caption1 className={s.dim}>
                Somebody shared this chat{chat.made ? ` on ${new Date(chat.made).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })}` : ''}. Primnox hasn’t checked what is in it, and an AI can be wrong. Never type a password because a
                shared chat asks for it.
              </Caption1>
            </header>
            {chat.turns.map((t, i) => (
              <section key={i} className={s.turn}>
                {t.you && <div className={s.you} dir="auto">{t.you}</div>}
                {t.primnox && <MarkdownMessage text={t.primnox} />}
              </section>
            ))}
            <footer className={s.foot}>
              {report === 'no' && <Link as="button" onClick={() => setReport('sure')}>Report this chat</Link>}
              {report === 'sure' && (
                <>
                  <Caption1>Reporting it lets Primnox’s team read this chat. Nobody at Primnox can now.</Caption1>
                  <Button size="small" onClick={send}>Report it</Button>
                  <Button size="small" appearance="subtle" onClick={() => setReport('no')}>Cancel</Button>
                </>
              )}
              {report === 'busy' && <Caption1>Reporting…</Caption1>}
              {report === 'done' && <Caption1>Thank you. Primnox’s team will look at it.</Caption1>}
              {report === 'failed' && <Caption1>That didn’t work. <Link as="button" onClick={send}>Try again</Link></Caption1>}
            </footer>
          </>
        )}
      </main>
    </div>
  );
}
