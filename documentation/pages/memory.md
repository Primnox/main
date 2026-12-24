---
title: Memory
lead: What Primnox keeps about you, what it never keeps, and how to change it.
---
Primnox remembers lasting facts across chats: your name, how you like answers, the projects you keep coming back to. It uses them without being asked, and you can see all of them under **Memory**, in the menu behind your name at the foot of the sidebar.

## Remember and forget

Say it in a chat:

```text
Remember that our release day is Thursday.
Forget what I said about the Berlin trip.
```

Or open **Memory**. What Primnox knows about you is listed there, with **Change** and **Forget** beside each fact, a box to add one, and where it came from and when. **Undo** brings back what you just forgot. What Primnox filed or replaced in the last week is listed there too, with **Undo**.

In the Poured and Liquid [styles](chat.html#pick-a-style) Memory is a picture: you in the middle, and a circle for each person, place and thing it knows about, larger where it knows more. Press a circle to read, change or forget what is in it, or press **You** for what is only about you. **List** shows them one under the other.

When a reply saves something, a line under it says what: **Remembered**: Lives in Pune. Press **Forget** beside it to take it out at once, or **Remembered** to open Memory.

## What it never keeps

However you ask, Primnox doesn't save:

- card numbers, bank details or ID numbers
- passwords, keys and other secrets
- criminal history
- immigration status

Health, religion, politics and orientation are left out too, unless you switch `memory.sensitive` on in [Tuning](tuning.html#memory). What you type into the Memory screen yourself is kept.

## How it stays tidy

Saving is instant. Later, when no reply is being written, Primnox files each new fact in a folder and checks whether it replaces an older one ("I moved to Pune"). A fact is only replaced by one about the same thing, and the old one is kept in its history. A safety fact, such as an allergy, needs a second, surer check before anything replaces it.

## Turn it off

- **For one chat:** switch memory off before the first message.
- **For a while:** pause it at the end of Memory. What is there is kept, but not used or added to.
- **Altogether:** delete everything under Memory.

## Past chats

When you refer back ("the hotel we talked about"), Primnox can search your earlier chats. Switch that off with `chats.search_past` in [Tuning](tuning.html#chats). Incognito chats are never searched.
