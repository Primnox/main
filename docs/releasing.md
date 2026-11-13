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

## Building and publishing by hand

The two releases so far were built on the release machine and published with `gh`, not
by the workflow. The same steps, for when CI is not an option:

1. Bump the version as above and commit.
2. Build the backend, then check that it starts without a console (the packaged app has
   none):

   ```
   cd backend
   ..\backend\venv\Scripts\python.exe -m PyInstaller primnox_backend.spec --clean -y
   ```

   Start `backend\dist\primnox_backend\primnox_backend.exe` with `PRIMNOX2_PORT=4155` and a
   throwaway `PRIMNOX2_HOME`, and check that `/health` answers. The backend's output goes
   to `<home>\logs\backend.log`.
3. Build and sign the installer with the **MSVC** Rust toolchain. On a machine whose
   default is GNU, the link fails with "export ordinal too large".

   ```
   set RUSTUP_TOOLCHAIN=stable-x86_64-pc-windows-msvc
   set TAURI_SIGNING_PRIVATE_KEY=<contents of %USERPROFILE%\.tauri\primnox-updater.key>
   npx --prefix frontend tauri build --config src-tauri/tauri.bundle.conf.json --config src-tauri/tauri.release.conf.json
   ```

   From a git worktree, the installer step (NSIS) can fail with `failed opening file` on
   torch's licence files. The path passes Windows' 260-character limit through
   `src-tauri\..\..\`. Pass a config that points `bundle.resources` at the backend's
   absolute path instead. From the main checkout or CI the path is short enough.
4. Write the manifest, then publish as a draft and only then make it public, so no
   installed copy ever sees a `latest.json` whose installer is still uploading:

   ```
   python scripts/release/update_manifest.py --installer <…>/Primnox_X_x64-setup.exe --version X --tag vX --out latest.json
   gh release create vX --repo Primnox/public --draft --title "Primnox vX" --notes-file notes.md <installer> latest.json
   gh release edit vX --repo Primnox/public --draft=false --latest
   ```

   Never mark it a pre-release: `releases/latest` skips pre-releases, so installed copies
   would not see it.
5. Check that `https://github.com/Primnox/public/releases/latest/download/latest.json`
   names the new version, and that the installer URL in it answers.

## Released

| Version | Date | Notes |
|---|---|---|
| 2.0.0-alpha | 2026-09-26 | First tester build, the first with the updater |
| 2.0.0-alpha.1 | 2026-09-27 | Desktop control you can see and stop, fewer loops, `open_item`, Store apps start again |

## What testers see

- **Update ready** in the title bar once a new version has downloaded — on the sign-in
  screen too, so a build with broken sign-in can still receive its fix.
- **Settings › About › Updates**: the version, **Check for updates**, and a switch to stop
  automatic checks.
- Installing closes Primnox (the backend first, so the installer can replace its files),
  runs the installer with a progress bar, and opens the new version.

Development builds (`npm run tauri:dev`) never update.

## The beta builds

From 2.0.0-beta.1 the installer carries no local models: `backend/requirements.txt`
has no PyTorch or transformers, `primnox_backend.spec` collects them only when they
are installed, and the release workflow no longer fetches the PII model. Whisper
(faster-whisper, no PyTorch) is in, and downloads its weights on the first
recording. To build with the local models again, install
`backend/requirements-local-models.txt` and run `python fetch_pii_model.py` before
PyInstaller.

Tag notes for each release are kept in `docs/release-notes/` (for example
`git tag -a v2.0.0-beta.1 -F docs/release-notes/v2.0.0-beta.1.md`).
