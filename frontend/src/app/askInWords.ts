/* An approval in a chat, in words: its heading was the tool's own name ("schedule_task", "run_python"). */
import type { PermissionRequest } from '@primnox/ui';
import { toolInfo } from './settings/toolInfo';

const TOOL = /^[a-z][a-z0-9]*(_[a-z0-9]+)+$/;

export function askInWords(p: PermissionRequest): PermissionRequest {
  if (!TOOL.test(p.action)) return p;
  // "Allow once" of something for every morning is the wrong question.
  const options = p.action !== 'schedule_task' ? p.options : p.options.map((o) => ({ ...o, label: o.id === 'allow_once' ? 'Yes, do it' : o.id === 'deny' ? 'No' : o.label }));
  return { ...p, action: toolInfo(p.action).label, options };
}
