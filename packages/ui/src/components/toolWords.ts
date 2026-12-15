/* What a chat tool call did, in words: "Searched the web for “rust async”",
 * not `web_search {"query": …}`. Present tense while it runs, past when done.
 * The raw name and the tool's own summary stay one hover away (the row's
 * title), for anyone who wants them. */

export type ToolIcon =
  | 'web' | 'page' | 'file' | 'search' | 'folder' | 'code' | 'memory' | 'history'
  | 'skill' | 'app' | 'draw' | 'slide' | 'workspace' | 'info' | 'tool';

const q = (s: unknown, max = 48) => {
  const t = String(s ?? '').replace(/\s+/g, ' ').trim();
  return t ? `“${t.length > max ? `${t.slice(0, max - 1)}…` : t}”` : '';
};
const base = (p: unknown) => String(p ?? '').replace(/[\\/]+$/, '').split(/[\\/]/).pop() || String(p ?? '');
const host = (u: unknown) => {
  try {
    return new URL(String(u)).hostname.replace(/^www\./, '');
  } catch {
    return String(u ?? '');
  }
};

type Words = { icon: ToolIcon; now: string; done: string };

function words(name: string, a: Record<string, unknown>): Words {
  const w = (icon: ToolIcon, now: string, done: string): Words => ({ icon, now, done });
  switch (name) {
    // The web version's searches are run by OpenRouter, which doesn't say what it searched for.
    case 'web_search': return a.query
      ? w('web', `Searching the web for ${q(a.query)}`, `Searched the web for ${q(a.query)}`)
      : w('web', 'Searching the web', 'Searched the web');
    case 'fetch_url':
    case 'read_page': return w('page', `Reading ${host(a.url)}`, `Read ${host(a.url)}`);
    case 'run_python': return w('code', 'Running Python', 'Ran Python');
    case 'run_node': return w('code', 'Running JavaScript', 'Ran JavaScript');
    case 'run_shell': return w('code', 'Running a command', 'Ran a command');
    case 'run_steps':
    case 'run_workspace_script': return w('code', 'Running the steps', 'Ran the steps');
    case 'read_file':
    case 'read_asset': return w('file', `Reading ${base(a.path ?? a.name ?? a.asset_id)}`, `Read ${base(a.path ?? a.name ?? a.asset_id)}`);
    case 'artifact_read':
    case 'read_workspace': return w('file', 'Reading what it made earlier', 'Read what it made earlier');
    case 'search_files':
    case 'search_assets': return w('search', `Searching your files for ${q(a.query ?? a.pattern)}`, `Searched your files for ${q(a.query ?? a.pattern)}`);
    case 'list_folder': return w('folder', `Looking in ${base(a.path) || 'the folder'}`, `Looked in ${base(a.path) || 'the folder'}`);
    case 'change_files': return w('file', 'Changing files', 'Changed files');
    case 'remember': return w('memory', 'Saving to memory', 'Saved to memory');
    case 'recall_memory': return w('memory', 'Checking memory', 'Checked memory');
    case 'forget_memory': return w('memory', 'Forgetting it', 'Forgot it');
    case 'recall_conversation': return w('history', 'Looking back through this chat', 'Looked back through this chat');
    case 'search_past_chats': return w('history', 'Searching past chats', 'Searched past chats');
    case 'session_note': return w('memory', 'Noting it', 'Noted it');
    case 'read_skill': return w('skill', `Reading the ${String(a.name ?? '')} skill`.replace('  ', ' '), `Read the ${String(a.name ?? '')} skill`.replace('  ', ' '));
    case 'find_skill': return w('skill', 'Looking for a skill', 'Looked for a skill');
    case 'install_skill': return w('skill', 'Adding a skill', 'Added a skill');
    case 'create_workspace': return w('workspace', `Saving ${q(a.title)}`, `Saved ${q(a.title)}`);
    case 'update_workspace': return w('workspace', 'Updating the workspace', 'Updated the workspace');
    case 'draw': return w('draw', 'Drawing', 'Drew it');
    case 'render_slide_json': return w('slide', 'Making the slides', 'Made the slides');
    case 'open_item': return w('app', `Opening ${base(a.path ?? a.target ?? a.name)}`, `Opened ${base(a.path ?? a.target ?? a.name)}`);
    case 'launch_app': return w('app', `Opening ${String(a.name ?? a.app ?? 'the app')}`, `Opened ${String(a.name ?? a.app ?? 'the app')}`);
    case 'list_apps': return w('app', 'Checking your apps', 'Checked your apps');
    case 'system_info': return w('info', 'Checking this computer', 'Checked this computer');
    case 'graph_query': return w('search', 'Looking through your notes', 'Looked through your notes');
    default: {
      const said = name.replace(/_/g, ' ');
      const cap = said.charAt(0).toUpperCase() + said.slice(1);
      return w('tool', cap, cap);
    }
  }
}

/** Tools whose result is shown by a card of its own: the step line would
 *  only repeat it. Shown anyway when they fail. */
export const SHOWN_ELSEWHERE = new Set(['artifact_create', 'artifact_update']);

export function toolWords(name: string, status: string, args?: unknown): { icon: ToolIcon; text: string } {
  const a = args && typeof args === 'object' ? (args as Record<string, unknown>) : {};
  const w = words(name, a);
  const text = (status === 'running' ? `${w.now}…` : w.done).replace(/\s+(…)?$/, '$1');
  return { icon: w.icon, text: status === 'error' ? `Couldn’t finish: ${w.now.charAt(0).toLowerCase()}${w.now.slice(1)}` : text };
}
