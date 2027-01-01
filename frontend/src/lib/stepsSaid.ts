/* A reply's steps in one sentence: "Searched the web 3 times, read 2 pages, 1 more step". Only what was done is
 * counted; what didn't finish is said as that, and what memory left to the person as not saved. */
type Step = { name: string; status: string; code?: string };

const times = (n: number) => (n === 1 ? '' : n === 2 ? ' twice' : ` ${n} times`);
const some = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`;

const GROUPS: { names: string[]; say: (n: number) => string }[] = [
  { names: ['web_search'], say: (n) => `searched the web${times(n)}` },
  { names: ['fetch_url', 'look_at_page', 'read_page'], say: (n) => `read ${some(n, 'page')}` },
  { names: ['read_file', 'read_asset'], say: (n) => `read ${some(n, 'file')}` },
  { names: ['search_files', 'search_assets'], say: (n) => `searched your files${times(n)}` },
  { names: ['run_python', 'run_node', 'run_shell'], say: (n) => `ran code${times(n)}` },
  { names: ['recall_memory'], say: (n) => `checked memory${times(n)}` },
];

export function stepsSaid(steps: Step[]): string {
  const done = steps.filter((s) => s.status !== 'error');
  const asks = steps.filter((s) => s.code === 'ask_first').length;
  const failed = steps.length - done.length - asks;
  const parts: string[] = [];
  let left = done.length;
  for (const g of GROUPS) {
    const n = done.filter((s) => g.names.includes(s.name)).length;
    if (!n) continue;
    parts.push(g.say(n));
    left -= n;
  }
  if (left) parts.push(parts.length ? `${left} more step${left === 1 ? '' : 's'}` : `did ${some(left, 'step')}`);
  if (failed) parts.push(`${failed} didn’t finish`);
  if (asks) parts.push(`${asks} not saved`);
  const said = parts.join(', ');
  return said.charAt(0).toUpperCase() + said.slice(1);
}
