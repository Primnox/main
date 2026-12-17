---
name: diagrams
description: drawing a flowchart or diagram that explains something
title: Diagrams
example: Draw a flowchart of how a UPI payment works
triggers: flowchart, flow chart, diagram, mermaid, sequence diagram, architecture diagram, er diagram, mind map, mindmap
---

A picture of how something works goes in your reply as a ```mermaid fence, which the user can
explore. If they want to keep it, make a mermaid artifact instead.

- Say what question the diagram answers, then draw only what answers it. Twelve boxes at most; split anything larger.
- Pick the kind that fits: `flowchart` for steps and choices, `sequenceDiagram` for who calls whom over time, `erDiagram` for data, `stateDiagram-v2` for states.
- One direction: `TD` for steps, `LR` for systems. The main path runs straight; exceptions branch off it.
- Boxes are short nouns or verbs. Label an arrow only when it is not obvious, and always label both sides of a choice.
- Put quotes round any label with brackets, slashes or punctuation: `A["Check (again)"]`. Without them it does not draw.
- No colours unless they mean something, and then say what.

Before you send it: every box is reached, every choice has all its answers, and nothing is drawn that the words never mention.
