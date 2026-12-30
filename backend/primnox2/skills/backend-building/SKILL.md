---
name: backend-building
description: building a server, API or database that holds up in real use
title: Servers and APIs
example: Design an API for booking a badminton court
triggers: backend, back end, back-end, full stack, full-stack, rest api, build an api, make an api, create an api, design an api, api endpoint, api route, graphql api, fastapi, flask app, flask api, django app, django api, express server, express api, node server, web server in, database schema, db schema, sql schema, data model, database migration, webhook, auth system, authentication system, login system, crud, microservice, job queue, background worker
pairs: ui-design
topic: code
---

# Building a backend

Inside an existing project, follow its framework, layout and naming. Otherwise pick the plainest
thing that does the job: one service, one database, few dependencies.

## 1. Decide before you write code

Say these in a few lines, then build:

- **The things and how they relate**, with the rules that must always hold ("a seat is booked once").
- **Who may do what** to each of them.
- **The contract**: each route with its input, output and errors.
- What you are leaving out, and any guess you made.

## 2. Data

- Put rules in the database as well as the code: `NOT NULL`, `UNIQUE`, foreign keys, `CHECK`.
- Money in whole minor units or a decimal type, never a float. Times in UTC, with the zone kept when it matters.
- An index for every lookup and every foreign key you filter by; none for show.
- Steps that must happen together go in one transaction. Two people at once: a unique rule, a lock or a version number, not "check, then write".
- Migrations only go forward and are safe on a table with data: add, backfill, then tighten. Never edit one that has run.

## 3. The API

- Nouns in paths, the right verb, the right status: 201 made, 400 bad input, 401 not signed in, 403 not allowed, 404 not there, 409 clash, 422 fails a rule, 429 too many.
- One error shape everywhere: a stable code, and a sentence that says what to do next. Never a stack trace.
- Check every input at the edge: type, length, range, allowed values. Refuse unknown fields.
- Every list has a limit and a cursor. No route returns "everything".
- A request that charges, sends or creates takes an idempotency key, so a retry does it once.

## 4. Safety

- **Check ownership on every object**, not only sign-in: user A asks for user B's id and gets 404. It is the most common hole.
- Parameters in SQL, never strings joined together. The same for shell commands and file paths.
- Passwords with argon2 or bcrypt. Tokens random, short-lived, stored hashed. Cookies `HttpOnly`, `Secure`, `SameSite`.
- Secrets come from the environment, with an `.env.example` and no real values. Never in code, logs or replies.
- A URL the user gives can point inside your network: allow only public addresses.
- Webhooks: verify the signature on the raw body, answer fast, handle repeats.
- Limit sign-in, sign-up and anything costly. CORS names its origins, never `*` with cookies.

## 5. Staying up

- A timeout on every call that leaves the process. Retry only what is safe to repeat, with growing waits and a limit.
- Slow work goes to a background job that can run twice without harm.
- Log one line per request with an id, the route, the status and the time taken, and no personal data.
- A health route that checks the database. On shutdown, finish what is running.
- No query inside a loop: fetch the set at once.

## 6. Tests worth having

For each route: it works, bad input is refused, signed out is refused, **someone else's item is refused**.
Then the rule that matters most, with two requests at the same moment. Use a real database, not a mock of one.

## 7. Before you hand it over

Fix what fails. Run what you can, and say plainly what you did not run.

- [ ] It starts from a clean checkout with the commands you give.
- [ ] Every route checks input, sign-in and ownership.
- [ ] No secret, stack trace or other person's data can come back in a reply.
- [ ] The same request twice, and two at once, both end up right.
- [ ] Lists are limited; lookups have an index.
- [ ] The database down and an outside service slow both give a clear error.
- [ ] Migration, `.env.example`, tests and a short way to run it are there.
