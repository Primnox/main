import type { CodeGitStatus } from '../../lib/crs';
import { COMMANDS } from './CodeComposer';

/* What a new session offers to do first, from what is true of the folder.

   The same three suggestions everywhere ("review my uncommitted changes" in a
   folder with none) read as filler, and the person learns to look past them.
   Each idea here is shown because of something the folder shows: changes to
   review or commit, a branch ahead of its remote, tests to run, no PRIMNOX.md
   yet. Always at most four, the most useful first. */

export type StartIdea = { key: string; label: string; why?: string; prompt: string };

export type FolderFacts = {
  git: CodeGitStatus | null;
  /** The project's instructions file, or null when it has none. */
  instructions: string | null;
  /** Whether any file in the folder looks like a test. */
  hasTests: boolean;
};

const promptOf = (name: string) => COMMANDS.find((c) => c.name === name)?.prompt ?? '';
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

export function startIdeas({ git, instructions, hasTests }: FolderFacts): StartIdea[] {
  const ideas: StartIdea[] = [];
  const repo = git && git.repo ? git : null;
  const changed = repo ? repo.files.length : 0;

  if (changed) {
    const where = repo?.branch ? ` on ${repo.branch}` : '';
    const count = repo?.truncated ? `${changed}+ files` : plural(changed, 'file');
    ideas.push({ key: 'review', label: 'Review my uncommitted changes', why: `${count} changed${where}`, prompt: promptOf('review') });
    ideas.push({ key: 'commit', label: 'Commit the changes with a good message', why: 'Drafts the message from the diff', prompt: promptOf('commit') });
  }
  if (repo && repo.ahead > 0 && !changed) {
    ideas.push({
      key: 'pr',
      label: 'Describe this branch for a pull request',
      why: `${plural(repo.ahead, 'commit')} not pushed yet`,
      prompt: 'Read the commits on this branch that are not on its remote (git log @{u}..HEAD, or against the default branch) and write a pull request title and description: what changed, why, and how to check it. Do not push.',
    });
  }
  if (hasTests) ideas.push({ key: 'test', label: 'Run the tests and fix what fails', prompt: promptOf('test') });
  if (!instructions) {
    ideas.push({ key: 'init', label: 'Get to know this project', why: 'Notes how it works in PRIMNOX.md, so every session starts knowing', prompt: promptOf('init') });
  }
  ideas.push({ key: 'explain', label: 'Explain this project to me', why: 'What it does, and where everything is', prompt: promptOf('explain') });
  return ideas.slice(0, 4);
}
