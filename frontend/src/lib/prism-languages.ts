/* Languages replies commonly use that prism-react-renderer doesn't bundle.
 * Its set already covers Python, JS/TS, JSON, YAML, SQL, Go, Rust, C/C++,
 * Kotlin, Swift and markup; shells and the JVM/.NET pair are the gaps a
 * desktop assistant hits most. Import order matters: the global has to exist
 * before the packs evaluate. */
import './prism-global';
import 'prismjs/components/prism-bash';
import 'prismjs/components/prism-powershell';
import 'prismjs/components/prism-java';
import 'prismjs/components/prism-csharp';
import 'prismjs/components/prism-toml';
import 'prismjs/components/prism-diff';

/* Names models write that map onto a registered grammar. */
export const LANGUAGE_ALIASES: Record<string, string> = {
  sh: 'bash',
  shell: 'bash',
  zsh: 'bash',
  console: 'bash',
  ps1: 'powershell',
  pwsh: 'powershell',
  cs: 'csharp',
  'c#': 'csharp',
  py: 'python',
  js: 'javascript',
  ts: 'typescript',
  yml: 'yaml',
  rs: 'rust',
  golang: 'go',
  'c++': 'cpp',
  html: 'markup',
  xml: 'markup',
  svg: 'markup',
};
