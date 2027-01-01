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

/** ` for “…”`, or nothing when the call doesn't say what for. */
const sought = (s: unknown) => (q(s) ? ` for ${q(s)}` : '');

type Words = { icon: ToolIcon; now: string; done: string };

function words(name: string, a: Record<string, unknown>): Words {
  const w = (icon: ToolIcon, now: string, done: string): Words => ({ icon, now, done });
  switch (name) {
    // The web version's searches are run by OpenRouter, which doesn't say what it searched for.
    case 'web_search': return w('web', `Searching the web${sought(a.query)}`, `Searched the web${sought(a.query)}`);
    case 'fetch_url':
    case 'read_page': return w('page', `Reading ${host(a.url)}`, `Read ${host(a.url)}`);
    case 'look_at_page': return w('page', `Looking at ${host(a.url)}`, `Looked at ${host(a.url)}`);
    case 'run_python': return w('code', 'Running Python', 'Ran Python');
    case 'run_node': return w('code', 'Running JavaScript', 'Ran JavaScript');
    case 'run_shell': return w('code', 'Running a command', 'Ran a command');
    case 'run_steps': return w('app', 'Working through the steps', 'Worked through the steps');
    case 'run_workspace_script': return w('code', `Running ${base(a.file) || 'the script'}`, `Ran ${base(a.file) || 'the script'}`);
    case 'read_file':
    case 'read_asset': return w('file', `Reading ${base(a.path ?? a.name ?? a.asset_id)}`, `Read ${base(a.path ?? a.name ?? a.asset_id)}`);
    case 'artifact_read': return w('file', 'Reading the artifact', 'Read the artifact');
    case 'read_workspace': return w('file', 'Reading the workspace', 'Read the workspace');
    case 'search_files':
    case 'search_assets': return w('search', `Searching your files${sought(a.query ?? a.pattern)}`, `Searched your files${sought(a.query ?? a.pattern)}`);
    case 'list_folder': return w('folder', `Looking in ${base(a.path) || 'the folder'}`, `Looked in ${base(a.path) || 'the folder'}`);
    // The first time, what it takes comes first: that says how far it is.
    case 'make_files': return w('file', a.step ? String(a.step) : 'Making files', 'Made files');
    case 'change_files': return w('file', 'Changing files', 'Changed files');
    case 'remember': return w('memory', 'Saving to memory', 'Saved to memory');
    case 'recall_memory': return w('memory', 'Checking memory', 'Checked memory');
    case 'forget_memory': return w('memory', 'Removing a memory', 'Removed a memory');
    case 'recall_conversation': return w('history', 'Searching this chat', 'Searched this chat');
    case 'search_past_chats': return w('history', 'Searching past chats', 'Searched past chats');
    case 'session_note': return w('memory', 'Taking a note', 'Took a note');
    case 'read_skill': return w('skill', `Reading the ${String(a.name ?? '')} skill`.replace('  ', ' '), `Read the ${String(a.name ?? '')} skill`.replace('  ', ' '));
    case 'find_skill': return w('skill', 'Looking for a skill', 'Looked for a skill');
    case 'install_skill': return w('skill', 'Adding a skill', 'Added a skill');
    case 'create_workspace': return w('workspace', `Saving ${q(a.title)}`, `Saved ${q(a.title)}`);
    case 'update_workspace': return w('workspace', 'Changing the workspace', 'Changed the workspace');
    case 'draw': return w('draw', 'Drawing', 'Finished drawing');
    case 'render_slide_json': return w('slide', 'Making the slides', 'Made the slides');
    case 'open_item': return w('app', `Opening ${base(a.path ?? a.target ?? a.name)}`, `Opened ${base(a.path ?? a.target ?? a.name)}`);
    case 'launch_app': return w('app', `Opening ${String(a.name ?? a.app ?? 'the app')}`, `Opened ${String(a.name ?? a.app ?? 'the app')}`);
    case 'list_apps': return w('app', 'Checking your apps', 'Checked your apps');
    case 'system_info': return w('info', 'Checking this computer', 'Checked this computer');
    case 'graph_query': return w('search', 'Searching your notes', 'Searched your notes');
    case 'read_result': return w('file', 'Reading an earlier result', 'Read an earlier result');
    case 'ask_user': return w('info', 'Waiting for your answer', 'Asked you a question');
    case 'open_study': return w('page', `Opening a lesson${a.topic ? ` on ${q(a.topic)}` : ''}`, `Opened a lesson${a.topic ? ` on ${q(a.topic)}` : ''}`);
    case 'make_skill': return w('skill', `Writing a skill${a.title ? `, ${q(a.title)}` : ''}`, `Wrote a skill${a.title ? `, ${q(a.title)}` : ''}`);
    case 'remove_skill': return w('skill', `Removing the ${String(a.name ?? '')} skill`.replace('  ', ' '), `Removed the ${String(a.name ?? '')} skill`.replace('  ', ' '));
    case 'save_tool': return w('tool', 'Saving a tool', 'Saved a tool');
    case 'list_my_tools': return w('tool', 'Listing saved tools', 'Listed saved tools');
    case 'delete_my_tool': return w('tool', 'Deleting a saved tool', 'Deleted a saved tool');
    // Calendar
    case 'calendar_events': return w('info', 'Checking your calendar', 'Checked your calendar');
    case 'calendar_add': return w('info', `Adding ${q(a.title) || 'an event'} to your calendar`, `Added ${q(a.title) || 'an event'} to your calendar`);
    case 'calendar_update': return w('info', 'Changing an event', 'Changed an event');
    case 'calendar_delete': return w('info', 'Deleting an event', 'Deleted an event');
    case 'schedule_task': return w('info', `Scheduling ${q(a.title) || 'it'}`, `Scheduled ${q(a.title) || 'it'}`);
    case 'todo': return [a.add, a.done, a.drop].some((x) => (Array.isArray(x) ? x.length > 0 : !!x)) ? w('info', 'Changing your to-do list', 'Changed your to-do list') : w('info', 'Checking your to-do list', 'Checked your to-do list');
    // Connected services
    case 'gmail_search': return w('search', `Searching your email${sought(a.query)}`, `Searched your email${sought(a.query)}`);
    case 'gmail_read': return w('page', 'Reading an email', 'Read an email');
    case 'drive_search': return w('search', `Searching Google Drive${sought(a.query)}`, `Searched Google Drive${sought(a.query)}`);
    case 'drive_read': return w('file', 'Reading a file from Google Drive', 'Read a file from Google Drive');
    case 'notion_search': return w('search', `Searching Notion${sought(a.query)}`, `Searched Notion${sought(a.query)}`);
    case 'notion_read': return w('page', 'Reading a page in Notion', 'Read a page in Notion');
    case 'slack_channels': return w('search', 'Listing your Slack channels', 'Listed your Slack channels');
    case 'slack_search': return w('search', `Searching Slack${sought(a.query)}`, `Searched Slack${sought(a.query)}`);
    case 'slack_read': return w('page', 'Reading a Slack conversation', 'Read a Slack conversation');
    case 'github_search': return w('search', `Searching GitHub${sought(a.query)}`, `Searched GitHub${sought(a.query)}`);
    case 'github_repo': return w('folder', `Reading ${String(a.repo ?? 'a repository')}`, `Read ${String(a.repo ?? 'a repository')}`);
    case 'github_issue': {
      const it = a.repo && a.number ? `${String(a.repo)} #${String(a.number)}` : 'something on GitHub';
      return w('page', `Reading ${it}`, `Read ${it}`);
    }
    case 'github_activity': return w('history', `Checking what is new in ${String(a.repo ?? 'the repository')}`, `Checked what is new in ${String(a.repo ?? 'the repository')}`);
    // Another program's window. What is typed is never shown: it may be a password.
    case 'list_windows': return w('app', 'Listing open windows', 'Listed open windows');
    case 'control_window': return w('app', 'Asking to use a window', 'Asked to use a window');
    case 'end_control': return w('app', 'Ending window control', 'Ended window control');
    case 'read_window': return w('app', 'Reading the window', 'Read the window');
    case 'click_element':
    case 'click_at': return w('app', 'Clicking', 'Clicked');
    case 'type_into': return w('app', 'Typing', 'Typed');
    case 'press_keys': return w('app', 'Pressing keys', 'Pressed keys');
    case 'scroll_window': return w('app', 'Scrolling', 'Scrolled');
    case 'drag_element':
    case 'drag_at': return w('app', 'Dragging', 'Dragged');
    case 'wait_for': return w('app', 'Waiting for the window', 'Waited for the window');
    case 'undo_last': return w('app', 'Undoing its last change', 'Undid its last change');
    case 'record_workflow': return w('app', 'Recording the steps', 'Recorded the steps');
    case 'replay_workflow': return w('app', 'Repeating the recorded steps', 'Repeated the recorded steps');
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

export function toolWords(name: string, status: string, args?: unknown, code?: string): { icon: ToolIcon; text: string } {
  const a = args && typeof args === 'object' ? (args as Record<string, unknown>) : {};
  const w = words(name, a);
  if (code === 'ask_first') return { icon: w.icon, text: 'Not saved to memory' };
  const text = (status === 'running' ? `${w.now}…` : w.done).replace(/\s+(…)?$/, '$1');
  return { icon: w.icon, text: status === 'error' ? `Couldn’t finish: ${w.now.charAt(0).toLowerCase()}${w.now.slice(1)}` : text };
}
