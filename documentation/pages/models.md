---
title: Connect a model
lead: Use a model on your own computer, a service you have a key for, or a subscription you already pay for.
---
Everything here is in **Settings › Models**. Each thing you connect is saved under a name, and you pick a model in the menu under your message.

That menu has every model of a service with up to six. Of one with more, such as OpenRouter, it shows the one in use and those you chose lately; **All models…** finds any other by a part of its name. What Ollama has on your computer is there by itself. A service without a model yet leads to Settings. If a switch doesn't work, Primnox says so and stays with the model you had.

## Which to choose

| You want | Choose |
|---|---|
| Nothing to leave your computer | A [local model](local-models.html) |
| The best answers | A hosted model with your own key |
| To use a ChatGPT plan you already pay for | Codex on this computer |
| To use a Google plan you already pay for | [Antigravity in a Code session](code.html#let-antigravity-do-the-work) |
| To use a Claude plan you already pay for | [Claude Code in the terminal](code.html#use-claude-code-with-your-claude-plan) |
| To pay for nothing yet | [AI credits from Primnox](#ai-credits-from-primnox) |
| Not to think about it | OpenRouter with DeepSeek V4.1 Flash (`deepseek/deepseek-v4.1-flash-1214`), cheap and quick |

The first time Primnox opens without a model, it asks what should answer you. A model Ollama already has on this computer is one press.

## AI credits from Primnox

With AI credits, Primnox pays for your replies: no key, and no model of your own. Choose **Ask for AI credits…** in the model menu under your message, or go to **Settings › Models** or **Settings › Account**. Somebody on the Primnox team reads what you wrote and answers, and the answer shows up in Settings.

Once you have them, **Primnox AI credits** is in the model menu, in chat and in Code, and choosing it is all there is to do. **Use them here** in Settings does the same. You can switch to another model and back at any time. The key is kept in the computer's keychain like any other. They work on up to three PCs of your account at once, and on the web beside them, and everything comes out of the same credits. On a fourth PC Primnox asks first whether the one that has had them longest may stop. When they are used up for now they take a break; Primnox says when they start again, and you can ask for more. The Primnox team can pause them too, and then they start again when the team turns them back on. If the team gives you a fresh key, your next message uses it; you have nothing to do.

Replies go through OpenRouter to a hosted model, after the [Privacy Mirror](privacy.html) if it is on.

## A service you have a key for

Press **Add provider**, choose the kind, put in its address, the model's name and your key, then **Test**. Anything that speaks OpenAI's or Anthropic's API works.

The key goes into your computer's keychain, not into a file. If a service sends Primnox on to another address, the key isn't sent along. If you change the address to another host, the saved key is forgotten: put in the one for the new address.

Through OpenRouter, Primnox reads OpenRouter's own list of models, once a day, for how much each one can take at once, whether it sees pictures and whether it takes tools. That's how DeepSeek V4.1 Flash gets its full window of about a million tokens and is sent your pictures. For other services Primnox asks the service, or goes by what it knows of the model's family. OpenRouter is told that a request comes from Primnox, and shows that name in your activity there. No other service is.

## A subscription you already pay for

If you are signed in to **Codex**, OpenAI's command-line app, with your ChatGPT account, Primnox can send its requests through it.

Primnox asks Codex whether you are signed in. It never sees your login. Each reply starts Codex afresh, so it is slower than a direct connection.

**Antigravity** works in [Code sessions](code.html#let-antigravity-do-the-work), as itself. It can't answer your chats: Google doesn't let another app use it as a plain model.

**A Claude plan can't be used.** Anthropic doesn't let another app send its own requests through one. If you had chosen either as your model, your next message says so: pick another model, or add Claude or Gemini with an API key, as [above](#a-service-you-have-a-key-for).

## When one is down

Primnox tries your other saved models and says which one answered. Two things are never done quietly:

- A **local** model is never replaced by a hosted one.
- A model **you chose** for a message isn't swapped for another unless the service is down or limiting you, and then you are told.

A service that keeps failing is rested for a while before it is tried again.

## When a reply comes back blank

OpenRouter passes each request to one of many companies. Some of them send nothing back when a model wants to use a tool. Primnox asks once more by itself, offers the tools in the request, and passes that company over: for ten minutes after one blank, for a week after two. For DeepSeek V4.1 Flash it starts without three that did this.

## What it costs

Primnox doesn't count tokens or money in front of you. What a service charged is on its own page.

### How long a job may run

One request may take 500 steps, in a chat and in a Code session, whatever the model; say **continue** to go on after that. Set your own number under [Tuning](tuning.html). **Stop**, and the check for a model going in circles work either way.

### Why one question can cost more than another

A reply that uses tools is several requests, and each sends the conversation again. Primnox keeps that cheap in three ways:

- **It asks for less.** Only the tools a chat looks like it needs are described, and calls that only read (files, searches) go several to a request.
- **The repeated part is cached.** The start of every request (Primnox's instructions, the tools, the conversation so far) stays the same from step to step, so the service reads it from its cache at a fraction of the price. DeepSeek, OpenAI, Grok and Gemini do this by themselves; Primnox marks the request for Claude and Qwen, which need asking. Through OpenRouter, each conversation also stays with one provider, so its cache is there next time. In a Code session the first message decides which tools are described, so that this stays the same between messages too. Primnox Web does the same for its chats. `primnox usage` in a [terminal](cli.html) shows how much was read back ("cache read").
- **Old turns are summarised** once a conversation fills 80% of the room the model's window leaves for it. The summary begins with how you asked to be answered and what matters most to you. The provider is asked how big that window is. One that doesn't say is judged by the model's name, from a list of what each model holds that comes with Primnox.



### How it calls tools

A model in the cloud is sent Primnox's tools in the request and calls them in its own format, which is more reliable than writing calls as text. Models on this computer write them as text, which small models were measured to do better. Switch it with `tools.native_calls` in [Tuning](tuning.html).

## How fast it answers in Code

Many companies run the same model on OpenRouter, and some are three times as fast as others. A Code session asks for the quickest one that charges about the usual price. Set `models.speed` in [Tuning](tuning.html) to 0 to leave the choice to OpenRouter, which is a little cheaper, or to 2 for the quickest at any price. That was about twice as fast again when we measured it, and cost about ten times as much, so keep an eye on today's limit.

## Thinking effort

In a Code session, **Effort** is auto, low, medium or high. Higher is slower and costs more, and helps with problems that have several steps.

On **auto**, a hosted model thinks less about a plainly small request (a rename, a typo, a translation) and more about a plainly big one (a plan, a refactor, a long brief). It also thinks more for the rest of a Code request once the project's check has failed. Everything else is left to the model, and what you choose yourself always wins. Models on your computer follow **Settings** instead. To switch it off, set `models.auto_effort` to 0 in [Tuning](tuning.html).

For one request, say so in words: **think hard** asks for medium, **think harder** or **ultrathink** for high. It never lowers what you picked.
