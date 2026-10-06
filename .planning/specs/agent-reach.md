# Spec: Agent Reach, built into Primnox

**Created:** 2026-09-25
**Status:** built 2026-09-25 on `feature/agent-reach` (commits 10b6475, 0ea47e7, 9600fbb), unmerged
**Author:** team
**Epic:** none
**Branch:** `feature/agent-reach`, off `feature/integrations` (unmerged)

## Problem

Primnox can search the web and read a generic page, but it cannot read the sites people actually paste into a chat:
- **Stack Overflow and Reddit:** reading them as raw HTML loses which answer is accepted, the scores, and the thread structure.
- **X:** a post needs JavaScript, so a plain fetch gets nothing.
- **YouTube:** a video page has no transcript in its HTML.
- **RSS:** a feed comes back as raw XML.
- **Forums like XDA:** these have many posts per page, and the reader keeps only the first `<article>`.

As a result, the model says "I can't access that" or answers from an empty page.

[Agent Reach](https://github.com/Panniantong/Agent-Reach) (MIT) solves this for coding agents by installing a CLI per platform. Primnox builds the same capability in as tools instead.

## Goal

When a user pastes a link from any of these sites, `fetch_url` returns the content in a shape the model can use, read from this computer:
- web pages (any site, with dev sites like XDA and Stack Overflow as the main cases);
- YouTube;
- GitHub;
- RSS and Atom feeds;
- Reddit;
- X.

## User stories

- As a user, I paste a Stack Overflow link and get the question with its answers ranked, the accepted one marked.
- As a user, I paste a YouTube link and ask for a summary. The model reads the transcript instead of guessing from the title.
- As a user, I paste a Reddit thread or an X post and the model quotes what it actually says.
- As a user, I paste an XDA forum thread and the model reads all its posts, not just the first.
- As a user, I give a feed URL and get the latest entries.

## Requirements

**Must have:**
1. **Pages read locally:**
   - Every request goes from this computer directly to the site.
   - Never through Jina Reader or any other third-party reader (the user's decision).
   - The existing private-network and redirect guard stays in place for model-chosen URLs.
2. **Site-specific readers, chosen by URL inside `fetch_url`** (one tool, so small models don't have to pick between many):
   - **Stack Exchange** (stackoverflow, superuser, serverfault, askubuntu, mathoverflow, `*.stackexchange.com`): question and top answers through the public Stack Exchange API. No key needed. Answer links resolve to their question.
   - **Reddit** (posts, `redd.it` links, subreddit listings): the public `.json` view, with a cookie from Settings when Reddit refuses anonymous reads. It says so when it's blocked.
   - **X / Twitter** (a single post): the public embed endpoint, no login. Quoted posts and the post being replied to are included.
   - **YouTube** (watch, `youtu.be`, shorts, live): title and channel via oEmbed, and a timestamped transcript via `youtube-transcript-api`.
   - **GitHub** (repo, file, issue or PR): the existing GitHub readers. Public repos work with no token.
3. **Feeds:** RSS, Atom and RDF, whether found by URL or by content type, are parsed with `feedparser` into a list of entries.
4. **Generic pages:**
   - Forums with several `<article>` posts keep all of them.
   - Pages with no article or main element use the densest block of paragraphs.
   - A bot-check page ("Just a moment…") is reported as such, not as empty.
5. **Settings › Integrations › Reddit:** an optional cookie field, stored in the OS keyring.
   - The user pastes it themselves.
   - It's only ever sent to reddit.com.
6. **Composer:** the "Read a web page" entry in the Tools menu appears whenever `fetch_url` exists (bug #42).
7. **Build:** `requirements.txt` lists `feedparser` and `youtube-transcript-api`. Both are already in the dev venv, so nothing new is downloaded.

**Nice to have:** a transcript time range for long videos (`start` / `end`).

**Out of scope:**
- **X timelines, search and replies:** these need X's private GraphQL API, whose query ids rotate and which X's terms forbid automating. Single posts work without it.
- **Bilibili, XiaoHongShu, Douyin, LinkedIn:** not asked for.
- **Posting or writing to any site:** every reader is read-only.
- **Any cloud reader** (Jina, Exa, Firecrawl).

## Data model

No schema change. The Reddit cookie is a keyring secret (`integrations/store.set_secret("reddit", "cookie")`), and a row in `integrations` marks it as connected.

## API changes

- **`GET /integrations`:** gains a `reddit` connector (existing shape).
- **Tool changes:**
  - `fetch_url` changes only in its output for recognised sites;
  - its description lists the sites it reads.

## UI changes

- Settings › Integrations shows the Reddit card from the catalogue, with no new component.
- ComposerActions maps "Read a web page" to `fetch_url`.

## Edge cases

1. **Stack Exchange quota exhausted or API down:** fall back to reading the page like any other.
2. **Reddit 403 or 429 with no cookie:** say that Reddit refused an anonymous read, and point to Settings. With a cookie that's rejected, say that too.
3. **X post deleted, protected or age-gated:** say so. Nothing is invented.
4. **YouTube video with no transcript** (disabled or none generated): return the title and channel, and say plainly there is no transcript.
5. **A page that is only JavaScript, or a Cloudflare challenge:** say which one it is.
6. **Model-controlled URLs pointing inside the network:** still refused. Site readers call fixed public hosts only.
7. **Very long transcripts or threads:** capped with a count of what was left out.

## Testing criteria

Offline, with `httpx.MockTransport` plus a fake transcript API and fake keyring:
- Each site reader turns a real-shaped API response into readable output.
- Each failure case says the right thing.
- Routing sends each URL shape to the right reader.
- Feeds parse.
- A forum page keeps every post.
- A bot-check page is recognised.
- The private-network guard still holds for generic URLs.

## Dependencies

- `feature/integrations` (the `fetch_url`, `net`, `catalog`, `store` and `github` modules).
- Installed packages: `feedparser` 6.0.14, `youtube-transcript-api` 1.2.4, `bs4`, `lxml`, `markdownify`, `httpx`.
