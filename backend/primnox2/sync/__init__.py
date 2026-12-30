"""The same chats and the same memory on this PC and on Primnox Web, for somebody who said yes to it.

They were two stores for one account (owner's words of 2026-12-30: "why do the web version and the desktop version have
different ways of storing"): a chat held here was not there, nor what either had learned. Now this PC keeps the account's
own store up to date and takes from it what a browser wrote. The store is the web's (web/server/src/records.ts): one
sealed record a chat, a reply, a project, a fact, an artifact. Nothing about it is new to the server, which sees when and
how much, never what.

    seal.py      the seal on a record and the key to it, exactly as frontend/src/web/engine/seal.ts has them
    server.py    the web's server over HTTP
    choice.py    who said yes, on this PC
    state.py     what the account has of ours, with no word of it: ids, times and a keyed hash
    shape.py     a chat, reply, project, fact or artifact of this database as the web writes it, and what stays here
    arrive.py    what a browser wrote, into this database
    worker.py    the thread that does it, both ways
    routes.py    Settings › Account, and the question that is asked once

What never leaves: incognito chats, chats held with a model on this PC and what was learned in them, Code sessions, and the
bytes of files (shape.py). The switch is each person's own and off until they say yes (choice.py).
"""
