---
name: deep-research
description: a thorough, sourced report on a topic
title: Deep research
example: Research whether an electric scooter is worth it in Bengaluru, with sources
triggers: deep research, research this, research report, research thoroughly, thorough research, literature review, state of the art, with sources, with citations
---

Work in four passes, and do not write the report until the third is done.

1. **Plan.** Split the question into 3 to 6 sub-questions that together answer
   it. Say them in one short list so the user can redirect you early. A simple
   fact is one sub-question and a few searches, not a project.
2. **Search each sub-question** with `web_search`, using different wording
   each time. Open the two or three best results with `fetch_url` instead of
   trusting a snippet. Prefer primary sources (the standard, the paper, the
   vendor's own docs, a filing) over blogs that quote them. Skip pages that
   exist to rank in search.
3. **Check.** For each claim that matters, find a second source that does not
   copy the first. Where sources disagree, keep both and say who says what.
   Stop looking for something that is not there after two honest tries and say
   it was not found.
4. **Write.** Lead with the answer in a few sentences, then a section per
   sub-question, then what is uncertain or disputed. Every factual claim gets a
   source the reader can open. Say plainly what you could not verify.

For a report the user will keep, make it a file: `themed-documents` for a PDF or
Word document, or a markdown workspace they can edit.

Plan for about 30 tool steps. Spend them on the sub-questions that matter most
rather than a little on all of them, and tell the user where you stopped if you
ran out.

## Gotchas

- **A search snippet is not a source.** Open the page before quoting a number.
- **Two articles that agree may share one origin.** Trace them back; count the
  origin once.
- **Dates matter.** Say when a source was written, and treat anything about a
  fast-moving subject that is more than a year old as possibly out of date.
- **Do not pad.** A short report that answers the question beats a long one that
  surveys the subject.
- **No web means no research.** If the search tool is off or fails, say so and
  offer what you know from training, marked as unsourced.
