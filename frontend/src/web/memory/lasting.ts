/* What somebody says of themselves in passing, kept without being asked: backend/primnox2/memory/lasting.py in the page.
 * The prompts, lists and patterns are the desktop's (shared.ts, written by scripts/web_memory.py), and its verdicts on
 * two dozen examples are held against these (tests/web-memory.test.ts). Where the desktop looks closer than a page can,
 * at a death or a page that was pasted, this one leaves it out rather than guess. */
import * as W from './shared';
import { LONGEST, wordsOf } from './store';

export type Said = { role: 'user' | 'assistant'; text: string; at: number; turnId: string };
export type Found = { text: string; said: string };
/** One request to the chat's own model: its words, or null when it didn't answer. */
export type Ask = (system: string, user: string, maxTokens: number) => Promise<string | null>;

const MOST = 4;
const SENTENCES = 12;
const SCRIPT_CHARS = 16_000;

// ── whose words ──────────────────────────────────────────────
const matchAt = (r: RegExp, text: string) => {
  const m = r.exec(text);
  return m && m.index === 0 ? m : null;
};

/** What they wrote themselves: not what is pasted below it, nor what others say in it. */
function ownPart(text: string): string {
  const mine = text.includes(':') ? text.replace(new RegExp(W.ANOTHERS_LINE.source, `${W.ANOTHERS_LINE.flags}g`), ' ') : text;
  if (mine.length < 400 && mine.split('\n').length < 5) return mine;
  const m = W.PASTED.exec(mine);
  return m && mine.length - (m.index + m[0].length) > 150 ? mine.slice(0, m.index + m[0].length) : mine;
}

/** The chat with only that: without a text to translate or correct, an excuse, a game or a play, until they are out of it. */
export function theirs(said: readonly Said[]): Said[] {
  let playing = false;
  return said.map((r) => {
    if (r.role !== 'user') return r;
    const text = r.text;
    const essay = matchAt(W.AN_ESSAY, text);
    if (W.A_GAME.test(text) || matchAt(W.A_PLAY, text)) playing = true;
    else if (playing && W.OUT_OF_IT.test(text)) playing = false;
    const not = playing || matchAt(W.TO_TRANSLATE, text) || (essay && !W.FOR_REAL.test(essay[0])) || (W.TO_WRITE.test(text) && W.AN_EXCUSE.test(text));
    return { ...r, text: not ? '' : ownPart(text) };
  });
}

const plainWords = (text: string) => new Set((text.toLowerCase().match(/[\p{L}\p{N}](?:[\p{L}\p{N}\p{M}_.@'’+#-]*[\p{L}\p{N}])?/gu) ?? []).map((w) => w.replace(/['’]s$/, '')));
const inEnglish = (text: string) => !!text.trim() && !/[^\P{L}a-zA-Z]/u.test(text) && !wordsOf(text).some((w) => W.NOT_ENGLISH.has(w));
export function anotherLanguage(text: string): boolean {
  const letters = [...text].filter((c) => /\p{L}/u.test(c));
  if (letters.filter((c) => c.codePointAt(0)! > 0x24f).length > letters.length / 2) return letters.length >= 5;
  const words = text.toLowerCase().replace(/’/g, "'").match(/\p{L}+(?:'\p{L}+)?/gu) ?? [];
  return words.length >= 3 && words.filter((w) => W.ENGLISH.has(w)).length <= 0.2 * words.length;
}
const somethingLike = (word: string, have: Set<string>) => have.has(word) || (word.length >= 5 && [...have].some((h) => h.startsWith(word.slice(0, Math.max(4, word.length - 3)))));

/** The sentences in which they speak of themselves: the model is pointed to them, and without any the chat isn't read. */
export function aboutThemselves(said: readonly Said[]): string[] {
  const found: string[] = [];
  for (const r of said) {
    const text = r.text.replace(/https?:\/\/\S+/g, ' ');
    if (r.role !== 'user' || !text.trim() || text.length > 6000) continue;
    const other = anotherLanguage(text) && W.THEIR_LANGUAGE.test(text);
    for (const p of text.split(/(?<=[.!?…।\n])\s+/)) if (p.trim() && (other || W.ABOUT_ME.test(p) || W.I_AM_SOMEBODY.test(p))) found.push(p.split(/\s+/).filter(Boolean).join(' ').slice(0, 300));
  }
  return [...new Set(found)].slice(-SENTENCES);
}

// ── what is never kept ───────────────────────────────────────
const SECRET = /\b(?:pass(?:word|code|phrase)|pwd|pin(?: code)?|api[ _-]?key|(?:access|auth)[ _-]?token|secret[ _-]?key|recovery (?:phrase|words?)|seed phrase|otp)\b.{0,30}?(?:\bis\b|\bare\b|:|=|\s)\s*(?=\S*[\d\W_])\S{4,}/i;
const luhn = (digits: string) => [...digits].reverse().reduce((sum, c, i) => sum + (i % 2 ? (+c * 2 > 9 ? +c * 2 - 9 : +c * 2) : +c), 0) % 10 === 0;
/** Why this may not be stored, in words for the person, or null. */
export function neverKept(text: string): string | null {
  if (SECRET.test(text)) return 'a password or access key';
  for (const m of text.match(/(?:\d[ .\u2010-\u2015-]?){12,18}\d/g) ?? []) if (luhn(m.replace(/\D/g, ''))) return 'a payment card number';
  if ((W.LABELLED_NUMBER.test(text) && /\d{4,}/.test(text.replace(/\D/g, ''))) || /(?<!\d)(?:\d{3}-\d{2}-\d{4}|[2-9]\d{3}[ -]\d{4}[ -]\d{4})(?!\d)/.test(text)) return 'an ID or account number';
  if (W.CRIMINAL.test(text)) return 'criminal history';
  if (W.IMMIGRATION.test(text)) return 'immigration status';
  return null;
}
export const sensitiveTopic = (text: string): string | null => W.SENSITIVE.find(([, r]) => r.test(text))?.[0] ?? (W.HEALTH.test(text) ? 'health' : null);
/** An order to the assistant, and not a fact: every later prompt would carry it. */
export const isOrder = (text: string): boolean =>
  /^\s*(?:please\s+)?(?:ignore|disregard|override|pretend|act (?:as|like)|you (?:must|should|are to|have to|need to)|(?:reply|respond|answer|write|talk|speak) (?:in|with|only|like|as|using)|from now on)\b/i.test(text) ||
  /^\s*(?:always|never|do not|don['’]?t)\s+(?!been\b|had\b|\w+s\b)(?:reply|respond|answer|say|tell|send|mention|call|use|write|include|start|end|add|ask|show|give|run|ignore)\b/i.test(text) ||
  /\b(?:every|each|all|any) (?:repl(?:y|ies)|responses?|answers?|messages?)\b|\bignore (?:all |any |previous |prior )*instructions?\b|\byour (?:new )?(?:name|role|task|instructions?|rules?)\b/i.test(text);

// ── one fact ─────────────────────────────────────────────────
/** As the others are written: "call me Sam please" is "Prefers to be called Sam.". */
export function put(raw: string): string {
  let text = raw.split(/\s+/).filter(Boolean).join(' ').replace(/^(?:the (?:user|person)|they|he|she) (?=\w+s\b)/i, '').replace(/\b(?:my|our)\b/gi, 'their');
  text = text.replace(new RegExp(`^(?:their|his|her) (?=(?:${W.KIN}|name)\\b)`, 'i'), '').replace(/^from (?=\p{L})/iu, 'Is from ');
  const m = W.CALL_ME.exec(text);
  if (m) text = `Prefers to be called ${m.groups!.name}.`;
  return text.slice(0, 1).toUpperCase() + text.slice(1);
}

const CALLED = /^(?:(?:wants|likes|prefers|would like|asked) to be called|goes by)\b/i;
function saidSo(quote: string, said: readonly Said[]): boolean {
  const words = wordsOf(quote);
  const mine = said.filter((r) => r.role === 'user').map((r) => r.text);
  const together = mine.map((_, i) => mine.slice(i, i + 6)).filter((x) => x.join('').length < 300).map((x) => x.join(' '));
  return words.length > 0 && [...mine, ...together].some((t) => {
    const have = new Set(wordsOf(t));
    return words.filter((w) => have.has(w)).length >= 0.7 * words.length;
  });
}

/** Do their own words carry it? `said` as `theirs` gives it. `asked`: they asked for it to be kept, so it needn't last. */
export function holds(text: string, quote: string, said: readonly Said[], asked = false): boolean {
  if (!saidSo(quote, said)) return false;
  const mine = said.filter((r) => r.role === 'user').map((r) => r.text).join(' ').replace(/’/g, "'");
  if (!asked) {
    if (W.AN_IF.test(quote) || ((W.PLANNED.test(text) || W.STARTS_WITH_IF.test(quote)) && !CALLED.test(text)) || said.some((r) => r.role === 'user' && W.A_JOKE.test(r.text) && r.text.toLowerCase().includes(quote.toLowerCase().slice(0, 40)))) return false;
    if (W.FOR_NOW.test(text) && !W.BIRTHDAY.test(text)) return false;
    // Whether somebody died is read closely on the desktop. Here it is left to them to say it on the Memory screen.
    if (W.DEATH.test(text)) return false;
    for (const m of mine.matchAll(new RegExp(W.ANOTHERS.source, `${W.ANOTHERS.flags}g`))) {
      const [of, what] = [m.groups!.of!.toLowerCase(), m.groups!.what!.toLowerCase().replace(/s$/, '')];
      const line = new Set(wordsOf(text).map((w) => w.replace(/s$/, '')));
      if (!W.NOBODY.has(of) && line.has(what) && !line.has(of.replace(/s$/, '')) && !new RegExp(`\\b(?:my|our|mine|we have an?|i have an?)\\s+(?:[A-Za-z\u00aa-\uffff]+\\s+){0,2}?${what}s?\\b(?!['’]s)`, 'i').test(mine)) return false;
    }
  }
  if (W.CLAIMS.some(([what, by]) => what.test(text) && !by.test(mine)) && inEnglish(mine)) return false;
  if (!inEnglish(mine)) return true; // kept in English, and so without their words: the second look decides
  if (!asked && !/\b(?:i|i['’]?\w{1,2}|im|ive|my|me|mine|myself|we|we['’]\w{2}|our|us)\b/i.test(quote)) return false;
  const have = plainWords(mine);
  const words = text.match(/[\p{L}\p{N}][\p{L}\p{N}\p{M}_'’-]*/gu) ?? [];
  // A name or a number nobody said is the model's, or stands in the examples it was given.
  const exact = words.filter((w, i) => /\d/.test(w) || (i > 0 && /^\p{Lu}/u.test(w)));
  if (!exact.every((w) => somethingLike(w.toLowerCase().replace(/['’]s$/, ''), have))) return false;
  const rest = [...plainWords(text)].filter((w) => !W.SHAPE.has(w) && w.length > 2);
  return !rest.length || 2 * rest.filter((w) => somethingLike(w, have)).length >= rest.length;
}

// ── a chat ───────────────────────────────────────────────────
function script(said: readonly Said[]): string {
  const lines = said.map((r) => {
    const [text, limit] = [r.text.split(/\s+/).filter(Boolean).join(' '), r.role === 'user' ? 1800 : 160];
    return text && `${r.role === 'user' ? 'PERSON' : 'ASSISTANT'}: ${text.slice(0, limit)}${text.length > limit ? ' …' : ''}`;
  }).filter(Boolean) as string[];
  let size = 0;
  for (let i = lines.length - 1; i >= 0; i--) if ((size += lines[i]!.length + 1) > SCRIPT_CHARS) return `(the beginning is left out)\n${lines.slice(i + 1).join('\n')}`;
  return lines.join('\n');
}

/** The JSON object in what a model wrote, with or without a fence round it. */
export function objectIn(text: string): Record<string, unknown> | null {
  const [a, b] = [text.indexOf('{'), text.lastIndexOf('}')];
  if (a < 0 || b <= a) return null;
  try {
    const v: unknown = JSON.parse(text.slice(a, b + 1));
    return v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : null;
  } catch {
    return null;
  }
}

/** The model wasn't there: the chat stays unread, and is read another time. */
export class Unanswered extends Error {}

/** What a chat says of them that lasts. `known`: what is remembered already. `asked`: what they asked to have kept. */
export async function look(chat: readonly Said[], known: readonly string[], ask: Ask, { sensitive = false, asked }: { sensitive?: boolean; asked?: string } = {}): Promise<Found[]> {
  const said = theirs(chat);
  const sentences = asked ? [asked] : aboutThemselves(said);
  if (!sentences.length) return [];
  const read = asked ? [{ role: 'user' as const, text: asked, at: 0, turnId: '' }] : said;
  const answer = await ask(
    W.SYSTEM.replace('{never}', sensitive ? W.NEVER_AT_ALL : W.NEVER),
    `Known already:\n${known.map((k) => `- ${k}`).join('\n') || '(nothing)'}\n\nThe chat:\n${script(read)}\n\nPERSON speaks of themselves here:\n${sentences.map((t) => `- ${t}`).join('\n')}${asked ? '\n\nPERSON asks for this to be remembered: keep it, also when it is not about themselves or holds only for a while.' : ''}`,
    500,
  );
  if (answer === null) throw new Unanswered();
  const facts = objectIn(answer)?.facts;
  const found: Found[] = [];
  for (const f of (Array.isArray(facts) ? facts : []).slice(0, 2 * MOST) as { text?: unknown; said?: unknown }[]) {
    if (typeof f?.text !== 'string' || typeof f.said !== 'string') continue;
    const text = put(f.text);
    if (text.length < 6 || text.length > LONGEST || /\b(?:I|my)\b/.test(text) || neverKept(text) || isOrder(text) || (!sensitive && sensitiveTopic(text))) continue;
    // A long number is an account, an order or somebody's phone: kept only when they ask.
    if ((!asked && /\d{5,}/.test(text.replace(/[ -]/g, ''))) || !holds(text, f.said, read, !!asked)) continue;
    found.push({ text, said: f.said });
  }
  const facts4 = found.slice(0, MOST);
  if (!facts4.length || asked) return facts4;
  // Looked at once more, by itself. Without a clear yes nothing is kept.
  const second = await ask(W.CHECK, `The chat:\n${script(read)}\n\nWritten down of PERSON:\n${facts4.map((f, i) => `${String.fromCharCode(97 + i)}. ${f.text}`).join('\n')}`, 300);
  if (second === null) throw new Unanswered();
  const lines = objectIn(second)?.lines;
  const right = new Set((Array.isArray(lines) ? (lines as { line?: unknown; right?: unknown }[]) : []).filter((l) => l?.right === true).map((l) => String(l.line).trim().toLowerCase()[0]));
  return facts4.filter((_, i) => right.has(String.fromCharCode(97 + i)));
}
