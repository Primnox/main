/* One mapping from an asset to its icon, shared by Library, the chat Context
 * panel and search so the same file never shows two different icons.
 * Assets are vendored in public/filetypes/ — see the README there. Which icon
 * a kind+name gets is decided (and tested) in @primnox/ui's lib/files.ts.
 */
import { fileIconKey } from '@primnox/ui';

export function fileIcon(kind: string, name = ''): string {
  const key = fileIconKey(kind, name);
  return `/filetypes/${key}.${key === 'powerpoint' ? 'svg' : 'png'}`;
}
