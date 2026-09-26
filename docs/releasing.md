# Releasing Primnox desktop

Installed copies of Primnox update themselves from the releases on
[Primnox/public](https://github.com/Primnox/public/releases). Each copy asks for
`releases/latest/download/latest.json` when it starts and every six hours, downloads the
installer that file names, checks its signature against the public key built into the
app, and offers **Update ready** in the title bar. Nothing installs until the person says
so.

The first build a tester installs must already have the updater. Every build after that
reaches them on its own.

## Once: the signing key

The updater installs only installers signed with Primnox's key. Whoever holds the private
key can ship code to every installed copy — keep it off shared drives, and out of this
repository.

The pair was generated on 2026-09-26, without a password:
`%USERPROFILE%\.tauri\primnox-updater.key` (private) and `.key.pub` (public, already in
`frontend/src-tauri/tauri.conf.json` at `plugins.updater.pubkey`). Every build since has
that public key, so every installed copy trusts only installers signed with that private key.

1. **Back up `primnox-updater.key`** somewhere only you can read — a password manager's
   file attachment is good. If it is lost, installed copies can never be updated again:
   they accept only installers signed with the key they were built with.

2. In **Primnox/main → Settings → Secrets and variables → Actions**, add
   `TAURI_SIGNING_PRIVATE_KEY` with the contents of `primnox-updater.key`. (No
   `TAURI_SIGNING_PRIVATE_KEY_PASSWORD` — the key has none. If you would rather it had one,
   generate a new pair before any tester installs a build, since installed copies trust the
   public key they shipped with.)

To regenerate: `npx --prefix frontend tauri signer generate -w %USERPROFILE%\.tauri\primnox-updater.key`,
then put the new `.pub` into `tauri.conf.json`.

## Each release

1. Bump the version in all three places to the same
   [semantic version](https://semver.org) — `2.0.1`, or `2.0.1-beta.1` for a pre-release:
   - `frontend/src-tauri/tauri.conf.json` (`version`, the one the updater compares)
   - `frontend/src-tauri/Cargo.toml`
   - `frontend/package.json`

2. Commit, then tag with the notes testers will see under **What's new**:

   ```
   git tag -a v2.0.1 -m "Sign-in works on the first launch" -m "Longer notes, one paragraph each."
   git push origin main v2.0.1
   ```

   A tag without a message gets the commit subjects since the last tag instead.

3. `.github/workflows/build-windows.yml` then builds, signs, writes `latest.json`
   (`scripts/release/update_manifest.py`), uploads both to Primnox/public as a draft, and
   publishes it once every file is up. It stops before building if the tag and
   `tauri.conf.json` disagree, if the public key is missing, or if the signing secret is.

## What testers see

- **Update ready** in the title bar once a new version has downloaded — on the sign-in
  screen too, so a build with broken sign-in can still receive its fix.
- **Settings › About › Updates**: the version, **Check for updates**, and a switch to stop
  automatic checks.
- Installing closes Primnox (the backend first, so the installer can replace its files),
  runs the installer with a progress bar, and opens the new version.

Development builds (`npm run tauri:dev`) never update.
