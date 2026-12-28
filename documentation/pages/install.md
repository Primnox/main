---
title: Install Primnox
nav: Install
lead: Get the app, sign in once, and keep it up to date.
---
## What you need

- Windows 10 or 11. Linux and macOS run from source, without the desktop tools; see [what is missing there](known-limits.html#linux-and-macos).
- An internet connection for the first sign-in. After that Primnox opens without one.
- A model. That can be one on your own computer, a service you have a key for, or a subscription you already pay for. See [Connect a model](models.html).
- For code Primnox runs for you, such as PDFs, Word and Excel files, charts, data and video: Python 3.10 or newer from [python.org](https://www.python.org/downloads/). Then **Settings › General › Python libraries** installs what those need, once, about 330 MB, into Primnox's own folder. Your Python is left as it is.

## Install the app

:::steps
1. Download the installer: [Primnox 2.0.0-alpha.5](https://downloads.primnox.workers.dev/releases/v2.0.0-alpha.5/Primnox_2.0.0-alpha.5_x64-setup.exe). Older ones are on [the releases page](https://github.com/Primnox/public/releases).
2. Run it and open Primnox.
3. Sign in with your email address or with GitHub. You do this once.
4. Choose a model in **Settings › Models**.
:::

To run it from its source code instead, see [Build from source](build-from-source.html).

## What the installer asks

| | |
|---|---|
| **Privacy Mirror model**, about 370 MB | Hides names and addresses before a message goes to a cloud model. Without it they go out as you write them. |
| **Memory search models**, about 160 MB | Find what you told Primnox by its meaning. Without them, only by the same words. |
| **Desktop icon**, **Open when Windows starts**, **Folder** | Where it goes and how it opens. |

You can change your mind about both models later: **Settings › Privacy & Security › Detection model** and **Settings › General › Memory search models**. If one couldn't be downloaded, Primnox is installed all the same and gets it when it needs it.

Setup downloads Primnox while it runs, so it needs the internet. For a PC without it, take **Primnox_…_x64-setup.exe** from the same page: that is the app alone, in the ordinary Windows installer.

## Keep it up to date

Primnox looks for a new version when it starts and every six hours. When there is one, **Update ready** shows in the title bar. It comes from Primnox's downloads on Cloudflare, or from GitHub when those don't answer. Nothing is installed until you say so, and an installer that isn't signed with Primnox's key is refused.

Turn the checking off in **Settings › About**.

## Where your data is

In `Documents\Primnox2`, unless you set `PRIMNOX2_HOME` to another place. [Files and folders](files.html) says what each thing in there is.

Uninstalling the app removes the downloaded models and leaves that folder alone. Delete it yourself if you want everything gone.
