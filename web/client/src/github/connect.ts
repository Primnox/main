/* GitHub App connect flow (CRS/1.0-W §3.5, §8).

   1. `beginInstall()` sends the browser to GitHub's install+authorize entry
      (`/login/oauth/authorize?client_id=…`), with a CSRF `state` in
      sessionStorage. This one URL works whether or not the App is already
      installed: a first-timer gets "Install & Authorize", a returning user
      just re-authorizes.
   2. GitHub redirects back to the SPA with `?code=…&state=…` (plus
      `installation_id` when an install happened in the same step).
   3. `completeInstall()` verifies `state` and POSTs the `code` to Render,
      which exchanges it once to create/find the user's private primnox-data
      repo (§3.5) and record the installation. The user token is never stored;
      ongoing writes use the installation token.

   The App private key and every token stay on Render (§3.5). The browser only
   ever holds a short-lived authorization code. */

const STATE_KEY = 'primnox-web/github-oauth-state';

export interface GitHubConnectDeps {
  renderApiBase: string;
  accessToken: () => Promise<string>;
}

export function beginInstall(clientId: string): void {
  const state = crypto.randomUUID();
  sessionStorage.setItem(STATE_KEY, state);
  const url = new URL('https://github.com/login/oauth/authorize');
  url.searchParams.set('client_id', clientId);
  url.searchParams.set('state', state);
  window.location.assign(url.toString());
}

export interface InstallCallback {
  /** user-to-server OAuth code — the server exchanges it once to create the
      user's primnox-data repo and find the installation (§3.5). */
  code: string | null;
  /** present only when an install happened in the same step; the server
      derives it from the user token otherwise. */
  installationId: string | null;
  setupAction: string | null;
}

/* Both flows come back to the same URL carrying `?code=`: Supabase's GitHub
   *sign-in* (PKCE) and this App *install+authorize*. supabase-js is created
   with detectSessionInUrl, so whichever runs first consumes the code — and it
   is always Supabase, because the client is constructed before any effect. So
   this is captured at module load, before the Supabase client exists, and only
   when `state` matches the one we stashed. Ours is then stripped from the URL,
   leaving a genuine Supabase callback untouched.

   Capturing once also makes the read idempotent, which StrictMode's
   double-invoked effects need: the second pass used to find the sessionStorage
   state already consumed and report a spurious mismatch. */
let captured: InstallCallback | null = null;
let capturedError: string | null = null;

export function captureInstallCallback(loc: Location = window.location): void {
  const p = new URLSearchParams(loc.search);
  const code = p.get('code');
  const installationId = p.get('installation_id');
  if (!code && !installationId) return;

  const state = p.get('state');
  const expected = sessionStorage.getItem(STATE_KEY);
  // No stashed state means this is not our redirect — most likely Supabase's
  // own OAuth callback. Leave the URL alone and let it have the code.
  if (!expected) return;
  sessionStorage.removeItem(STATE_KEY);

  if (!state || state !== expected) {
    capturedError = 'GitHub state mismatch — not completing the connection';
  } else {
    captured = { code, installationId, setupAction: p.get('setup_action') };
  }

  // Ours either way: take the params off the URL so Supabase does not try to
  // exchange a GitHub App code as a Supabase PKCE code.
  for (const k of ['code', 'state', 'installation_id', 'setup_action']) p.delete(k);
  const q = p.toString();
  window.history.replaceState({}, '', loc.pathname + (q ? `?${q}` : '') + loc.hash);
}

/** The captured callback, if this page load was our GitHub redirect. */
export function readInstallCallback(): InstallCallback | null {
  if (capturedError) {
    const e = capturedError;
    capturedError = null;
    throw new Error(e);
  }
  return captured;
}

/** Consume it, so a re-render does not POST the same code twice. */
export function clearInstallCallback(): void {
  captured = null;
}

export async function completeInstall(
  deps: GitHubConnectDeps,
  cb: InstallCallback,
): Promise<{ repoFullName: string }> {
  const res = await fetch(`${deps.renderApiBase}/github/connect`, {
    method: 'POST',
    headers: {
      'content-type': 'application/json',
      authorization: `Bearer ${await deps.accessToken()}`,
    },
    body: JSON.stringify({
      ...(cb.code ? { code: cb.code } : {}),
      ...(cb.installationId ? { installation_id: cb.installationId } : {}),
    }),
  });
  const body = (await res.json().catch(() => ({}))) as { repo_full_name?: string; error?: string };
  if (!res.ok) throw new Error(body.error ?? `connect failed (${res.status})`);
  return { repoFullName: body.repo_full_name ?? '' };
}

export async function githubStatus(
  deps: GitHubConnectDeps,
): Promise<{ status: string; repoFullName: string | null }> {
  const res = await fetch(`${deps.renderApiBase}/github/status`, {
    headers: { authorization: `Bearer ${await deps.accessToken()}` },
  });
  const body = (await res.json().catch(() => ({}))) as {
    status?: string;
    repo_full_name?: string | null;
  };
  return { status: body.status ?? 'disconnected', repoFullName: body.repo_full_name ?? null };
}

export async function disconnectGitHub(deps: GitHubConnectDeps): Promise<void> {
  await fetch(`${deps.renderApiBase}/github/disconnect`, {
    method: 'POST',
    headers: { authorization: `Bearer ${await deps.accessToken()}` },
  });
}
