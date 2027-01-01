---
title: Chat
lead: Everything you can do in a conversation.
---
## Send a message

<kbd>Enter</kbd> sends and <kbd>Shift</kbd> <kbd>Enter</kbd> starts a new line. <kbd>↑</kbd> in an empty box brings your last message back. Type `/` for [commands](commands.html#in-a-chat).

While a reply is being written:

- <kbd>Enter</kbd> puts your next message in line. You can take it out again.
- <kbd>Ctrl</kbd> <kbd>Enter</kbd> stops the reply and sends now.
- The line under your message says what is happening: thinking, the step it is on (searching the web, reading a page, running code) and how long that step has taken. Press it to see the steps so far. When the reply is done, three steps or more stay as one sentence that opens.

A message you were writing is still there after a restart.

## Home

Home shows five tiles: your newest chats, files, Code sessions and notes, and what is next in your calendar. They arrange themselves, newest largest, until you say otherwise.

| To | Do this |
|---|---|
| Move a tile | Drag it onto another. They trade places, and the one you moved is pinned there. <kbd>Esc</kbd> puts it back. |
| Keep a tile where it is | Point at it and press the pin. Press it again to let it go. |
| Move one without dragging | Right-click it (or press the menu key, or hold a finger on it) and choose what it trades places with. |
| Bring back an older chat | In the sidebar, open the chat's menu and choose **Pin to Home**. |

Only what you pin stays put; newer things go on filling the other places. The next event can be pinned too: its place then shows whichever event is next. Your places are kept on this device.

## Share a chat

Press the chat's name at the top and choose **Share**. You get a link, and anybody who has it can read the chat in a browser, without an account. They can't write in it.

- **It is a copy.** What you write later isn't in it until you open **Share** again and press **Update link**. The link stays the same.
- **What is in it:** your messages and the answers, or only the last ones if you choose that. Not your files or their names, artifacts, memory, or whose chat it is. So look through the chat first: a name you wrote in it is in it.
- **How long:** 30 days, unless you choose otherwise. **Stop sharing** ends it at once, and deleting the chat does too. **Settings › Privacy & Security › Shared chats** lists every link that works.
- **Who else can read it:** nobody. It is locked before it leaves your device, with a key that is only in the link and in your own app. Primnox's team can read it only if somebody with the link reports it.

The link can be copied and updated where you made it: on that PC, or in Primnox Web. Everywhere else you can stop it. You need to be signed in, and an incognito chat can't be shared.

## Mark what matters

Select words in a reply and press **Mark**. A marker goes over them in the chat's own colour and stays there. Press a mark to take it off. In a long chat, replies with marks stand out in the map at the side. The model is told what you marked with each message you send there, so "explain what I marked" or "turn my marks into a list" works. Marks are kept on this device, as places and not as words, and there are none in an incognito chat.

## Write in the margin

Select words in a reply and press **Note**. What you write stands beside them, with a line under the words it is about. <kbd>Enter</kbd> keeps it, <kbd>Shift</kbd> <kbd>Enter</kbd> starts a new line and <kbd>Esc</kbd> leaves it as it was. Press a note to change it. In a narrow window a small pencil stands at the end of the line instead, and opens the note.

Notes are yours: the model never reads them, unlike marks, and exporting a chat leaves them out. They are kept with the chat and deleted with it. An incognito chat has none.

## Attach files

Use the paperclip, paste, or drop files on the window: up to 20 in one message, 500 MB each. Primnox reads PDF, Word, Excel, PowerPoint (with speaker notes), text, code and pictures, all of a long one, a part at a time. What it can't read it says so about, rather than guessing.

Each file shows as a small picture of what is in it, with its name and size: the first words, the first page, the first slide or the picture itself. Click it to open it, or press **×** to take it off. After you send, the files stay under your message. You don't have to type anything: a picture or a file can be sent on its own.

While you read a long reply, what you asked stays on one line at the top. Click that line to go back to it.

A model that can see (Claude, GPT, Gemini, DeepSeek V4.1 and others; through OpenRouter, its own list says which) gets the picture itself, up to four in a message, so it can tell what's wrong in a screenshot or read a chart. Others get the text Primnox found in it; on the web there is none to send, so Primnox asks you to pick a model that can see. Of a document it gets the [pages with charts and photos](files-and-library.html#pages-charts-and-pictures-in-a-file) too. With the [Privacy Mirror](privacy.html#the-privacy-mirror) on, a message with a picture isn't sent to a hosted model, and Primnox tells you what to do.

## Change your mind

| To | Do this |
|---|---|
| Fix a message you sent | Edit it. The old version stays, and arrows move between the two. |
| Get another answer | Retry, with the same model or another one you have saved. After an error, what you had answered on a question card needn't be answered again. |
| Try a different direction | Branch from that point into a new chat. |
| Carry on a reply that was cut off | Press **Continue**. |

## Answer its questions

Primnox asks when it needs to: to run something, or because your request could mean two things. Press a number to pick an answer. A question that gets no answer in ten minutes counts as no. What you answer stays part of the chat, like a message, and so does a note you send while Primnox is still working.

## Cards

When an answer is better seen than read (a time, an amount, next steps, a few choices), Primnox designs a card for it: what it says, its colours, its font, its drawing, its buttons, and what it is shaped like. A booking can be a ticket, a bill a receipt, a list a note, a date a page off a calendar; there are posters, scores and postcards too. You pick the look in **Settings › Appearance › Cards**, and the model designs inside it:

- **Calm** has soft colours, like the rest of Primnox. This is how it starts.
- **Loud** has bright colours, big fonts and patterns such as sun rays and confetti.
- **Varied** picks different colours, a font and a pattern for each card.
- **No cards** leaves just words.

Cards already in your chats keep their colours. With any of the first three you can still ask for something else in a chat: "show that as a receipt", "make it dark green and gold", "louder".

Pressing a button sends those words as your next message; if you were typing, they join what is in the box instead. In a Code session too a button only ever sends a message: it can't run a command.

Copying the reply, saving the chat, a search and a Word document give you the same thing in plain words. A model with a small context window (under 12,000 tokens) goes without cards.

## Pick a style

**Settings › Appearance › Style** changes what the whole app is made of: Home, the head of a chat, cards, and what you see while Primnox thinks.

- **Flat** has solid tiles and line drawings. This is how it starts.
- **Poured** gives the work to the drop: it grows and reaches out to what it is using (your memory, past chats, the web), then pours the answer out.
- **Liquid** is the same in glossy liquid with light in it. Point at a tile or tap a card and it ripples.

In Poured and Liquid, Calendar opens on your week as a wave, higher on fuller days. Press a day or an event to open it, or choose Month. [Memory](memory.html) puts you in the middle, with a circle round you for each person, place and thing it knows about. To do hangs what is left on a thread: tick something and it runs down into a pool that rises with what you finished this week, and Undo brings it back up. Notes and Projects are walls of tiles, the newest largest; press one to open it. In Code, the task list of a running request is beads on a thread, and one that is done sends a drop on to the next. In Settings each colour is a drop: press one and the whole app takes its colour.

It is the same app with the same words, and you can go back at any time. A computer without the graphics for it stays flat, and Reduce motion keeps everything still.

## Keep chats in order

A chat gets a short name by itself, a second or two after you begin. If it turns to something else later, the name follows. Rename it yourself and that name stays. **Auto rename** in its **…** menu asks for a new one on the spot, and **Settings › General › Name chats automatically** turns the rest off. The chat's own model gives the name, so a chat on a local model stays on your computer. An incognito chat isn't named.

Rename, pin, archive or delete a chat from its **…** menu, or put it in a folder. A **project** groups chats, notes and files about one thing; Primnox then looks for past chats inside the project first.

<kbd>Ctrl</kbd> <kbd>K</kbd> searches everything: chats, Code sessions, files, notes, your calendar, your to-do list and settings. It finds every word you type, in any order, also inside files; put words in "quotes" to find exactly those. <kbd>Ctrl</kbd> <kbd>F</kbd> searches the conversation you are in.

Deleting a chat deletes its messages, the artifacts made in it, and what Primnox had read for it. Other files stay in the Library, and what Primnox remembers stays in Memory.

### Find a message

Type a word, and each kind of result gets a tab with its number: **Messages**, **Chats**, **Code sessions**, **Projects**, **People**, **Files** and so on. **Messages** lists every message that has your words, with who wrote it and when. Press one and Primnox opens the chat at that message. Sort them by **Newest**, **Oldest** or **Best match**.

Narrow it down with the buttons under the box, or type the filters yourself, as many as you like:

| Filter | Finds messages |
|---|---|
| `from:me`, `from:primnox` | You wrote, or Primnox did |
| `in:chats`, `in:code`, `in:"Trip to Hampi"` | In chats, in Code, or in one chat, session or project by name |
| `has:file`, `has:image`, `has:link`, `has:code`, `has:artifact` | With that in them |
| `before:2026-12-24`, `after:december`, `during:"last week"` | From those days. A day, month or year, `today`, `yesterday`, `this week` |
| `pinned:true` | In chats you pinned |

`train from:me in:"Trip to Hampi" after:2026-12-01` finds what you wrote about trains in that chat since the start of December. An incognito chat is never kept, so never found. What you searched for is forgotten when Primnox closes.

## Chat without keeping anything

An **incognito** chat is never written to disk: no messages, no files, no memory. It can't read your memory either. When Primnox closes, it is gone. All that is counted is that a reply came, from which model and how fast, in a total that has [nobody's name in it](privacy.html); **Don't count mine** in the chat stops that. It can read a page, a PDF or a mail for you, but not save a file, run code or show a picture of a window.

## Instructions for every chat

**Settings › General › Instructions for every chat** holds what Primnox should always know: how you like answers, what you work on. It is read with every message, so keep it short.

## Long conversations

When a chat nearly fills what the model can read, Primnox writes a summary of the oldest part and sends that in its place. The chat's own model writes it, so a chat on a local model stays on your computer. You still see every message. If a message is too long by itself, Primnox says how much of it was sent.

What you asked for ("two sentences at most", "don't touch the migrations") comes first in the summary, then names, dates and numbers as they are now. The words themselves aren't lost: Primnox looks them up in the chat when it needs them, and tells you when it can't see a part any more. That also holds after you switch a long chat to a smaller model.

Come back to a chat after some hours or on another day, and Primnox knows when each part was written: "tomorrow" stays the day you meant.

## What it checks before you see a reply

- A reply that says "saved" or "added to your calendar" when nothing was saved is caught and corrected.
- If text you pasted contains instructions, Primnox points them out and doesn't follow them quietly.
