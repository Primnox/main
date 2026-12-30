---
title: The website
nav: The website
lead: How primnox.tech and Project P are built, checked and published.
---
The public site is plain files: no framework and no build server. It lives in `website/`. Project P, the teaser page, is in `project-p/`.

## What is there

| Address | What it is | Where it comes from |
|---|---|---|
| `/` | The front page: pick a request and the app's own footage answers | `website/index.html`, `assets/site.js` |
| `/pricing/`, `/download/`, `/whats-new/`, `/privacy/` | One tile at the head, plain words below | `website/<page>/index.html` |
| Project P | The guessing game | `project-p/index.html`, on its own host |

These docs are not on it. They are for Primnox's admins and managers, and the Web server serves them: `node documentation/build.mjs` copies the built pages into `web/server/docs-site/`, which is committed and goes out with the server. In Primnox Web, **Admin › Docs** opens them; the server checks the person's role on every page.

The top bar and the foot are written once, in `website/_parts/`, and filled into every page when the site is put together.

## Look at it before it goes out

```powershell
node scripts/build-site.mjs
node scripts/serve-site.mjs
```

Then open `http://127.0.0.1:5295/` for the site and `http://127.0.0.1:5295/project-p/` for Project P. Here, a right guess in Project P goes to this copy of the site instead of the live one.

`build-site.mjs` stops if a page links to a page or a file that isn't there, if two pages give the download a different size, or if the version on the download page isn't the newest on the what's new page. It also writes `sitemap.xml`, with the day each page last changed, and `robots.txt` from the pages it finds, and stops if two pages have the same title or description or a page gives a wrong address for itself.

The tab icon, the phone home-screen icon and the manifest's icons are drawn from the mark by `python scripts/make-site-icons.py` (needs Pillow). Run it again if the mark changes.

## From Project P to Primnox

Guessing the P right drains Project P's ink into the P like water down a drain: it turns faster near the middle, dips into a funnel and pulls in from the edges. The page then sends the visitor to the site with its colour in the address (`#p-deep-sea`, for example).

The site's first frame is Project P's last one: the same mark and the same name, in the same place. "Project" falls away, the P grows the rest of its name, and the mark's panel opens into the first tile (`assets/opening.js`). People who arrive any other way see a shorter version, once a visit. A key, a click or a scroll skips it, and it ends by itself after nine seconds whatever happens.

:::warning
The answer must never be written in Project P's page, comments included, nor anywhere in this repository.
:::

The page doesn't check guesses itself any more: it sends each one to the Web server (`web/server/src/project-p.ts`), which says whether it is the word and otherwise scores it, at most thirty a minute from one address. A page that carried the answer as a hash and the scorer as WebAssembly could be read in DevTools and brute-forced in seconds. The server needs two things that are kept on Render only:

- `P_ANSWER`, the word.
- `P_SCORER_KEY`, the key that opens `web/server/project-p-scorer.sealed`: the compiled scorer, sealed with AES-256-GCM and committed, so without the key it is noise. (`P_SCORER_PATH` takes a plain compiled scorer instead, for running it locally.)

Without `P_ANSWER` the route isn't there at all. `P_ORIGINS` lists the pages allowed to ask (default: Project P's address on Render).

## Publish

| What | Where it is served from | How |
|---|---|---|
| The site | A static site on Render, built from this repository's `main` with `node scripts/build-site.mjs` and served from `website-dist/` | Merge to `main`. Render builds and publishes it by itself |
| Project P | A static site on Render, from the `guess-project-p` repository | Copy `project-p/index.html` in and push. Render publishes it by itself |

Both take a minute or two to show.

The site's address is `https://primnox.tech/`; `www` leads there, set under **Custom Domains** on Render. In the domain's DNS, `www` is a CNAME to the site's own address on Render, and `primnox.tech` an A record to the address Render names. The pages, the sitemap and the domain that is first on Render have to name the same address. Until 29 December 2026 the site was served by GitHub Pages from the `Primnox/primnox.github.io` repository.

## In search results

Google finds the site by its sitemap, and shows each page by its title and description. In December 2026 it still showed a page that was long gone, under the `http://` address. Two things can only be done by whoever owns the accounts:

- **The domain's DNS**: Google's TXT record, `google-site-verification=…`, stays there for as long as Search Console is used. On Render `http://` leads to `https://` by itself; on GitHub Pages it was a second copy of the site.
- **[Google Search Console](https://search.google.com/search-console)**: add `primnox.tech`, hand in `https://primnox.tech/sitemap.xml` under **Sitemaps** once, and after a larger change paste a page's address into the box at the top and press **Request indexing**. It takes from a day to a few weeks to show.

The app in the browser is not for search results: `frontend/index.html` says so to search engines, and the public site never links to it.

## Keep it true

- The download page and the what's new page say which build can be downloaded. Change them when a release goes out, and look for "next build" on the others: what it promised has shipped.
- Pricing says Primnox for desktop is free and always will be (the owner’s decision of 2026-12-28). What a paid plan would hold isn’t decided: promise nothing about one, or about which features stay free.
- The slides, app and lesson films were recorded on 22 December 2026 in the released 2.0.0-alpha.4, answering with replies written beforehand, and shortened: the page says "Sped up". The code film is cut from the tour video. A new look means new films, of the version people can download.
