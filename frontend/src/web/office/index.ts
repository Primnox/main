/* Word, Excel and PowerPoint on Primnox Web. The desktop reads them with the Python libraries
 * that wrote them; here the file is sealed and only this page can open it, so this page reads it.
 * Loaded only when an Office file is. */
import { deck, deckText } from './deck';
import { docText, wordDoc } from './doc';
import { sheetText, workbook } from './sheet';
import { Unreadable, Zip, type Picture } from './zip';

export { Unreadable };
export type OfficeKind = 'docx' | 'xlsx' | 'pptx';

const whole = async (zip: Zip, kind: OfficeKind): Promise<{ preview: object; pictures: Picture[] }> =>
  kind === 'pptx' ? deck(zip) : kind === 'docx' ? wordDoc(zip) : { preview: await workbook(zip), pictures: [] };

/** What the viewer draws, or why it can't. */
export async function officePreview(kind: OfficeKind, bytes: Uint8Array): Promise<object> {
  try {
    return (await whole(new Zip(bytes), kind)).preview;
  } catch (e) {
    return { kind: 'unreadable', reason: e instanceof Unreadable ? e.message : 'It may be damaged. Download it to open it elsewhere.' };
  }
}

/* A slide asks for its pictures one by one, and working out which is which means reading the
   deck again each time: the last file's answer is kept. */
let lately: { bytes: Uint8Array; zip: Zip; pictures: Promise<Picture[]> } | null = null;

/** One picture out of a deck or a document, by the number its preview gave it. */
export async function officePicture(kind: OfficeKind, bytes: Uint8Array, ref: number): Promise<{ bytes: Uint8Array; mime: string } | null> {
  if (lately?.bytes !== bytes) {
    const zip = new Zip(bytes);
    lately = { bytes, zip, pictures: whole(zip, kind).then((w) => w.pictures) };
  }
  const { zip, pictures } = lately!;
  const at = (await pictures)[ref];
  const found = at ? await zip.read(at.part) : null;
  return at && found ? { bytes: found, mime: at.mime } : null;
}

/** The words in it, for a model. Throws Unreadable with a reason a person can act on. */
export async function officeText(kind: OfficeKind, bytes: Uint8Array): Promise<string> {
  const zip = new Zip(bytes);
  if (kind === 'pptx') return deckText((await deck(zip)).preview);
  if (kind === 'docx') return docText((await wordDoc(zip)).preview.blocks);
  return sheetText((await workbook(zip)).sheets);
}
