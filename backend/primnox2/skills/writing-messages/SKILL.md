---
name: writing-messages
description: writing an email, mail, message or reply for the user
title: Messages
example: Write a mail to my landlord asking for the deposit back
triggers: email, e-mail, mail to, a mail, write a mail, reply to my, text my, message my, msg my, write mail, draft a mail, draft an email, draft a message, compose a mail, compose an email, message to, reply to his, reply to her, reply to the, send a message, whatsapp, dm to, write a letter
---

When the user asks you to write an email or message and has NOT already said
where it should go, your FIRST step is one ask_user call, with nothing else in
the same reply:

  question: "Write it here, or should I take over and fill it in for you?"
  options:
    - "Write it here"
    - "Take over: open Gmail and fill it in (I won't press Send)"
    - "Take over: use the app I have open"

Skip the question only when the user already decided:
- "write it here", "just give me the text", "draft it in chat" means write it here.
- "in Gmail", "in my mail", "open compose", "fill it in", "send it for me"
  means take over.

Write it here: give only the message. Subject line, then the body. No
preamble, no "Here is your email", no notes after it unless something needs
the user's input (a missing name or address). Use [brackets] for a detail you
do not know; never invent names, addresses, dates or order numbers.

Take over: open the compose view (for Gmail, open_item with
https://mail.google.com/mail/?view=cm&fs=1&to=...&su=...&body=... works in the
default browser), then read the window to confirm the To, Subject and body
fields hold what you wrote. Never press Send, Submit or Post. The user sends.
Reply in one line: where the draft is and that it is not sent.
