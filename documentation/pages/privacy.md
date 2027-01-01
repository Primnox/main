---
title: Privacy
lead: What leaves your computer, when, and what never does.
---
## In short

| | Leaves your computer? |
|---|---|
| Your chats, memory, files and settings | No |
| What you send to a **local** model | No |
| What you send to a **hosted** model | Yes, to that service, as you write it. With the [Privacy Mirror](#the-privacy-mirror) switched on, personal details are swapped out first where they are found |
| Web searches and pages you ask for | Yes, to the search service and that site. The browser that takes pictures of pages is fetched from npm the first time, 18 MB |
| Looking for updates, and fetching the models for the Privacy Mirror, memory search and hearing videos, once | Only what any download shows: your IP address and that it is Primnox. To Cloudflare; to GitHub or Hugging Face when it doesn't answer |
| Whether Primnox's team has a message for everybody, or has paused a part | Only what any request shows: your IP address. Asked every few minutes while Primnox is open, without saying who asks. The answer is a sentence and the names of parts, never a command. To Primnox's server |
| Signing in | Yes, your email address, to Primnox's account service |
| The beta check-in | Yes: your account, the version, the operating system and the time. Nothing about what you did. Switch it off in **Settings › Account › Beta**. |
| How replies on [AI credits](models.html#ai-credits-from-primnox) went | Yes, to Primnox, which pays for them: the model, how long it took, how many tokens, and whether it failed. Never what you wrote or the answer, and nothing from an incognito chat. Not before Primnox has told you so on that PC. Switch it off in **Settings › Account › Beta**. |
| A chat you [share by a link](chat.html#share-a-chat) | Yes: a copy of what was said, locked with a key that is in the link and not on Primnox's server. Whoever has the link can read it until you stop it or its time is over. If somebody reports it, the key comes with the report, so that Primnox's team can look |
| That a reply came in an [incognito chat](chat.html#chat-without-keeping-anything) | One more in a day's totals of everybody's together: the model's public name, how long it took, whether it failed, and whether it was the chat's first. Never a word of it, and Primnox's server doesn't write down whose it was. An incognito chat says so before you write in it. Press **Don't count mine** there, or use **Settings › Privacy & Security › Count incognito replies**. |

The engine listens only on your own computer and can't be reached from your network.

## The Privacy Mirror

It is off until you switch it on, in **Settings › Privacy & Security**, or tick it in Setup. Who had Primnox when it was still on by itself keeps it on.

With it on, Primnox looks, before a request goes to a hosted model, for names, email addresses, phone numbers, card numbers, keys and addresses, and puts a placeholder in place of each. When the reply comes back it puts the real ones in again, so you see an ordinary answer. You can see what was swapped under a reply. The model doesn't know what it can't see: ask for a price list for a shop in a town it wasn't shown, and it is told to leave **[price]** for you to fill in rather than guess a currency.

Birth dates and ages are hidden. A wedding, an exam or a flight isn't a birth date: a day from last year up to five years ahead passes, unless the line is about a birth, or the model couldn't count the days to it. How old somebody is, Primnox works out itself and hides it like the rest.

Within one reply, what the model has just written goes back to it as it wrote it, stand-ins and all, so a long page isn't searched for details it was never shown. A hosted model's older replies are gone over only for details already known and for keys, numbers and addresses. Everything else is checked: your messages, files, what a tool reads, and replies a model on this computer wrote. What was found in a message is kept beside it in the encrypted database, as places and kinds and never the words, so a long chat isn't read through again each time Primnox starts. It goes when the message does, and an incognito chat keeps none.

This happens on your computer, with a small model made for finding personal details, and patterns behind it. A long text takes it a while, and the reply says **Checking for private details** and how far it is. Stop ends it, and nothing has been sent. Passwords, keys and private keys are found by what is written beside them, as in `DB_PASS=…` or `Authorization: Bearer …`, and bank account numbers by their check digits. Phone numbers, Indian ID numbers (Aadhaar, PAN, UPI, number plates) and the name of your home folder are found by their form, in Indian digits too. Some 68,000 Indian names are known by their spelling, in Hindi, Marathi, Bengali, Gujarati, Punjabi, Tamil, Telugu, Kannada and Malayalam letters as well. There, somebody everybody knows, such as विराट कोहली, is left as written, so you can ask who he is. In an Indian address the house, the road and the PIN code go with the town.

:::warning
In your message, an ink bar covers each part the model never saw. Point at a bar, or press it, to see your words and what was sent instead. The bars come from what was really sent to a hosted model, so a word that went out as you wrote it never has one. There are none when a local model answers, since nothing left your computer, and none on messages from before Primnox had them.

It misses some. In our own test of hard cases about one in thirty-five got through. [Known limits](known-limits.html#privacy-mirror) says which kinds. For something that must not leave, use a [local model](local-models.html), and read what follows.

**A chat with a local model stays on your computer.** No hosted model reads it afterwards, not even to learn from it. What Primnox remembers is one memory for all your chats, though. A fact you had it save there, or a line it finds when you ask a hosted model about an earlier chat, is part of that request, with names and numbers replaced. For a chat of which nothing may turn up anywhere else, switch memory off before the first message, or use an incognito chat.
:::

**Code doesn't use it.** In a [Code session](code.html) a hosted model gets your request, the files it reads, attached pictures and what commands print exactly as they are. Of what Primnox remembers about you, a Code session gets only how you work (your tools, your languages, how you like your answers) and what your own message is about: name your daughter, and it knows who she is. Your health, your family, your home and what is going on lately stay out, unless you ask and it looks them up. Checking every new file made Code several times slower, and it took words in code for names. Keep real customer data and keys out of the project folder, or use a [local model](local-models.html) for that project. The same goes for a session where [Antigravity](code.html#let-antigravity-do-the-work) does the work: what it reads goes to Google, and it can look up what Primnox remembers, for that session only and never to change it.

**The model is yours to choose.** It is about 370 MB, and Primnox downloads it when you switch the Mirror on. From then on no message goes to a hosted model until it is there: Primnox says that the message wasn't sent, and how far the download is. If you go without it, only the patterns work, so emails, phone numbers, cards and keys are still hidden, but **names and addresses go out as you wrote them**, and the badge in a chat says **Partly protected**. Change your mind under **Detection model** in the same place.

**Pictures don't go with it on.** A placeholder can stand in place of a name, but not in place of a face or a photographed letter. A message with a picture isn't sent to a hosted model then, and Primnox says so: switch the Mirror off, send the message without the picture, or choose a model on your computer. With it off, a model that can see gets the picture itself, and [pages of your documents](files-and-library.html#pages-charts-and-pictures-in-a-file) as pictures. With it on, a document's words still go, with names and numbers replaced, and its pages don't.

## When you forget something

What you ask Primnox to forget isn't used from that moment on, and 30 days later its words are erased from the database. **Memory**, **Forgotten** does it at once. What stays is a mark nobody can read, so that the same thing isn't brought up from an old chat; the chat itself is yours to delete.

What a tool reads for a reply (a mail, a web page, a file) is held in memory until the reply is finished. Only a long one is kept as a file, for the rest of that chat, and it is deleted with the chat.

## Your chats on the web

Your chats and memory are saved in your Primnox account, so that they are [the same in Primnox Web](web.html#the-same-chats-as-on-your-pc), and on this computer. Primnox tells you once before anything goes. Press **Keep them only on this PC** there, or switch off **Settings › Account › Chats on the web too**, and they stay here. The copy on this computer is as safe as the rest of your files; to lock it as well, [encrypt the database](#encrypt-the-database).

Your PC encrypts each chat, project, artifact and fact before it leaves, and an encrypted copy is kept on Primnox's server. As it comes, **Primnox could open it**, as with most chat apps. With your own passphrase, set in Primnox Web, only you can.

Incognito chats, chats that a model on this computer answered in, what was learned in those, Code sessions and the contents of files never go. If you go on with a chat in Primnox Web, there is no Privacy Mirror to swap names first.

## Encrypt the database

**Settings › Privacy & Security › Encrypted database** encrypts everything Primnox keeps, with a key made from 12 words. It is off until you turn it on. Write the words on paper: they are the only way in, and Primnox can't recover them.

It stays encrypted on the disk while the app is open as well. The key is held in your computer's keychain, so you don't type the words each time.

## Keep a copy yourself

Primnox makes no backup. With [your chats on the web too](web.html#the-same-chats-as-on-your-pc), most of them are there as well, but what you delete here is deleted there. For a copy of your chats, press **Export your chats** in **Settings › Privacy & Security**. For everything, close Primnox and copy [the data folder](files.html).

If the database is encrypted, that copy opens only on this computer, whose keychain holds the key. To take it to another one, turn encryption off and start Primnox once, then close it, copy the folder, and turn encryption on again.

### A copy on GitHub from an earlier version

Before 2.0.0-alpha.7.3 Primnox could keep an encrypted copy in a private repository in your own GitHub account. That has ended: no such copy is made any more, and Primnox has thrown away its key to the repository. Your last copy stays there until you delete it, and your 12 words still open it. It needs Python and [Primnox's source](build-from-source.html):

1. In your `primnox-data` repository, choose the branch that begins with `backup/` and download `desktop/primnox.db.vault`.
2. In Primnox's `backend` folder, run `python scripts/decrypt_backup.py primnox.db.vault restored.db`, with the path to the file you downloaded, and type your 12 words.
3. Close Primnox. Move every file in [the data folder](files.html) whose name begins with `primnox.db` to a folder of its own, and put `restored.db` there as `primnox.db`.

To take Primnox's access away on GitHub too, remove it under **Settings › Applications › Authorized GitHub Apps** there.

## Take it with you, or delete it

**Export your chats** saves all of them as one Markdown file. To remove everything, close Primnox and delete [the data folder](files.html).

Your Primnox account, and what [Primnox Web](web.html#delete-your-account) keeps, is deleted on the web: sign in at [tester.primnox.tech](https://tester.primnox.tech) and choose **Settings › Account › Delete account**. That doesn't touch your PC.
