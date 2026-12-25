---
title: Connected apps and the web
nav: Apps and the web
lead: Let Primnox read your mail, your calendar, your repositories and the web.
---
Connect these in **Settings › Integrations**. All of them are **read-only**: Primnox can't send, post or change anything in them.

| App | What Primnox can read |
|---|---|
| GitHub | Repositories, files, issues, pull requests, commits, releases |
| Google | Gmail, Drive and Calendar, as you choose |
| Notion | The pages and databases you share with it |
| Slack | Channels it can see, threads, and search |
| The web | Search results, pages, PDFs and feeds |

Once something is connected, ask in your own words:

```text
Did the landlord reply about the deposit?
What changed in our repo since Monday?
```

The screen for each app says what to do there and what it will be able to read. Google asks for a client ID of your own, because Google reserves reading Gmail for reviewed apps. For your calendar alone you don't need one: [paste its link](notes-and-calendar.html#your-google-outlook-or-apple-calendar). Tokens are kept in your computer's keychain.

## Searching the web

Searching works with no key. Add a Brave Search key for better results. Switch it all off with **Let Primnox search and read the web**.

Primnox only opens public addresses. It refuses links to your own network and links with a password in them, and it checks every redirect again.

## More than these

A Code session can use any [MCP server](mcp.html).
