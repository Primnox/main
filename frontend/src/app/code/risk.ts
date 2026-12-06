/* What a command about to run could do that cannot easily be undone, in a
   sentence, for the approval card. A reading aid, not a guard: the backend's
   rules decide what may run (coding/sessions.py), and a command this misses
   is still asked about. Each pattern names the effect, not the syntax. */

type Risk = { level: 'danger' | 'notice'; text: string };

const RULES: [RegExp, Risk][] = [
  [/\b(format-volume|clear-disk|initialize-disk|diskpart)\b|^\s*format\s+[a-z]:/i, { level: 'danger', text: 'Erases a drive.' }],
  [/\b(iwr|irm|invoke-webrequest|invoke-restmethod|curl|wget)\b[^|]*\|\s*(iex|invoke-expression|sh|bash|python|pwsh|powershell)\b/i,
    { level: 'danger', text: 'Downloads code and runs it straight away.' }],
  [/\bgit\s+push\b[^;&|]*(\s--force\b|\s-f\b|\s--force-with-lease\b|\s\+\S)/i, { level: 'danger', text: 'Overwrites history on the remote repository.' }],
  [/\bgit\s+(reset\s+--hard|clean\s+-[a-z]*f|checkout\s+(--\s+)?\.(\s|$)|restore\s+(--\S+\s+)*\.(\s|$)|stash\s+(drop|clear))/i,
    { level: 'danger', text: 'Throws away changes that are not committed.' }],
  [/\bgit\s+branch\s+-D\b/, { level: 'danger', text: 'Deletes a branch, even if it was never merged.' }],
  [/\b(remove-item|ri|rm|del|erase|rmdir|rd)\b[^;&|]*(\s-r(ecurse)?\b|\s-rf\b|\s\/s\b)/i, { level: 'danger', text: 'Deletes folders and everything in them.' }],
  [/(^|[;&|]\s*)(remove-item|ri|rm|del|erase|rmdir|rd)\b/i, { level: 'danger', text: 'Deletes files.' }],
  [/\b(reg\s+(delete|add)|set-itemproperty\s+-path\s+hk|set-executionpolicy|bcdedit|netsh)\b/i, { level: 'danger', text: 'Changes Windows settings.' }],
  [/\b(stop-process|taskkill|kill|spps)\b/i, { level: 'notice', text: 'Stops running programs.' }],
  [/\b(npm|pnpm|yarn)\s+publish\b|\btwine\s+upload\b|\bcargo\s+publish\b/i, { level: 'notice', text: 'Publishes a package for everyone.' }],
  [/\bgit\s+push\b/i, { level: 'notice', text: 'Sends commits to the remote repository.' }],
];

/* Somewhere outside the project: the drive's root, the home folder, or up. */
const OUTSIDE = /(^|\s)(['"]?)([a-z]:\\|~[\\/]?|\$env:userprofile|\$home|\.\.[\\/])/i;

export function riskOf(command: string): Risk | null {
  for (const [re, risk] of RULES) {
    if (!re.test(command)) continue;
    if (risk.level === 'danger' && /deletes/i.test(risk.text) && OUTSIDE.test(command)) {
      return { level: 'danger', text: `${risk.text.replace(/\.$/, '')}, outside the project folder.` };
    }
    return risk;
  }
  return null;
}
