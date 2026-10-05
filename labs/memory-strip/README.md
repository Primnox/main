# memory-strip

A sketch of a living identity for Primnox: a transparent hologram Möbius strip.
At rest it is one thread of light. When Primnox reaches into memory, the thread
opens into a see-through strip, weaves the stretch of time it is searching, and
locks onto what it found.

Every behaviour from the identity brainstorm is on it (38 of them, grouped as
memory, work, privacy, brainstorm and life, personality, lifecycle). It tours
through them on its own and never stops moving; pick one to stay on it.

Open `index.html` in a browser. It loads three.js r147 and its bloom pass from
jsDelivr, so it needs a network connection. Everything is one file: shaders,
overlays and the behaviour list live in the inline script.

All text on it is example data. Nothing here is wired to the app. The turn
behaviours are named after the real `TurnStatus` values in
`packages/ui/src/types.ts`, so they can be driven by them later; the places it
would go are the chat avatar (`frontend/src/app/views/ChatView.tsx`) and the
rail mark (`packages/ui/src/components/FluentRail.tsx`).
