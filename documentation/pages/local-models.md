---
title: Local models
lead: Run the model on your own computer, and nothing you type leaves it.
---
Install one of these, start it, and add it in **Settings › Models**. Each has an entry with its address filled in.

| Program | Address |
|---|---|
| [Ollama](https://ollama.com) | `http://127.0.0.1:11434` |
| [LM Studio](https://lmstudio.ai) | `http://127.0.0.1:1234` |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | `http://127.0.0.1:8080` |

With Ollama, get a model first:

```powershell
ollama pull qwen3.5:9b
```

Primnox then lists every model Ollama has.

All three do the work behind the chats as well: summaries of long chats, titles, and what Primnox remembers. A small model reads a chat less surely than a large one, so before a lasting fact changes, Primnox checks its answer against your own words: your neighbour's dog, a plan or an "if" ends nothing of yours.

## Choosing a size

Primnox's tools take a large part of what a small model can read at once, so a model with a small window has little room for your chat. Under about 13,000 tokens it gets only the ten tools a chat needs most (memory, web, Python, your earlier chats), and the calendar or a page when you ask for one; under about 4,800 none, so that it still remembers what you said. In a Code session, `/context` shows how full it is. `models.ollama_context` in [Tuning](tuning.html#models) sets the window Primnox asks Ollama for; a larger one needs more memory.

Small models talk well and use tools badly. For Code, and for work with many steps, use the largest your computer runs comfortably.

## Several chats at once

Ollama answers one request at a time unless you tell it otherwise. Primnox keeps the rest in line, fairly, and says how many replies are ahead of yours. What it does in the background with the same model, such as the summary of a long chat, gives way as soon as you write. `models.ollama_parallel` allows more at once, if you have the memory.

## Working offline

With a local model Primnox works with no connection at all, after the first sign-in. Searching the web and connected apps need one, of course.
