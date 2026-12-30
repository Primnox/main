---
title: MCP servers
lead: Give a Code session tools from other programs and services.
---
[MCP](https://modelcontextprotocol.io) is a common way for programs to offer tools to an AI app. Primnox uses servers in Code sessions.

```json title=".mcp.json"
{
  "mcpServers": {
    "database": {
      "command": "npx",
      "args": ["-y", "some-database-server", "--read-only"],
      "env": { "DATABASE_URL": "${DATABASE_URL}" }
    },
    "tracker": {
      "type": "http",
      "url": "https://mcp.example.com",
      "headers": { "Authorization": "Bearer ${TRACKER_TOKEN}" }
    }
  }
}
```

`${NAME}` is filled in from your environment, and `${NAME:-default}` has something to fall back on, so a key never has to be in the file. Primnox's own model key can't be filled in this way. A key you set for a server goes to that server's host only: if it sends Primnox on to another, the keys stay behind.

| File | For |
|---|---|
| `.mcp.json` in the project | Everyone who works on it |
| `mcp.json` in [the data folder](files.html) | You, in every project |

## Before one runs

A server is a program on your computer, or a service that receives what the model sends it. A project's servers wait until you approve them in `/mcp`, and wait again if the file changes.

## Use one

Ask in your own words. Its tools are named `mcp__database__query`, which is also how you write [rules](code-permissions.html#how-to-write-one) for them. Their calls ask like any other that can change something.

A server may have hundreds of tools. When describing them all would take too much of the model's attention, Primnox lists them by name, and the model asks what one takes before it uses it. [REA](reverse-engineering.html), which is built in, works this way.

`/mcp` shows each server: ready, starting, or what went wrong, with a button to restart it. A server has 30 seconds to start, and a call has two minutes.
