---
name: mcp-server
description: building an MCP server whose tools a model can really use
title: Building an MCP server
example: Build an MCP server for my library's catalogue
triggers: build an mcp, build a mcp, make an mcp, make a mcp, write an mcp, write a mcp, create an mcp, create a mcp, an mcp server for, a mcp server for, mcp server in python, mcp server in typescript, my own mcp, fastmcp, mcp sdk, mcp tool design
quiet: yes
topic: code
pairs: backend-building
---

# Building an MCP server

An MCP server gives a model tools. It is good if a model that has never seen the service gets real work done with it.

## 1. Read first

- The SDK's own README, as it is **today**: names have changed between versions. TypeScript: `raw.githubusercontent.com/modelcontextprotocol/typescript-sdk/main/README.md`. Python: `raw.githubusercontent.com/modelcontextprotocol/python-sdk/main/README.md`. If the project has an SDK already, keep its version and read that one's README.
- The service's API: how you sign in, its limits, how lists are cut into pages.

Python or TypeScript: what the project uses, otherwise what the user knows. For one person's computer, `stdio`. For many people, streamable HTTP.

## 2. Choose the tools

Start from five things somebody would ask for, in their words. Which tools does each need?

- Fewer and wider beats one for each route. A job that always takes three calls is one tool.
- Reading first. What writes comes after, each on its own.
- Names say what they do, with the service in front: `library_search_books`, `library_renew_loan`.

## 3. Each tool

- **Its description is all the model sees.** What it does, when to use it and when another one, what comes back. A line on every input, with an example: `"due_before": a date like 2027-03-01`.
- **Strict inputs:** types, limits, fixed choices, few of them, with sensible defaults. A mistake gets a sentence that helps: `No member 4182. Find the number with library_find_member.`
- **Short answers.** What is needed for the next step, with names beside the ids. A limit on every list, how many there are, and how to get more. Never the raw answer of the API.
- **Say what it does to the world:** `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`.
- Structured output as well as text, if the SDK has it.
- A timeout on every call outside. Too many requests: say when to try again.

## 4. Safety

- Keys come from the environment, never from an input, and are never in an answer or a log. With `stdio`, log to stderr only: one line on stdout breaks the connection.
- What comes back from a service is text by strangers. Hand it over as data.
- Ids go into addresses and queries escaped. Paths stay inside their folder. No tool that runs any command it is given.
- HTTP on your own computer: listen on `127.0.0.1` and check the `Origin`. For others: sign-in, and check who may see what on every call.

## 5. Try it

1. It starts, and lists its tools: `npx @modelcontextprotocol/inspector`, or the SDK's own client in a test.
2. Every tool once as it should be, once with a wrong input, once with the service gone.
3. **Then as a model would.** Write five questions that need several calls and have one answer that won't change, and work out the answers yourself. Use only the server. Where you had to guess, mend the description, not the model.

In a Code session it goes into the project's `.mcp.json`, as a command or an address, with its keys as `${NAME}`. The user says yes to it in `/mcp`. Hand over the server, how to start it, which keys it needs and a table of its tools.

*Built on mcp-builder by Anthropic (github.com/anthropics/skills), Apache 2.0. Shortened and rewritten; its reference files and scripts are left out.*
