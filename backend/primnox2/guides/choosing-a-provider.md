---
title: A service or this computer — which do I want?
summary: Hosted models need a key or a plan you already pay for. Models on this computer need neither. That is the whole decision.
order: 1
---

# A service or this computer

Primnox does not host a model. Every reply comes from somewhere you chose, and
there are only two shapes that choice can take.

## A service

**With a key.** Add the service in Settings → Models: its address, a model and
your API key. OpenRouter is the shortest way to many models with one key. The key
is kept in this computer's own keychain and sent to nobody else.

**With a ChatGPT plan.** Connect it under Your AI subscriptions, in the same
place. It needs the Codex program, signed in.

## On this machine

**Ollama**, LM Studio, or llama.cpp. No key, no account, and no network — this
is the only configuration where nothing you type leaves the machine at all.

Bounded by your hardware: a 7B model runs comfortably on most laptops, a 70B
one does not run on any of them. Primnox reads what you already have installed
rather than suggesting something that will not load.

## Both

The usual setup: a service active, with Ollama behind it, so a rate limit or an
outage degrades to a local answer instead of a failed conversation.

It does not work in the other direction. A local session never falls back to
a hosted model — see [How routing and failover work](routing-and-failover).

## Any other address

Any OpenAI-compatible URL works the same way: a private deployment, a company
proxy, or a gateway of your own, such as LiteLLM. Say **Gateway** for one that
runs here and passes requests on, so that the Privacy Mirror still applies.
