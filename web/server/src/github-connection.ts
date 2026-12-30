/* GitHub App installation → an authed GitHubClient for a user's repo.

   Custody of the App private key lives here (CRS/1.0-W §3.5, §8). The client
   never sees it. `github_connection` stores only the installation id + repo
   metadata; the short-lived installation token is minted per use.

   First-run repo provisioning (§3.5 "or lets Primnox create") uses the App's
   user-to-server OAuth: the browser sends the `code` from the install+authorize
   redirect, we exchange it for a user token ONCE to create the private
   `primnox-data` repo in the user's own account and attach it to the
   installation, then discard it. Every ongoing write uses the installation
   token. */

import { createAppAuth } from '@octokit/auth-app';
import { Octokit } from '@octokit/rest';
import { config } from './config.js';
import { pool } from './db.js';
import { OctokitGitHubClient, type GitHubClient } from './github.js';

const DATA_REPO = 'primnox-data';

/** A refusal in words the person may read as they are. Any other error here is GitHub's or the server's own, and
    was sent to the page too: "GitHub App is not configured on the server", or a whole Octokit message. */
export class Refused extends Error {}

/** The encrypted copy goes to a private repository or nowhere, as from the desktop app (account/backup.py). In a public
    one anybody can fetch vault/, and an account without a passphrase of its own opens with the app's built-in one:
    its chats and its model keys. `private` missing counts as public. */
function mustBePrivate(repo: { full_name: string; private?: boolean }, then: string): void {
  if (repo.private !== true) {
    throw new Refused(`${repo.full_name} is public. Primnox only backs up to a private repository: make it private on GitHub, ${then}`);
  }
}

export interface ConnectionRow {
  installation_id: string;
  repo_id: string | null;
  repo_full_name: string | null;
  status: string;
}

export async function getConnection(userId: string): Promise<ConnectionRow | null> {
  const { rows } = await pool.query<ConnectionRow>(
    `SELECT installation_id, repo_id, repo_full_name, status
       FROM github_connection WHERE user_id = $1`,
    [userId],
  );
  return rows[0] ?? null;
}

/** Mint an installation token and confirm the single repo the App can see. */
export async function resolveInstallation(installationId: string, repoId: number): Promise<{
  token: string;
  repoFullName: string;
  repoId: number;
}> {
  if (!config.githubAppId || !config.githubAppPrivateKey) {
    throw new Error('GitHub App is not configured on the server');
  }
  const auth = createAppAuth({
    appId: config.githubAppId,
    privateKey: config.githubAppPrivateKey,
  });
  // For the one repository that was connected, not everything the installation covers: an
  // "all repositories" install listed its repositories here and the first one was written to.
  const { token } = await auth({ type: 'installation', installationId: Number(installationId), repositoryIds: [repoId] });

  const kit = new Octokit({ auth: token });
  const { data } = await kit.apps.listReposAccessibleToInstallation({ per_page: 2 });
  const repo = data.repositories.find((r) => r.id === repoId);
  if (!repo) throw new Error('the installation grants access to no repository');
  // Asked at every sync, not only at connect: making a repository public is one click on GitHub.
  mustBePrivate(repo, 'and the backup carries on by itself.');
  return { token, repoFullName: repo.full_name, repoId: repo.id };
}

/** Exchange an install+authorize `code` for a user-to-server token. Used once,
    at connect, to create + attach the data repo. Not persisted. */
async function exchangeUserCode(code: string): Promise<string> {
  if (!config.githubAppClientId || !config.githubAppClientSecret) {
    throw new Error('GitHub App OAuth is not configured on the server');
  }
  const res = await fetch('https://github.com/login/oauth/access_token', {
    method: 'POST',
    headers: { 'content-type': 'application/json', accept: 'application/json' },
    body: JSON.stringify({
      client_id: config.githubAppClientId,
      client_secret: config.githubAppClientSecret,
      code,
    }),
  });
  const body = (await res.json().catch(() => ({}))) as {
    access_token?: string;
    error?: string;
    error_description?: string;
  };
  // GitHub answers 200 to a code that was used already or is more than ten minutes old.
  if (body.error === 'bad_verification_code') {
    throw new Refused('GitHub’s sign-in took too long or was already used. Connect GitHub again from Settings.');
  }
  if (!res.ok || !body.access_token) {
    throw new Error(body.error_description ?? body.error ?? `code exchange failed (${res.status})`);
  }
  return body.access_token;
}

/** Said to the person as it is. */
export const NOT_YOUR_INSTALLATION =
  'That GitHub installation isn’t one your GitHub account can use. Connect GitHub again from Settings.';

/** The installation of this app to use, out of those GitHub says the person can use.

    `asked` comes from the request, and installation ids are small sequential numbers: taken as
    given, anybody could name somebody else's, and this server (which holds the App key) would
    write their events and vault files into that person's repository. Migration 0011 closed the
    same hole on the REST side. So GitHub is asked, as the person, and an id it doesn't list
    is refused. */
export function pickInstallation(
  theirs: { id: number; app_id: number }[],
  appId: string,
  asked: string | undefined,
): string {
  const ours = theirs.filter((i) => String(i.app_id) === appId);
  if (asked) {
    if (!ours.some((i) => String(i.id) === asked)) throw new Refused(NOT_YOUR_INSTALLATION);
    return asked;
  }
  if (!ours[0]) throw new Refused('Primnox isn’t installed on your GitHub account yet. Connect GitHub again and accept the install.');
  return String(ours[0].id);
}

/** First-run: create the user's private `primnox-data` repo if absent and make
    sure the installation can see it. `installationId` is optional — when the
    connect flow came through `/login/oauth/authorize` without an install step,
    it's derived from the user's installations; given, it must be one of them.
    Returns what `github_connection` needs. */
export async function bootstrapUserRepo(
  code: string,
  installationId?: string,
): Promise<{ repoFullName: string; repoId: number; installationId: string }> {
  const userToken = await exchangeUserCode(code);
  const asUser = new Octokit({ auth: userToken });

  const { data: me } = await asUser.users.getAuthenticated();
  const owner = me.login;

  const theirs = await asUser.paginate(asUser.apps.listInstallationsForAuthenticatedUser, { per_page: 100 });
  const installId = pickInstallation(theirs, String(config.githubAppId), installationId);

  let repo: { id: number; full_name: string; private?: boolean };
  try {
    repo = (await asUser.repos.get({ owner, repo: DATA_REPO })).data;
  } catch (e) {
    if ((e as { status?: number }).status !== 404) throw e;
    repo = (
      await asUser.repos.createForAuthenticatedUser({
        name: DATA_REPO,
        private: true,
        auto_init: true,
        description: 'Encrypted Primnox data. Payloads are AES-256-GCM ciphertext.',
      })
    ).data;
  }
  mustBePrivate(repo, 'then connect again.');
  const { id: repoId, full_name: repoFullName } = repo;

  // If the install is scoped to selected repos and doesn't already include this
  // one, attach it. A no-op / 4xx when the install covers all repos — ignore.
  await asUser.apps
    .addRepoToInstallationForAuthenticatedUser({
      installation_id: Number(installId),
      repository_id: repoId,
    })
    .catch(() => undefined);

  return { repoFullName, repoId, installationId: installId };
}

/** A GitHubClient for the user's connected repo, or null if not connected. */
export async function githubClientFor(userId: string): Promise<GitHubClient | null> {
  const conn = await getConnection(userId);
  if (!conn || conn.status !== 'connected' || !conn.repo_full_name || !conn.repo_id) return null;

  const { token, repoFullName } = await resolveInstallation(conn.installation_id, Number(conn.repo_id));
  const [owner, repo] = repoFullName.split('/');
  if (!owner || !repo) return null;
  return new OctokitGitHubClient({ token, owner, repo });
}
