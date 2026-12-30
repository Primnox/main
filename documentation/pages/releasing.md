---
title: Releases and updates
nav: Releases
lead: How a new version reaches people, and why they can trust it.
---
Each installed copy reads one small file, `latest.json`, from Primnox's downloads on Cloudflare, or from [the public releases on GitHub](https://github.com/Primnox/public/releases) when those don't answer. If it names a newer version, the installer is downloaded, its signature is checked against the key built into the app, and **Update ready** appears. Without a matching signature it is thrown away.

## Make one

:::steps
1. Put the same version in three files: `frontend/src-tauri/tauri.conf.json`, `frontend/src-tauri/Cargo.toml` and `frontend/package.json`.
2. Move the changelog's **Unreleased** part under the new version.
3. Build the engine, start the packaged one with an empty data folder, and check that it answers.
4. Build and sign the installer. Primnox Setup, the window that people download, stays the same file unless it changed.
5. Write one `latest.json` for each place, and upload the installer to both.
6. Upload `latest.json` last, in both places.
7. Check that both name the new version and that the installers' addresses work.
:::

The commands, and what goes wrong with each, are in `docs/releasing.md` in the source.

:::warning
Never mark a release as a pre-release. Installed copies would not see it.
:::

## The signing key

Whoever holds it can put code on every installed copy. It is never in the repository. If it is lost, no installed copy can be updated again, so there has to be a backup only the owner can read.

GitHub can sign too, in a job of its own that waits until the owner says yes: nothing else in a build ever sees the key. The signature is then held against the key in the app before anything is uploaded.
