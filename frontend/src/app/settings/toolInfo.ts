/* How the Tools page names a tool for a person.
 *
 * A tool's own description is written for the model ("Use it before…", "Do NOT
 * use it for…"), so the page shows a plain name and one line instead, and keeps
 * the tool's real name small beside it. A tool not listed here (one the user
 * saved, or a new one) falls back to its own first sentence. */

export type ToolArea =
  | 'Artifacts'
  | 'Your files'
  | 'Code'
  | 'Web'
  | 'Memory'
  | 'Calendar'
  | 'Connected apps'
  | 'Sandbox'
  | 'Workspaces'
  | 'Conversation';

export const AREA_ORDER: ToolArea[] = [
  'Artifacts',
  'Your files',
  'Code',
  'Web',
  'Memory',
  'Calendar',
  'Connected apps',
  'Sandbox',
  'Workspaces',
  'Conversation',
];

type Info = { label: string; about: string; area: ToolArea };

const T: Record<string, Info> = {
  artifact_create: { area: 'Artifacts', label: 'Make an artifact', about: 'Makes a page, document, diagram or file of code that opens beside the chat.' },
  artifact_read: { area: 'Artifacts', label: 'Read an artifact', about: 'Reads back an artifact it made, before changing it.' },
  artifact_update: { area: 'Artifacts', label: 'Change an artifact', about: 'Edits an artifact it made, as a new version you can undo.' },

  list_folder: { area: 'Your files', label: 'List a folder', about: 'Lists what is in Desktop, Documents, Downloads and your other personal folders.' },
  read_file: { area: 'Your files', label: 'Read a file', about: 'Reads a file in your personal folders: text, spreadsheets, PDFs and more.' },
  search_files: { area: 'Your files', label: 'Search your files', about: 'Finds files by name or by the words inside them.' },
  change_files: { area: 'Your files', label: 'Change files', about: 'Moves, renames, copies or deletes files, as one plan you approve. Deletions go to the Recycle Bin.' },
  search_assets: { area: 'Your files', label: 'Search what you gave it', about: 'Finds documents you uploaded or attached by their words.' },
  read_asset: { area: 'Your files', label: 'Read an upload', about: 'Reads the text of one document you uploaded.' },
  render_slide_json: { area: 'Your files', label: 'Make a slide deck', about: 'Builds a PowerPoint file from a layout.' },
  system_info: { area: 'Your files', label: 'Check this computer', about: 'Reads memory, CPU, free disk space, battery and running programs.' },

  code_list: { area: 'Code', label: 'List project files', about: 'Lists a folder of the project, or finds files by pattern.' },
  code_read: { area: 'Code', label: 'Read a project file', about: 'Reads a file in the project, with line numbers.' },
  code_search: { area: 'Code', label: 'Search the project', about: 'Searches the project’s files for text.' },
  code_edit: { area: 'Code', label: 'Edit a project file', about: 'Changes part of a file in the project.' },
  code_write: { area: 'Code', label: 'Write a project file', about: 'Creates a file in the project, or replaces one.' },
  code_run: { area: 'Code', label: 'Run a command', about: 'Runs a command in the project folder: tests, builds, git. Dev servers keep running in the background.' },
  code_agent: { area: 'Code', label: 'Run helpers', about: 'Up to three read-only helpers search and read the project at once and report back.' },
  code_add_folder: { area: 'Code', label: 'Ask for another folder', about: 'Asks you to add a folder outside the project to the session, so it can read and change files there too. It asks every time.' },
  code_batch: { area: 'Code', label: 'Split a big change into parts', about: 'Starts a session for each part, each in its own copy of the project. You see the parts first, and merge each one yourself.' },
  code_check: { area: 'Code', label: 'Check the project', about: "Runs the check you set for the folder (lint, types or tests) after it changes files, and fixes what it reports." },
  code_output: { area: 'Code', label: 'Check a background command', about: 'Reads what a dev server or watcher printed since it last looked.' },
  code_stop: { area: 'Code', label: 'Stop a background command', about: 'Stops a dev server or watcher it started.' },
  code_map: { area: 'Code', label: 'Map the project', about: 'Lists what the project’s files define.' },
  code_schedule: { area: 'Code', label: 'Schedule a request', about: 'Runs a request again later in the session: every so often, or when files change.' },
  code_plan: { area: 'Code', label: 'Show its plan', about: 'Shows the steps it will take, and ticks them off as it goes.' },
  code_browser: { area: 'Code', label: 'Open the built-in browser', about: 'Opens a page beside the session, where you can see it too, and looks at the ones it built.' },
  code_page: { area: 'Code', label: 'Use the page in the built-in browser', about: 'Clicks, types and reads on the page beside the session while you watch. On other people’s sites it asks you before it clicks or types.' },
  graph_query: { area: 'Code', label: 'Search the code map', about: 'Looks up files, symbols and how a system fits together.' },

  web_search: { area: 'Web', label: 'Search the web', about: 'Searches the web for anything current.' },
  fetch_url: { area: 'Web', label: 'Open a link', about: 'Reads a web page, PDF or feed.' },
  look_at_page: { area: 'Web', label: 'Look at a page', about: 'Opens a web page in a small browser that can’t reach your files, and shows a picture of it.' },

  remember: { area: 'Memory', label: 'Remember', about: 'Saves something lasting about you, like a preference or a name.' },
  recall_memory: { area: 'Memory', label: 'Recall', about: 'Looks up what it remembers about you.' },
  forget_memory: { area: 'Memory', label: 'Forget', about: 'Removes something it remembered, when you ask.' },
  recall_conversation: { area: 'Memory', label: 'Recall this chat', about: 'Looks back over what this chat has settled.' },
  session_note: { area: 'Memory', label: 'Take a note', about: 'Keeps track of goals and open questions for the task at hand.' },

  todo: { area: 'Calendar', label: 'Your to-do list', about: 'Puts things on your to-do list, and takes off what is done or no longer needed.' },
  calendar_events: { area: 'Calendar', label: 'Read your calendar', about: 'Lists events in a date range, including Google Calendar if connected.' },
  calendar_add: { area: 'Calendar', label: 'Add an event', about: 'Adds an event to the Primnox calendar.' },
  calendar_update: { area: 'Calendar', label: 'Change an event', about: 'Moves or edits an event in the Primnox calendar.' },
  schedule_task: { area: 'Calendar', label: 'Do something later', about: 'Has Primnox do something by itself at a time, once or every day. It always asks you first.' },
  calendar_delete: { area: 'Calendar', label: 'Delete an event', about: 'Deletes a Primnox calendar event, after asking you.' },

  github_search: { area: 'Connected apps', label: 'Search GitHub', about: 'Finds repositories, issues, pull requests and code.' },
  github_repo: { area: 'Connected apps', label: 'Read a repository', about: 'Reads a repository’s files and README.' },
  github_issue: { area: 'Connected apps', label: 'Read an issue or pull request', about: 'Reads one in full, with its comments.' },
  github_activity: { area: 'Connected apps', label: 'Recent GitHub activity', about: 'Lists recent issues, pull requests, commits or releases.' },
  gmail_search: { area: 'Connected apps', label: 'Search Gmail', about: 'Finds emails by sender, subject or words.' },
  gmail_read: { area: 'Connected apps', label: 'Read an email', about: 'Reads one email in full.' },
  drive_search: { area: 'Connected apps', label: 'Search Google Drive', about: 'Finds files by name and content.' },
  drive_read: { area: 'Connected apps', label: 'Read a Drive file', about: 'Reads Docs, Sheets and Slides as text.' },
  notion_search: { area: 'Connected apps', label: 'Search Notion', about: 'Finds pages and databases shared with Primnox.' },
  notion_read: { area: 'Connected apps', label: 'Read a Notion page', about: 'Reads a page or a database’s rows.' },
  slack_channels: { area: 'Connected apps', label: 'List Slack channels', about: 'Lists the channels the connection can see.' },
  slack_read: { area: 'Connected apps', label: 'Read a Slack channel', about: 'Reads recent messages, or one thread.' },
  slack_search: { area: 'Connected apps', label: 'Search Slack', about: 'Searches messages across channels.' },

  run_python: { area: 'Sandbox', label: 'Run Python', about: 'Runs Python in a sandbox that can’t see your files.' },
  run_node: { area: 'Sandbox', label: 'Run JavaScript', about: 'Runs JavaScript with Node in a sandbox.' },
  run_shell: { area: 'Sandbox', label: 'Run a sandbox command', about: 'Runs a command in the sandbox, away from your folders.' },
  save_tool: { area: 'Sandbox', label: 'Save a tool', about: 'Keeps a working script as a tool for later chats.' },
  list_my_tools: { area: 'Sandbox', label: 'List saved tools', about: 'Lists the tools it has saved.' },
  delete_my_tool: { area: 'Sandbox', label: 'Delete a saved tool', about: 'Deletes a tool it saved.' },
  read_skill: { area: 'Sandbox', label: 'Read a skill', about: 'Reads a skill’s instructions.' },
  find_skill: { area: 'Sandbox', label: 'Find a skill', about: 'Looks in known collections, or behind a GitHub link you gave it, for a skill Primnox doesn’t have yet.' },
  install_skill: { area: 'Sandbox', label: 'Add a skill', about: 'Adds a skill it found, after you read it and agree. Its scripts run only in a Code session, and ask each time.' },
  remove_skill: { area: 'Sandbox', label: 'Remove a skill', about: 'Removes a skill you made or added.' },
  make_skill: { area: 'Sandbox', label: 'Keep a new skill', about: 'Keeps a skill it wrote for you, after you read it and agree.' },

  create_workspace: { area: 'Workspaces', label: 'Make a workspace', about: 'Starts a versioned workspace for a larger piece of work.' },
  read_workspace: { area: 'Workspaces', label: 'Read a workspace', about: 'Reads back a workspace it made.' },
  update_workspace: { area: 'Workspaces', label: 'Change a workspace', about: 'Edits part of a workspace, as a new version.' },
  run_workspace_script: { area: 'Workspaces', label: 'Run a workspace script', about: 'Runs a script stored in a workspace, in the sandbox.' },

  ask_user: { area: 'Conversation', label: 'Ask you a question', about: 'Asks when it needs something only you know.' },
  read_result: { area: 'Conversation', label: 'Re-read a result', about: 'Reads back the full output of an earlier step.' },
};

/** Where a tool sits in its group: the order above, then by name. */
export const toolRank = (name: string) => {
  const i = Object.keys(T).indexOf(name);
  return i < 0 ? Number.MAX_SAFE_INTEGER : i;
};

const firstSentence = (text: string) => {
  const m = /^(.+?[.!?])(\s|$)/.exec(text.trim());
  return (m ? m[1] : text).slice(0, 160);
};

const humanize = (name: string) => {
  const s = name.replace(/[_-]+/g, ' ').trim();
  return s.charAt(0).toUpperCase() + s.slice(1);
};

export function toolInfo(name: string, description = '', group?: string | null): Info {
  const known = T[name];
  if (known) return known;
  return {
    label: humanize(name),
    about: firstSentence(description),
    area: group && group !== 'builtin' ? 'Connected apps' : 'Sandbox',
  };
}
