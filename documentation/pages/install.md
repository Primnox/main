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
1. Download [Primnox 2.0.0-alpha.7.5](https://downloads.primnox.workers.dev/releases/v2.0.0-alpha.7.5/Primnox_2.0.0-alpha.7.5_x64-setup.exe), 125 MB, and run it. Windows doesn't know it yet: choose **More info**, then **Run anyway**.
2. Follow the installer, and open Primnox. If you have Primnox already, run it over the one you have: your chats and files stay. What else it needs, such as the models that search memory, it downloads when you first use it.
3. Sign in with your email address or with GitHub. You do this once. If you don't know your password any more, type your email and press **Forgot your password?**: a link comes by mail, and you choose a new one in your browser, for the app and Primnox Web alike.
4. Go through the [first steps](#the-first-steps), or press **Skip the rest**.
:::

The version before, 2.0.0-alpha.7.3, comes with [a setup](https://downloads.primnox.workers.dev/releases/v2.0.0-alpha.7.3/Primnox-Setup.exe) in which you choose the parts. Older versions are on [the releases page](https://github.com/Primnox/public/releases).

To run it from its source code instead, see [Build from source](build-from-source.html).

## The first steps

The first time, your own Home stands beside a few short questions and changes as you answer. Every one of them has an answer already, so pressing **Continue** is enough.

- **What to call you**, and what you will use Primnox for. Home begins with those; your own chats and files take their places as they come.
- **How it looks**: light or dark, flat, poured or liquid, a colour and a background.
- **What it does by itself**: it remembers what you tell it, hides names from cloud models and tells you when an answer is ready. Switch off what you don't want.
- **What should answer you**, if nothing can yet. See [Connect a model](models.html).

If you close Primnox half way, to get a model for one, it goes on where you were. To see these screens again, press **Go through them again** in **Settings › General**. All of it can be changed in Settings at any time. On the web there are only the steps a browser can do.

## The small models

Setup asks whether you want them and downloads them. What it didn't get, Primnox downloads itself. The **Privacy Mirror's model**, about 370 MB, comes only if you tick the Mirror or switch it on later. Until it is there, messages to a cloud model aren't sent, and Primnox says so. The two **memory search models**, about 160 MB, come in the background. If a download gets very slow or breaks off, Primnox carries on from there over a new connection. You can go without either: **Settings › Privacy & Security › Detection model** and **Settings › General › Memory search models**.

## Keep it up to date

Primnox looks for a new version when it starts, every hour, and when you come back to it. When there is one, **Update ready** shows in the title bar. It comes from Primnox's downloads on Cloudflare, or from GitHub when those don't answer. A connection that crawls or breaks off is changed for another, and the download carries on from there. Nothing is installed until you say so, and an installer that isn't signed with Primnox's key is refused.

Turn the checking off in **Settings › About**.

## Where your data is

In `Documents\Primnox2`, unless you set `PRIMNOX2_HOME` to another place. [Files and folders](files.html) says what each thing in there is.

Uninstalling the app removes the downloaded models and leaves that folder alone. Delete it yourself if you want everything gone.
