# What opens web pages for web chats

A web chat can look at a page: the model asks for an address, this opens it in a browser, and a picture of the page and its words come back, for
the model and for the person (`frontend/src/web/pages/look.ts`). The owner's wish of 2027-01-01. In the app on a PC the same browser runs on
the PC (`backend/primnox2/integrations/blood.py`), and this isn't used.

The browser is [Blood Browser](https://github.com/context-dot-dev/blood-browser) (MIT), at a version fixed in the `Dockerfile` with the hash of its download.

**Why it stands alone.** Its makers say that nobody has audited it, that its processes are no sandbox, and not to run it where there are secrets. So it isn't
in Primnox's server. This service has no database and no names, and one key that is good for one thing. Each page is a process of its own that ends with
it. It opens public addresses only (`--block-private-networks`), and the browser's own control port is never opened.

**Who may ask.** Whoever brings a slip that Primnox's server signed for exactly that request, two minutes old at most, once (`web/server/src/pages.ts`). The
person's browser asks directly, so Primnox's server isn't told the page, and this service isn't told who asks. Neither writes it down.

| Setting | Here | On Primnox's server |
|---|---|---|
| `PAGES_KEY` | The same made-up 32 characters or more | The same |
| `PAGES_ORIGINS` | Where the web app is: `https://tester.primnox.tech` | |
| `PAGES_URL` | | Where this is, `https://...` |
| `PAGES_PERSON_DAY`, `PAGES_ALL_DAY` | | 60 and 1000 unless set |

**To switch it on, on Render:** New › Web Service › this repository, root directory `web/pages`, Docker. Set its two settings, then the two on
Primnox's server. To switch it off, take `PAGES_URL` and `PAGES_KEY` away there, or pause it in Admin › Server.

It needs a processor with AVX2 and about 512 MB, for two pages at a time. A service on Render's free plan sleeps after a quarter of an hour without a
request, and the first page after that waits for it to start.

`node --test web/pages/server.test.mjs` tries it; with `BLOOD_BROWSER` set to the program it opens real pages too.
