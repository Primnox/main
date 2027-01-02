# Releasing Primnox desktop

Every release goes to two places, and installed copies ask them in this order:

| | `latest.json` | The installer |
|---|---|---|
| 1. Cloudflare | `https://downloads.primnox.workers.dev/latest.json` | `/releases/vX/Primnox_X_x64-setup.exe` there |
| 2. GitHub | [Primnox/public](https://github.com/Primnox/public/releases), `releases/latest/download/latest.json` | in the same release |

Each copy asks when it starts, every hour and when somebody comes back to it, downloads the installer that file
names, checks its signature against the public key built into the app, and offers
**Update ready** in the title bar. Nothing installs until the person says so. The second
place is asked when the first doesn't answer, answers with something else, or its
installer can't be fetched or fails the check (`frontend/src-tauri/src/updater.rs`). It is
not asked when the first says that there is nothing newer, so a release that reached only
GitHub is not found by copies that ask Cloudflare: both, every time. Builds up to
2.0.0-alpha.4 ask GitHub alone.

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

### Signing an installer that GitHub built

`.github/workflows/installer.yml` builds without the key. Two ways to sign what it built, once you have installed and tried it.

**On the PC that has the key.** The key stays there. In a Command Prompt, in the folder with the installer (needs Node):

```
npx @tauri-apps/cli@2.13.1 signer sign -f "%USERPROFILE%\.tauri\primnox-updater.key" --password= Primnox_X_x64-setup.exe
```

It writes `Primnox_X_x64-setup.exe.sig` beside it. That file is no secret: it goes into `latest.json`. Then, with the backend's
venv, see that installed copies will take it, and go on with step 4 below:

```
python scripts/release/check_signature.py <...>\Primnox_X_x64-setup.exe
```

**On GitHub, from any device.** GitHub then keeps the key, and signs with it when you say yes. Once:

1. In this repository, **Settings › Environments › New environment**, named `signing`.
2. **Required reviewers**: yourself, with **Prevent self-review** off. Then every signing waits until you say yes to it, and
   no run can read the key before that. This is what protects the key: anybody who can push a branch can change what a run
   does. Do it before the first signing, as GitHub makes a missing environment by itself, without a reviewer. And say yes
   only to a run that you started.
3. **Environment secrets › Add environment secret**, named `TAURI_SIGNING_PRIVATE_KEY`, with what is in
   `primnox-updater.key` (one long line). Not under **Secrets and variables › Actions**: there every run could read it.

GitHub never shows it again, to anybody, so this is no backup.

Each time: **Actions › Installer › Run workflow**, with the number at the end of the address of the run that built the
installer, the one you tried. It asks you, signs that file, holds the signature against the public key in the app
(`scripts/release/check_signature.py`), and leaves **Primnox-signed**: the installer, its `.sig` and the two `latest.json`. It
publishes nothing. Go on with step 5 below.

**Back up `primnox-updater.key`** somewhere only you can read — a password manager's
file attachment is good. If it is lost, installed copies can never be updated again:
they accept only installers signed with the key they were built with. It has no password.

To regenerate: `npx --prefix frontend tauri signer generate -w %USERPROFILE%\.tauri\primnox-updater.key`,
then put the new `.pub` into `tauri.conf.json`.

## Once: the downloads on Cloudflare

A public R2 bucket, `primnox-downloads`, and a small Worker in front of it that only gives
files out (`web/downloads/`; its tests: `npm install && npm test` there). It serves
`latest.json`, `releases/` and `models/`, and nothing else that may lie in the bucket.
**Put only installers and models there: everyone can read it.** Chat attachments have a
private bucket of their own. The address is built into every installed copy, so the Worker
stays named `downloads` and the account's workers.dev name stays `primnox`.

After a change to the Worker: `npx wrangler deploy` in `web/downloads/`.

The Worker also gives out `google96b3c80a3c3f2ae6.html`, which tells Google Search Console that the address is ours. Chrome
warns about a download Google has seen too rarely, and only there can a review be asked for, under **Security issues**.
[Google's page](https://transparencyreport.google.com/safe-browsing/search?url=downloads.primnox.workers.dev) says whether
the address is flagged: "not commonly downloaded" on 2026-12-30.

To upload, a PC needs [rclone](https://rclone.org) once (Cloudflare's own tools stop at
about 300 MB, and the installer is larger):

1. In Cloudflare, **R2 › Manage R2 API tokens**, make a token with **Object Read & Write**
   for the bucket `primnox-downloads` alone.
2. Run `rclone config`: a new remote named `primnox`, type `s3`, provider `Cloudflare`,
   the token's two keys, and the endpoint shown beside them. For **no_check_bucket** say
   `true`. The keys stay in rclone's own file on that PC. Never in this repository.

**The models**, two that search memory, one that hears videos (whisper.cpp, `ggml-base-q5_1.bin`)
and the Privacy Mirror's, are fetched by Primnox Setup (not the one that hears) or the first time they are needed, from Cloudflare and then from Hugging Face, and
used only when their SHA-256 is the one in `backend/primnox2/models/files.json`. To put
them there, or when one changes (with the backend's venv):

```
python scripts/release/copy_models.py --out release --write-hashes
rclone copy release/models primnox:primnox-downloads/models --progress
```

The first line checks each file and lays it out with its licence, which goes up with it.
If it wrote hashes into `files.json`, commit them **before building**: the app and Primnox
Setup both carry that list. A new model needs its licence read first.

**The Privacy Mirror's model may not be used commercially** (CC BY-NC 4.0). Before Primnox
earns money it needs another model, or its maker's permission.

**What is free** (read on Cloudflare's pages, 2026-12-25): 10 GB kept in R2, all buckets
together, 10 million reads a month, and 100,000 requests to Workers a day. Downloads
themselves cost nothing. The models take about 0.5 GB. An installer was about 560 MB when
the model and PyTorch were in it, and is smaller now; beyond 10 GB is billed. Keep the last
three (step 8). Past the day's requests Cloudflare answers with an
error, and copies ask GitHub.

## A newer REA

REA (`backend/primnox2/coding/rea.py`) is fetched from npm, Node.js from nodejs.org and Frida from npm and GitHub, each used only when its SHA-256 is the one in
`backend/primnox2/coding/rea.json`. To move to a newer one, with the REA and Node.js versions:

```bash
python scripts/rea_files.py 7.2.0 24.24.0
```

It downloads each file, writes `rea.json` and brings the skill's text up to date. It sorts the tools too: one that REA doesn't mark as only reading goes under
`acts` and asks every time. Read the difference in `reads` before you commit: a tool there works without a question. Then run `tests/test_rea.py` with `PRIMNOX2_REAL_REA=1`, which fetches it and works with it (the Windows
tests do too), and change the numbers in
`documentation/pages/reverse-engineering.md`, `credits.md` and `guides/built-on.md` if REA has more tools now.

## Newer skills by other people

`backend/primnox2/skills/others/` holds 144 skills as their authors wrote them. To bring in what they have now:

```bash
python scripts/outside_skills.py
```

It downloads the five collections and writes the folder and its `index.json` again. Read the whole difference before you commit it: a model will follow this text, and
somebody may run these scripts. A new skill that isn't for here goes into `LEFT_OUT`, with the reason; the words people say for one go into `SAY`. If an
author's licence changed, read it first. Then run `tests/test_outside_skills.py`, and write the documentation again (`documentation/reference.py`) and change the numbers in `credits.md`,
`guides/built-on.md` and the help skill.

## Each release

**In one command**, when GitHub has built the installer and somebody has tried it, on the PC that has the key:

```
powershell -ExecutionPolicy Bypass -File scripts\release\publish.ps1 -Run <number of the run> -Sha256 <of the installer>
```

It takes that run's installer, signs it, checks the signature as installed copies do, and does steps 4 to 7 below. It asks before anything is
public, and says what is missing when something is (`-CheckOnly` does only that). Steps 1, 8 and 9 stay yours. Tried on Windows on 2027-01-02 with
a key, storage and releases of its own: another file, another key and a version that is out already are each refused before anything is uploaded.

On a Windows PC. (There was a GitHub workflow for it until 2026-12-11.) Steps 2 and 3, and the manifest of step 4, are one
command, which checks for everything it needs first and publishes nothing:

```
powershell -ExecutionPolicy Bypass -File scripts\release\build.ps1
```

It takes the notes for testers from `scripts/release/notes/<version>.md`.

Without a Windows PC, `.github/workflows/installer.yml` builds the installer on GitHub when a version gets its notes, or by hand
under **Actions › Installer**. It is kept there for a week, with a Primnox Setup beside it. It isn't signed: it can be installed and tried, and installed copies won't take it as an
update until it is ([Signing it](#signing-an-installer-that-github-built)).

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
   Then **Primnox Setup**, the one people download. It is a program by itself, it installs whatever release is the newest,
   and it checks Primnox's signature. **Give out the same file again** unless `installer/` changed, or the models under
   `mirror` or `memory` in `backend/primnox2/models/files.json`: Windows' warning goes by the file, and a build of the same
   code is another file that starts from nothing (alpha.7's and alpha.7.2's differ in 1,673 bytes).

   ```
   curl -fsSLo Primnox-Setup.exe https://downloads.primnox.workers.dev/releases/v<the last one>/Primnox-Setup.exe
   ```

   When it did change, build it:

   ```
   cd installer
   ..\frontend\node_modules\.bin\tauri build --no-bundle
   copy target\release\primnox-setup.exe ..\Primnox-Setup.exe
   ```

   Run it on a PC or a user without Primnox, once with everything ticked and once with
   nothing. It installs the newest *published* release.

   To try a version that isn't published, build it with that installer inside. It is
   installed as it is, signed or not, so never give this Setup out:

   ```
   set PRIMNOX_SETUP_INSTALLER=<...>\Primnox_X_x64-setup.exe
   ```

   Unset it again before building the one people download.

   Setup has no Windows signature yet, so Windows names no publisher. The updater's key can't give it one: that takes a
   certificate from an authority Windows trusts, for a person or a company whose papers it has seen (read 2026-12-30:
   Microsoft's Artifact Signing, for people in the US and Canada, or for companies there and in some more countries; or for
   example Certum's in the cloud). With one, sign the file once and give that one out from then on. The timestamp (`/tr`) is
   what keeps the signature good after the certificate has run out:

   ```
   signtool sign /a /fd sha256 /tr <the authority's timestamp address> /td sha256 Primnox-Setup.exe
   signtool verify /pa /v Primnox-Setup.exe
   ```

   Windows can still warn at first, with the name in it, until enough people have run that file.
4. Write the two manifests, one for each place, naming the installer in that place:

   ```
   python scripts/release/update_manifest.py --installer <…>/Primnox_X_x64-setup.exe --version X --tag vX --out-dir release
   ```
5. Upload the installer to both places. `latest.json` is last in both, so no installed
   copy ever sees one whose installer is still uploading. On GitHub the draft does that too:

   ```
   rclone copyto <installer> primnox:primnox-downloads/releases/vX/Primnox_X_x64-setup.exe --progress
   rclone copyto Primnox-Setup.exe primnox:primnox-downloads/releases/vX/Primnox-Setup.exe
   gh release create vX --repo Primnox/public --draft --title "Primnox vX" --notes-file notes.md <installer> Primnox-Setup.exe
   gh release upload vX --repo Primnox/public release/github/latest.json
   ```

   Check that what Cloudflare gives out is what was built. The two lines must be the same:

   ```
   certutil -hashfile <installer> SHA256
   curl -fsSLo check.exe https://downloads.primnox.workers.dev/releases/vX/Primnox_X_x64-setup.exe && certutil -hashfile check.exe SHA256
   ```
6. Make it public, GitHub first, then Cloudflare's `latest.json`, the last file of all:

   ```
   gh release edit vX --repo Primnox/public --draft=false --latest
   rclone copyto release/cloudflare/latest.json primnox:primnox-downloads/latest.json
   ```

   Never mark it a pre-release: `releases/latest` skips pre-releases, so installed copies
   would not see it.
7. Check that both addresses in the table at the top name the new version (Cloudflare's
   within a minute), and that the installer each one names answers.
8. Take installers older than the last three out of the bucket:
   `rclone lsf primnox:primnox-downloads/releases`, then
   `rclone purge primnox:primnox-downloads/releases/v<old>`. GitHub keeps them all.
9. Add a line to the table below, and change the download and what's new pages of the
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
| 2.0.0-alpha.6 | 2026-12-28 | Folders open in Code, no daily limit and no usage figures, AI credits people can ask for, a new start screen and sign-in, OmniRoute gone, the Privacy Mirror's model fetched as Primnox opens. Built by the Installer workflow from `e965c5cb` (branch `release/2.0.0-alpha.6`), and on Cloudflare without the updater's signature, like alpha.5 |
| 2.0.0-alpha.7 | 2026-12-28 | Auto mode that looks around without asking and sees through disguised commands, AI credits in every model menu, downloads that carry on over a new connection. The first with Primnox Setup as the download, and the first signed one since alpha.4: installed copies are offered it |
| 2.0.0-alpha.7.2 | 2026-12-29 | The app's own updates change a connection that crawls and carry on. Signed |
| 2.0.0-alpha.7.3 | 2026-12-31 | The same chats on the PC and the web, files that keep their pictures and layout, 152 skills, REA, the Privacy Mirror off at first, no backup to GitHub. Everything that was prepared as alpha.8. Signed; built by Installer run 52828527643 from `5dce0a34`, with a new Primnox Setup |
| 2.0.0-alpha.7.5 | 2027-01-02 | Faster in people's apps, easier answers, chats that name themselves. Built by Installer run 53192776242 from `ef9b985e`. On Cloudflare by a link, without the updater's signature: installed copies aren't offered it until `publish.ps1` has signed it. Sharing a chat and what is new in Primnox Web wait for the server (migrations 0018 to 0021, then `main`) |

## What testers see

- **Update ready** in the title bar once a new version has downloaded — on the sign-in
  screen too, so a build with broken sign-in can still receive its fix.
- **Settings › About › Updates**: the version, **Check for updates**, and a switch to stop
  automatic checks.
- Installing closes Primnox (the backend first, so the installer can replace its files),
  runs the installer with a progress bar, and opens the new version.

Development builds (`npm run tauri:dev`) never update.
