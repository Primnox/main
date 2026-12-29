/* What stands on the shelf: what was uploaded and what Primnox made, as one row, newest first. The list keeps them in
 * two parts (a table, then the artifacts); a shelf has one middle, so they are one thing here. */
import { fileKindLabel, formatBytes } from '@primnox/ui';
import type { ArtifactRow, AssetRow } from '../../lib/crs';
import { kindLabel, kindTile } from '../artifactMeta';
import { COLOURS } from '../desk/colours';

const [TEAL, PERI, BONE, AMBER, CLAY] = COLOURS;

export type ArtName = 'slides' | 'page' | 'sheet' | 'image' | 'code' | 'web' | 'sound' | 'film' | 'box' | 'board' | 'branches' | 'file';
/** How its picture is made (pictures.ts). Null: there is none to make, and it has its colour, its drawing and its name. */
export type Shows = 'image' | 'pdf' | 'words' | 'artifact' | null;

export type ShelfItem = {
  key: string;
  id: string;
  /** Its whole name, as the list has it. */
  name: string;
  /** The same in large letters: without ".pptx", where the line under it says PowerPoint. */
  title: string;
  kind: string;
  about: string;
  at: number;
  colour: string;
  art: ArtName;
  shows: Shows;
  file?: AssetRow;
  made?: ArtifactRow;
};

const ext = (name: string) => /\.([a-z0-9]{1,5})$/i.exec(name)?.[1].toLowerCase() ?? '';

/* A picture is made from the whole file, so past this it isn't: a 40 MB workbook took the service longer to read than
   anyone looks at one place on the shelf. */
const MOST = 25 * 1024 * 1024;

const LOOKS: Record<string, [string, ArtName, Shows]> = {
  pptx: [AMBER, 'slides', 'words'], docx: [PERI, 'page', 'words'], xlsx: [TEAL, 'sheet', 'words'], pdf: [CLAY, 'page', 'pdf'],
  image: [TEAL, 'image', 'image'], audio: [AMBER, 'sound', null], video: [PERI, 'film', null], archive: [CLAY, 'box', null],
  text: [BONE, 'page', 'words'], code: [BONE, 'code', 'words'],
};
/** The service calls these "other", and can still show them. */
const BY_NAME: Record<string, keyof typeof LOOKS> = { svg: 'image', ico: 'image', htm: 'code', xml: 'code', toml: 'code', ini: 'code', php: 'code', markdown: 'text', tsv: 'text', webm: 'video', m4v: 'video', ogg: 'audio', opus: 'audio',
  // Still on its way up, when nobody has said yet what it is (files/FileTiles.tsx).
  png: 'image', jpg: 'image', jpeg: 'image', gif: 'image', webp: 'image', avif: 'image', bmp: 'image', pdf: 'pdf', docx: 'docx', xlsx: 'xlsx', pptx: 'pptx', txt: 'text', md: 'text', csv: 'text' };
const MADE: Record<string, ArtName> = { slides: 'slides', markdown: 'page', sheet: 'sheet', svg: 'image', code: 'code', html: 'web', design: 'image', board: 'board', mermaid: 'branches' };

const day = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' });
const clock = new Intl.DateTimeFormat(undefined, { timeStyle: 'short' });
const midnight = (t: number) => new Date(t).setHours(0, 0, 0, 0);
export function when(t: number, withTime = false, now = Date.now()): string {
  const days = Math.round((midnight(now) - midnight(t)) / 86_400_000);
  const said = days === 0 ? 'today' : days === 1 ? 'yesterday' : day.format(new Date(t));
  return withTime ? `${said}, ${clock.format(new Date(t))}` : said;
}
const SOURCE: Record<string, string> = { upload: 'Uploaded', tool_output: 'Made by Primnox', screenshot: 'Screenshot,' };

/** A file as something to draw. Its size is left out where it isn't known. */
export function fileItem(f: { id: string; name: string; kind: string; bytes?: number; at?: number }): ShelfItem {
  const kind = fileKindLabel(f.kind, f.name);
  const is = f.kind in LOOKS ? f.kind : BY_NAME[ext(f.name)] ?? '';
  const [colour, art, shows] = LOOKS[is] ?? [BONE, 'file', null];
  const sheet = /^(csv|tsv)$/.test(ext(f.name));
  const bare = f.name.replace(/\.[a-z0-9]{1,5}$/i, '').trim();
  return {
    key: `f:${f.id}`, id: f.id, name: f.name, title: bare && kind !== 'File' && f.kind !== 'code' ? bare : f.name,
    kind, about: f.bytes === undefined ? kind : `${kind} · ${formatBytes(f.bytes)}`,
    at: f.at ?? 0, colour: sheet ? TEAL : colour, art: sheet ? 'sheet' : art, shows: (f.bytes ?? 0) > MOST ? null : shows,
  };
}

export function shelfItems(files: AssetRow[], made: ArtifactRow[], now = Date.now()): ShelfItem[] {
  // Five files called deck.pptx: the time tells them apart, as in the list.
  const seen = new Map<string, number>();
  for (const f of files) seen.set(f.original_name, (seen.get(f.original_name) ?? 0) + 1);
  const all: ShelfItem[] = files.map((f) => {
    const item = fileItem({ id: f.id, name: f.original_name, kind: f.kind, bytes: f.bytes, at: f.created_at });
    return { ...item, about: `${item.about} · ${SOURCE[f.source] ?? `${f.source},`} ${when(f.created_at, seen.get(f.original_name)! > 1, now)}`, file: f };
  });
  for (const a of made) {
    const kind = kindLabel(a.kind, a.language);
    all.push({
      key: `a:${a.id}`, id: a.id, name: a.title, title: a.title, kind,
      about: `${kind}${a.current_version > 1 ? ` · Version ${a.current_version}` : ''}${a.conversation_title ? ` · ${a.conversation_title}` : ''} · ${when(a.updated_at, false, now)}`,
      at: a.updated_at, colour: kindTile(a.kind), art: MADE[a.kind] ?? 'file', shows: a.kind === 'mermaid' ? null : 'artifact', made: a,
    });
  }
  return all.sort((a, b) => b.at - a.at);
}
