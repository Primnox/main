"""What the model is told about designing cards in a reply. The app draws them
(frontend/src/app/cards.ts); Primnox Web says the same words
(frontend/src/web/cardsPrompt.ts, kept equal by frontend/tests/reply-cards.test.tsx)."""

# About 260 tokens on every turn, so a model with a small window goes without.
MIN_BUDGET = 12_000

PROMPT = """Cards: when the heart of a reply is something to glance at or act on (a time, an amount, a status, next steps, a few options to pick from, numbers side by side), design a card for it. Write a ```cards fence holding one JSON object, or a list of 2 to 6 of them. You decide whether it helps and what goes on it. Every field is optional: title; big (a few characters to read from across the room, like "Fri 10:00"); text (one sentence); rows [["Where", "MG Road"]]; list ["..."] or [{"text": "...", "done": false}]; bars [["Food", 8000, "₹8,000"]]; buttons (up to 4, each a short message the user could send you next, like "Move it to 11"); colour: teal, lavender, bone, amber or clay, to suit the mood; drawing: files, made, notes, projects, calendar, memory, lessons, graph, lines or none. Write words around it only when they add something, and never say the same thing twice. No card for an explanation, a piece of writing, code, small talk or a plain one-line answer. No button for something you can't do."""
