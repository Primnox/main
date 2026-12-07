import {
  CodeRegular,
  DocumentTextRegular,
  FlowchartRegular,
  GlobeRegular,
  ImageRegular,
} from '@fluentui/react-icons';
import type { ArtifactKind } from '../lib/crs';

/* What each kind is called, drawn as, and saved as. One place, so the card in
   the transcript, the panel and the Library list never disagree. */

export const KIND_LABEL: Record<ArtifactKind, string> = {
  html: 'Web page',
  markdown: 'Document',
  svg: 'Image',
  mermaid: 'Diagram',
  code: 'Code',
};

/* The lilac accent every artifact surface borrows. */
export const ACCENT = 'var(--pnx-main, #8e95e1)';

export function kindIcon(kind: string) {
  switch (kind) {
    case 'html':
      return <GlobeRegular />;
    case 'markdown':
      return <DocumentTextRegular />;
    case 'svg':
      return <ImageRegular />;
    case 'mermaid':
      return <FlowchartRegular />;
    default:
      return <CodeRegular />;
  }
}

/* Languages as people write them, not as a model tags a code fence. */
const LANGUAGE_LABEL: Record<string, string> = {
  python: 'Python', py: 'Python', javascript: 'JavaScript', js: 'JavaScript', typescript: 'TypeScript',
  ts: 'TypeScript', tsx: 'TSX', jsx: 'JSX', csharp: 'C#', 'c#': 'C#', cpp: 'C++', 'c++': 'C++', c: 'C',
  html: 'HTML', css: 'CSS', json: 'JSON', yaml: 'YAML', yml: 'YAML', toml: 'TOML', sql: 'SQL', xml: 'XML',
  bash: 'Bash', sh: 'Shell', shell: 'Shell', powershell: 'PowerShell', php: 'PHP', go: 'Go', rust: 'Rust',
  ruby: 'Ruby', swift: 'Swift', kotlin: 'Kotlin', java: 'Java', lua: 'Lua', r: 'R',
};

export function languageLabel(language: string): string {
  const key = language.trim().toLowerCase();
  return LANGUAGE_LABEL[key] ?? (key ? key[0].toUpperCase() + key.slice(1) : 'Code');
}

export function kindLabel(kind: string, language?: string | null): string {
  if (kind === 'code' && language) return languageLabel(language);
  return KIND_LABEL[kind as ArtifactKind] ?? kind;
}

const CODE_EXT: Record<string, string> = {
  python: 'py', py: 'py', javascript: 'js', js: 'js', typescript: 'ts', ts: 'ts', tsx: 'tsx', jsx: 'jsx',
  rust: 'rs', go: 'go', java: 'java', c: 'c', cpp: 'cpp', 'c++': 'cpp', csharp: 'cs', 'c#': 'cs',
  ruby: 'rb', php: 'php', swift: 'swift', kotlin: 'kt', bash: 'sh', shell: 'sh', sh: 'sh', sql: 'sql',
  css: 'css', json: 'json', yaml: 'yml', toml: 'toml', html: 'html', xml: 'xml', r: 'r', lua: 'lua',
};

/** A file name for saving: the title made safe, plus the kind's extension. */
export function downloadName(title: string, kind: string, language?: string | null): string {
  const ext =
    kind === 'html' ? 'html'
      : kind === 'markdown' ? 'md'
        : kind === 'svg' ? 'svg'
          : kind === 'mermaid' ? 'mmd'
            : CODE_EXT[(language ?? '').toLowerCase()] ?? 'txt';
  // eslint-disable-next-line no-control-regex
  const base = title.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, ' ').replace(/\s+/g, ' ').trim().replace(/^\.+/, '') || 'artifact';
  return `${base.slice(0, 80)}.${ext}`;
}

const MIME: Record<string, string> = {
  html: 'text/html', markdown: 'text/markdown', svg: 'image/svg+xml', mermaid: 'text/plain', code: 'text/plain',
};

/** Save `content` in the browser — the text is already here, so no round trip. */
export function saveArtifact(title: string, kind: string, language: string | null | undefined, content: string) {
  const url = URL.createObjectURL(new Blob([content], { type: `${MIME[kind] ?? 'text/plain'};charset=utf-8` }));
  const a = document.createElement('a');
  a.href = url;
  a.download = downloadName(title, kind, language);
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
