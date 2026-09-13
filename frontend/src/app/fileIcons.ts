/* One mapping from a file's `kind` to its icon, shared by Library and the
 * chat Context panel so the same file never shows two different icons.
 * Assets are vendored in public/filetypes/ — see the README there.
 */
const BY_KIND: Record<string, string> = {
  PDF: '/filetypes/pdf.png',
  Markdown: '/filetypes/markdown.png',
  Word: '/filetypes/word.png',
  Image: '/filetypes/image.png',
  Python: '/filetypes/python.png',
  Spreadsheet: '/filetypes/csv.png',
  Archive: '/filetypes/zip.png',
};

const FALLBACK = '/filetypes/file.png';

export function fileIcon(kind: string): string {
  return BY_KIND[kind] ?? FALLBACK;
}
