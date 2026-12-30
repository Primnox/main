---
name: make-it-faster
description: finding what makes a program, query or page slow, and proving the fix
title: Making it faster
example: Why is this query slow? It takes 4 seconds
triggers: make this faster, make this code faster, make my code faster, make the app faster, make my app faster, make my site faster, make the site faster, make my page faster, make the page faster, make the query faster, speed up my, speed up this, speed up the, speed this up, slow query, slow queries, slow page, query slow, query so slow, query is slow, query is so slow, code slow, code so slow, code is slow, code is so slow, page is slow, page is so slow, page so slow, site is slow, site is so slow, site so slow, api is slow, api so slow, app is slow, app is so slow, app so slow, script is slow, build is slow, endpoint is slow, loads slowly, loads too slowly, performance problem, performance issue, optimize performance, optimise performance, optimize this code, optimise this code, optimize my code, optimise my code, optimize this query, optimise this query, bottleneck in, profile this, profile my, core web vitals, lighthouse score, page speed, n+1
quiet: yes
topic: code
---

# Making it faster

Measure, change one thing, measure again. What feels slow and what is slow are often two places.

## 1. A number first

- What is slow, for whom, with how much data? Get one command or one page load that shows it, and write down the time: the middle of five runs, not the best one.
- Use data the size of the real thing. Ten rows hide everything.
- What is fast enough? If nobody said, propose a number and go.

**Only code in a chat?** Say what is likeliest and how to check it. Don't promise a figure you haven't measured. `run_python` can time a piece of Python for real.

## 2. Where the time goes

| Slow | Look at |
|---|---|
| One route | Its queries: how many, and the slowest one's plan (`EXPLAIN ANALYZE`) |
| Every route at once | Waiting for a connection, memory, the processor |
| Now and then | Locks, a job that runs beside it, a service outside |
| First load of a page | How much script and which pictures; what must arrive before anything shows |
| A click or typing | Long work in the page; drawing far more than changed |
| Python | `python -X importtime` for the start, `cProfile` for the rest |
| Node | `node --cpu-prof` |

Take the largest piece. Making a tenth of the time twice as fast saves a twentieth.

## 3. The usual causes

- **A query for each row.** Fetch the set at once.
- **Everything fetched.** A limit, an order, only the columns used.
- **An index that is missing or unused.** Read the plan before and after. A function around the column, or a `LIKE` that begins with `%`, passes a plain index by. An index that didn't change the plan goes out again: each one slows down writing.
- **The same thing worked out again and again,** or a list searched inside a loop: use a set or a map.
- **One after the other** what could go together: requests that don't need each other.
- **Pictures** larger than shown, or without width and height.
- **All the script on the first page.** Load the rest when it is needed.
- **Slow work while somebody waits:** give it to a background job and answer.

Keep a copy of results (a cache) last, not first. It needs an answer to "when is it wrong?".

## 4. Prove it

Same measurement, same data, same machine. Give both numbers: "4.1 s to 0.09 s, 200,000 rows". The tests still pass, and the result is the same as before.

**No clear gain? Take the change out,** and say so. Faster code that is harder to read has to earn it.

If it matters, leave a check behind that fails when it gets slow again: a limit on the number of queries or the size of the script holds better than one on time.

*Built on performance-optimization by Addy Osmani (github.com/addyosmani/agent-skills), MIT.*
