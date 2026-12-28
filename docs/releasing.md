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

**The pair was made again on 2026-12-19**, without a password: the first one (2026-09-26) was lost, so builds up
to 2.0.0-alpha.1 trust a key nobody holds and can't update themselves. Anyone on those installs 2.0.0-alpha.2 by
hand once; every build from alpha.2 on trusts the new key. Same place as before:
`%USERPROFILE%\.tauri\primnox-updater.key` (private) and `.key.pub` (public, already in
`frontend/src-tauri/tauri.conf.json` at `plugins.updater.pubkey`). Every build since has
that public key, so every installed copy trusts only installers signed with that private key.

**Back up `primnox-updater.key`** somewhere only you can read — a password manager's
file attachment is good. If it is lost, installed copies can never be updated again:
they accept only installers signed with the key they were built with. It has no password.

To regenerate: `npx --prefix frontend tauri signer generate -w %USERPROFILE%\.tauri\primnox-updater.key`,
then put the new `.pub` into `tauri.conf.json`.

## Each release

On a Windows PC. (There was a GitHub workflow for it until 2026-12-11.) Steps 2 and 3, and the manifest of step 4, are one
command, which checks for everything it needs first and publishes nothing:

```
powershell -ExecutionPolicy Bypass -File scripts\release\build.ps1
```

It takes the notes for testers from `scripts/release/notes/<version>.md`.

Without a Windows PC, `.github/workflows/installer.yml` builds the installer on GitHub when a version gets its notes, or by hand
under **Actions › Installer**. It is kept there for a week. It is signed only if the repository has the secret
`TAURI_SIGNING_PRIVATE_KEY`; unsigned, it can be installed and tried, and installed copies won't take it as an update.

By hand:

1. Put the same [version](https://semver.org) in all three places, `2.0.1`, or `2.0.1-beta.1` for one before it, move the
   changelog's **Unreleased** part under it, and commit:
   - `frontend/src-tauri/tauri.conf.json` (`version`, the one the updater compares)
   - `frontend/src-tauri/Cargo.toml`
   - `frontend/package.json`

   Then tag it with the notes testers will see under **What's new**. A tag without a message gets the commit subjects since
   the last one instead.

   ```
   git tag -a v2.0.1 -m "Sign-in works on the first launch" -m "Longer notes, one paragraph each."
   git push origin main v2.0.1
   ```
2. Build the backend, then check that it starts without a console (the packaged app has
   none):

   ```
   cd backend
   ..\backend\venv\Scripts\python.exe -m PyInstaller primnox_backend.spec --clean -y
   ```

   `python scripts/packaged_check.py backend/dist/primnox_backend/primnox_backend.exe` starts it with a folder and ports
   of its own and does what a person does. The backend's output goes to `<home>\logs\backend.log`.
3. Build and sign the installer with the **MSVC** Rust toolchain. On a machine whose
   default is GNU, the link fails with "export ordinal too large".

   ```
   set RUSTUP_TOOLCHAIN=stable-x86_64-pc-windows-msvc
   set TAURI_SIGNING_PRIVATE_KEY=<contents of %USERPROFILE%\.tauri\primnox-updater.key>
   npx --prefix frontend tauri build --config src-tauri/tauri.bundle.conf.json --config src-tauri/tauri.release.conf.json
   ```

   From a git worktree, the installer step (NSIS) can fail with `failed opening file` on
   a file deep in the backend. The path passes Windows' 260-character limit through
   `src-tauri\..\..\`. Pass a config that points `bundle.resources` at the backend's
   absolute path instead. From the main checkout the path is short enough.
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
6. Add a line to the table below, and change the download and what's new pages of the
   website ([The website](../documentation/pages/website.md)).

## Released

| Version | Date | Notes |
|---|---|---|
| 2.0.0-alpha | 2026-09-26 | First tester build, the first with the updater |
| 2.0.0-alpha.1 | 2026-09-27 | Desktop control you can see and stop, fewer loops, `open_item`, Store apps start again |
| 2.0.0-alpha.2 | 2026-12-19 | New signing key; the Desk look, Code redone, remote control, one account with Primnox Web, Admin on the desktop, 150+ fixes |
| 2.0.0-alpha.3 | 2026-12-20 | Signed-in devices, with sign out for any of them; the first update alpha.2 takes by itself |
| 2.0.0-alpha.4 | 2026-12-21 | Native tool calls, several reads per step, caching with every provider, pictures to models that see, designed decks, Python libraries, models load again |
| 2.0.0-alpha.5 | 2026-12-28 | Search, calendar and reminders, Code with Antigravity or Claude Code, three styles, a third of the memory. Built by the Installer workflow from `6d067899` (branch `claude/happy-rubin-dszqw4`), and on Cloudflare (`primnox-downloads`, served by the `downloads` Worker) without the updater's signature: installed copies aren't offered it until it is signed and on Primnox/public |

## What testers see

- **Update ready** in the title bar once a new version has downloaded — on the sign-in
  screen too, so a build with broken sign-in can still receive its fix.
- **Settings › About › Updates**: the version, **Check for updates**, and a switch to stop
  automatic checks.
- Installing closes Primnox (the backend first, so the installer can replace its files),
  runs the installer with a progress bar, and opens the new version.

Development builds (`npm run tauri:dev`) never update.
