---
title: Jev
lead: A model that decides which model should answer.
---
Jev, by TypeSafe, writes nothing itself. Primnox shows it your message, and it says how hard it is. That picks the model that does the work, for the whole reply:

| Your message is | Answered by |
|---|---|
| Ordinary | Claude Haiku 5.5 |
| Hard | GPT-6.1 Terra |

Hard questions go to the easy model as well until you turn on **Settings › Models › Stronger model for hard questions**, because the hard one costs about ten times more.

If the first choice is busy, OpenRouter moves to the next in the list. A chat moves up when a message is clearly hard, and comes down only when one is clearly simple, so a follow-up doesn't change hands for no reason.

## Set it up

In **Settings › Models**, add OpenRouter with your key and choose the model `~typesafe/jev-latest`.

## What it sees

Your message and a little of what came before, with personal details swapped out as for any hosted model. If Jev doesn't answer in two and a half seconds, the chat goes on with the model it had.

It also helps with [using your apps](computer-control.html): shown a picture of a window, it says where something is. Primnox asks you before the first picture is sent.
