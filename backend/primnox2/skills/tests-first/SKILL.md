---
name: tests-first
description: building something with its tests written first, and tests that catch real breaks
title: Tests first
example: Add discount codes to the cart, test first
triggers: test first, tests first, test-first, tests-first, test driven, test-driven, tdd, red-green, write tests for the, write tests for my code, write tests for this, write a test for, write unit tests, write the tests, add tests, add a test, add unit tests, unit test, integration test, improve test coverage, raise the test coverage, missing tests
quiet: yes
topic: code
---

# Tests first

A test is worth keeping if it fails when the program breaks, and only then.

## The loop

1. **Say what you will test** in a few lines: what a user of this code can see it do, the edges, and what must be refused. Test through the way in that others use, not the parts inside.
2. **One test.** Name it as a sentence: `a used code is refused`.
3. **Run it and watch it fail** for the reason you expect. If it passes, it tests nothing new. If it fails for another reason, mend the test.
4. **The least code that makes it pass.** Nothing for later.
5. Run all of them. Then the next one.

Not all tests first and then all the code: tests written in one go check what you imagined. Tidy up when they pass, without changing what they say.

**A bug** gets its test before its fix: it must fail now, and pass after.

**Tests for code that exists:** write one, then break the code on purpose and see it fail, then put it back. A test that stayed green is no test.

## What makes a test good

- **Know the break it catches.** If you can't name a mistake that would make it fail, don't write it.
- **The expected value comes from somewhere else:** worked out by hand, from the spec, from a real example. Never from the code under test, or by the same sum.

```python
assert total([19.99, 5.01]) == sum([19.99, 5.01])   # says nothing
assert total([19.99, 5.01]) == 25.00                # worked out by hand
```

- **What it does, not how.** It should survive the inside being rewritten.
- **The real thing where you can.** A real database in memory beats a pretend one. Stand in only for what is slow, costs money or is outside: the network, the clock, a payment. A stand-in answers as the real one does, with every field.
- **Never check the stand-in itself:** "it was called" is worth a test only if the call is the point, like an email sent once.
- The edges: nothing, one, many, too many, the wrong kind, twice at once, somebody else's.
- Decimals: `5.01 - 5` is not `0.01`. Compare with room (`pytest.approx`, `toBeCloseTo`), or use numbers that come out even.
- No waiting for a fixed time. No order between tests. No test that only repeats a setting or a text.

## Follow the project

Use its test runner, its folders and its helpers. Look at two tests that are there before you write one. If there are none, pick what is usual for the language and say so.

**Skip tests** for a throwaway try, settings and generated code, and say that you did.

## Before you say it's done

- [ ] You ran the whole suite now, and read the end of the output.
- [ ] Each new test has been seen failing.
- [ ] No test was switched off or loosened to get there.

**Only code in a chat?** Python and its tests run in `run_python`: run them before you hand them over. If you can't, say that nobody has run them yet.

Give the numbers as they are: "41 pass, 1 fails, and it failed before too".

*Built on test-driven-development by Jesse Vincent (github.com/obra/superpowers), tdd by Matt Pocock (github.com/mattpocock/skills) and test-driven-development by Addy Osmani (github.com/addyosmani/agent-skills), all MIT.*
