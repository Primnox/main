import { cardsInWords } from '../app/cards';
import type { FoundMessage, FoundMessages, MessageQuery } from '../lib/crs';
import { searchPhrase, searchTerms } from '../lib/searchWords';
import type { TurnRow } from './store';

/* Search message by message, in the browser: the chats are sealed on the server, so nobody else can look through them.
   The same answers as the desktop's (backend/primnox2/chat/find.py); there are no Code sessions here. */

export type ChatToSearch = { id: string; title: string; archived: boolean; pinned: boolean; turns: TurnRow[] };

const PAGE = 25;
const AROUND = 280;
const flat = (s: string) => s.replace(/\s+/g, ' ').trim();

export function around(text: string, query: string): string {
  const line = flat(text);
  const low = line.toLowerCase();
  const needle = [searchPhrase(query), ...searchTerms(query).sort((a, b) => b.length - a.length)].find((n) => n && low.includes(n)) ?? '';
  const at = needle ? low.indexOf(needle) : 0;
  const start = at + needle.length <= AROUND ? 0 : Math.max(0, at - Math.floor(AROUND / 3));
  const end = Math.min(line.length, start + AROUND);
  return `${start ? '…' : ''}${line.slice(start, end)}${end < line.length ? '…' : ''}`;
}

export function findMessages(chats: ChatToSearch[], ask: MessageQuery): FoundMessages {
  const terms = searchTerms(ask.q);
  const phrase = searchPhrase(ask.q);
  const found: { hit: FoundMessage; whole: boolean; seq: number }[] = [];
  const somewhere = ask.places !== null || ask.kinds.length > 0;
  for (const c of chats) {
    if (somewhere && !ask.places?.includes(c.id) && !ask.kinds.includes('chats')) continue;
    if (ask.pinned && !c.pinned) continue;
    // Asked again with other words: the chat shows the newer one.
    const replaced = new Set(c.turns.filter((t) => t.retry_of && t.status !== 'failed').map((t) => t.retry_of));
    for (const t of c.turns) {
      if (replaced.has(t.turn_id)) continue;
      for (const [role, message] of [['user', t.user_message], ['assistant', t.assistant_message]] as const) {
        if (!message?.text || (ask.who && ask.who !== (role === 'user' ? 'me' : 'primnox'))) continue;
        const at = message.created_at;
        if ((ask.after !== undefined && at < ask.after) || (ask.before !== undefined && at >= ask.before)) continue;
        const files = role === 'user' ? (t.assets ?? []) : [];
        const said = cardsInWords(message.text);
        const low = flat(said).toLowerCase();
        const names = files.map((f) => f.name.toLowerCase());
        if (!terms.every((w) => low.includes(w) || names.some((n) => n.includes(w)))) continue;
        const has = {
          file: files.length > 0,
          image: files.some((f) => f.kind === 'image' || f.kind === 'screenshot'),
          link: /https?:\/\//.test(message.text),
          code: message.text.includes('```'),
          artifact: role === 'assistant' && !!t.artifacts?.length,
        };
        if (!ask.has.every((h) => has[h])) continue;
        found.push({
          whole: !!phrase && low.includes(phrase),
          seq: t.seq * 2 + (role === 'assistant' ? 1 : 0),
          hit: { turn_id: t.turn_id, role, text: around(said, ask.q), created_at: at, files, conversation_id: c.id, title: c.title, archived: c.archived, folder: null },
        });
      }
    }
  }
  const newest = ask.sort === 'old' ? -1 : 1;
  found.sort((a, b) => newest * (b.hit.created_at - a.hit.created_at || b.seq - a.seq));
  if (ask.sort === 'best') found.sort((a, b) => Number(b.whole) - Number(a.whole));
  return { total: found.length, offset: ask.offset, results: found.slice(ask.offset, ask.offset + PAGE).map((f) => f.hit) };
}
