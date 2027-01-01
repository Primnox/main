---
title: Let Primnox use your apps
nav: Use your apps
lead: Primnox can work a window for you, after you say yes to that window.
---
:::warning
This is experimental and Windows only. Watch it the first few times.
:::

```text
In the open Excel window, sort the table by date and tell me the newest row.
```

## What happens

:::steps
1. Primnox asks for **one window**, and says why. Nothing is read or clicked before you answer.
2. It reads the window's controls and works them, the way a screen reader does. Most of the time your mouse and keyboard stay yours.
3. If it needs the real mouse, the edge of the screen glows and says so.
4. When it's done it lets the window go.
:::

An app that isn't open yet takes one question instead of two: Primnox asks to start it and to control the window it opens. A window you already had open is always asked for by itself.

**Hold <kbd>Esc</kbd>** to stop it at any time.

## What always asks

Taking control of a window, starting an app, opening something on your screen, changing your files and drawing with the mouse ask every time. No setting turns that off, because here there is no sandbox to catch a mistake.

## Windows it can't read

Some programs show nothing a screen reader could see. Primnox can then look at a picture of the window. The first picture in a chat asks you, because a picture can't be checked for personal details before it is sent to a hosted model.

## The Cua Driver

Starting apps, dragging with the mouse and the cursor you see moving come from the [Cua Driver](https://cua.ai), a free program by another company that Primnox doesn't install for you. Without it, Primnox still reads, clicks and types.

Install it, or bring an old one up to date, in PowerShell:

```powershell
irm https://cua.ai/driver/install.ps1 | iex
```

An update leaves it stopped. Start it again:

```powershell
& "$env:LOCALAPPDATA\Programs\Cua\cua-driver\bin\cua-driver.exe" autostart kick
```

A new one is worth having: with version 0.21, moving the cursor took 1.8 seconds each time. With 0.91 it takes 0.04. The driver counts how it is used and sends that to its makers, without what is on your screen. Switch that off with `cua-driver telemetry disable`.

## Do it again

Ask Primnox to record what it does, and it can do the same steps another time.
