"""Cognition — the layer between "the system found something" and "the model
sees it", and between "the model wants something" and "it happens".

Built out of one measured, reproducible bug: a plain user message ("read
these files for me", nothing to do with any codebase) had `knowledge.query()`
fall back to a single common word, "files", which alone matched 48 nodes in
Primnox's OWN indexed source — and every one of them went straight into the
model's context with no check at all. The model cited its own internal
function names back at the user as if they were relevant. That fix
(privacy/mirror.py-style: stopwords + a match-count ceiling) is still in
`knowledge/graph.py`, scoped to the one function that broke. This package is
what it generalizes into: retrieval sources keep doing their own fine-grained
filtering (they have the most context to do it precisely), and everything
they produce ALSO passes one shared checkpoint before it reaches a prompt.

The organizing principle, stated once so every module here can assume it
rather than re-argue it: the LLM should never be the thing deciding whether
retrieved information is trustworthy, relevant, or safe to act on. That
decision belongs to code that runs the same way every time, that can be
tested, and that can explain itself after the fact — not to the one
component in the loop that also has to write the reply.

  relevance.py   the gate: candidates in, accepted context + a reject trace out
  router.py      per-turn decision: which domains, how much risk, which model
  conflict.py    memory lifecycle — supersession, contradiction, staleness
  planner.py     model intent -> a structured plan, before anything runs
  validator.py   execution result -> ground truth, not the model's claim about it

Each module is independently useful and independently tested — nothing here
requires the others to already exist, on purpose, so this can land in
working slices rather than as one large, unverifiable change.
"""
