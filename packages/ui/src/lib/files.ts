/* How the UI reads an asset's `kind`.
 *
 * The backend classifies every upload and tool output by extension into a
 * coarse kind (assets/service.py::_EXT_KIND): "text" covers .txt, .md and
 * .csv alike, "code" covers every source language. That is the right grain
 * for choosing an extractor and the wrong one for a person scanning a list,
 * so the label and icon look at the extension too.
 */

export type FileCategory = 'Documents' | 'Images' | 'Code' | 'Others';

const DOCUMENT_KINDS = new Set(['pdf', 'docx', 'pptx', 'xlsx', 'text']);

export function fileCategory(kind: string): FileCategory {
  if (DOCUMENT_KINDS.has(kind)) return 'Documents';
  if (kind === 'image') return 'Images';
  if (kind === 'code') return 'Code';
  return 'Others';
}

function extension(name: string): string {
  const dot = name.lastIndexOf('.');
  return dot < 0 ? '' : name.slice(dot + 1).toLowerCase();
}

const KIND_LABELS: Record<string, string> = {
  pdf: 'PDF',
  docx: 'Word',
  pptx: 'PowerPoint',
  xlsx: 'Excel',
  image: 'Image',
  audio: 'Audio',
  video: 'Video',
  archive: 'Archive',
  text: 'Text',
  code: 'Code',
};

const EXTENSION_LABELS: Record<string, string> = {
  md: 'Markdown',
  csv: 'CSV',
  py: 'Python',
};

export function fileKindLabel(kind: string, name = ''): string {
  return EXTENSION_LABELS[extension(name)] ?? KIND_LABELS[kind] ?? 'File';
}

/* Keys match the vendored icons in frontend/public/filetypes/. There is no
   PowerPoint icon there, so a deck gets the generic file rather than a
   wrong-but-specific one. */
export type FileIconKey = 'pdf' | 'word' | 'markdown' | 'csv' | 'python' | 'image' | 'zip' | 'powerpoint' | 'file';

export function fileIconKey(kind: string, name = ''): FileIconKey {
  const ext = extension(name);
  if (ext === 'md') return 'markdown';
  if (ext === 'csv' || kind === 'xlsx') return 'csv';
  if (ext === 'py') return 'python';
  if (kind === 'pdf') return 'pdf';
  if (kind === 'docx') return 'word';
  if (kind === 'pptx') return 'powerpoint';
  if (kind === 'image') return 'image';
  if (kind === 'archive') return 'zip';
  return 'file';
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const units = ['KB', 'MB', 'GB'];
  let value = bytes / 1024;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024;
    unit++;
  }
  const rounded = value >= 10 ? Math.round(value) : Math.round(value * 10) / 10;
  return `${rounded} ${units[unit]}`;
}
