/* What /review asks for, by what it reviews: the choice Codex offers.
 *
 * Every review is read-only and comes back as findings ranked by how much
 * they matter, each with the file and line, so the person can act on them. */

export type ReviewTarget =
  | { kind: 'uncommitted' }
  | { kind: 'base'; branch: string }
  | { kind: 'commit'; sha: string; subject?: string }
  | { kind: 'custom'; instructions: string };

const HOW =
  'Look for bugs, missed cases, security problems and anything that would break. ' +
  'For each finding give a priority (P0 must fix before merging, P1 should fix, P2 worth fixing, P3 a nit), ' +
  'the file and line, and why it matters. List the most serious first, and say plainly if you find nothing. ' +
  'Do not change any files.';

/** A ref as it may be passed to git on one line: no spaces, no leading dash. */
const safeRef = (ref: string) => ref.trim().replace(/[^\w./@^~-]/g, '').replace(/^-+/, '');

export function reviewPrompt(t: ReviewTarget): string {
  switch (t.kind) {
    case 'uncommitted':
      return `Review the uncommitted changes in this repository: staged, unstaged and new files (git status, git diff, git diff --staged). ${HOW}`;
    case 'base': {
      const b = safeRef(t.branch);
      return `Review the changes this branch makes against ${b}, as a pull request would show them: find where it left ${b} (git merge-base HEAD ${b}) and review git diff from there to the working tree. ${HOW}`;
    }
    case 'commit': {
      const sha = safeRef(t.sha);
      return `Review commit ${sha.slice(0, 12)}${t.subject ? ` ("${t.subject.replace(/"/g, "'")}")` : ''}: read it with git show ${sha}. ${HOW}`;
    }
    case 'custom':
      return `Review this project's code with these instructions: ${t.instructions.trim()}\n\n${HOW}`;
  }
}

/** The branch a pull request would most likely go into, among these. */
export function likelyBase(branches: string[], current: string | null): string | null {
  const others = branches.filter((b) => b !== current);
  return others.find((b) => b === 'main') ?? others.find((b) => b === 'master') ?? others.find((b) => b === 'develop') ?? others[0] ?? null;
}
