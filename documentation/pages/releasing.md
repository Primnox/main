---
title: Releases and updates
nav: Releases
lead: How a new version reaches people, and why they can trust it.
---
Each installed copy reads one small file, `latest.json`, from [the public releases](https://github.com/Primnox/public/releases). If it names a newer version, the installer is downloaded, its signature is checked against the key built into the app, and **Update ready** appears. Without a matching signature it is thrown away.

## Make one

:::steps
1. Put the same version in three files: `frontend/src-tauri/tauri.conf.json`, `frontend/src-tauri/Cargo.toml` and `frontend/package.json`.
2. Move the changelog's **Unreleased** part under the new version.
3. Build the engine, start the packaged one with an empty data folder, and check that it answers.
4. Build and sign the installer.
5. Publish the installer and `latest.json` as a draft, and make it public only when both are up.
6. Check that `latest.json` names the new version and that its address works.
:::

The commands, and what goes wrong with each, are in `docs/releasing.md` in the source.

:::warning
Never mark a release as a pre-release. Installed copies would not see it.
:::

## The signing key

Whoever holds it can put code on every installed copy. It is never in the repository. If it is lost, no installed copy can be updated again, so there has to be a backup only the owner can read.
