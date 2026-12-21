# To do

2026-12-21. One list of what is open, in order, with where each comes from. Details and reasons are in
`docs/research-map.md` (all sixteen areas) and `docs/inference-audit.md` (tokens and cost). Move a line to
the CHANGELOG when it ships.

## Next

0. **Files carry over between Python runs in one turn.** Each `run_python` gets a fresh sandbox
   folder: on 2026-12-21 a video's six rendered parts were in six folders and the final join, in a
   seventh, found none of them. The model then spent its last steps on a workspace instead.
1. **Real-model test set.** The checks run on 2026-12-21 (deck, CSV, 84-slide deck, picture, PDF, data, app,
   memory, web, Code fix, `!` command) as a repeatable script with expected outcomes. Paid: run only with a yes.
2. **Escalation.** A Code turn whose project check fails twice offers the same turn on a stronger model.
3. **Automatic effort.** Low for short edits and questions, higher for plans and many-file changes, from mode,
   files touched and message length.
4. **Connection pooling.** One kept-alive HTTPS connection per provider instead of one per step.
5. **Full-text search.** SQLite FTS5 over chats and documents.

## Then

6. **Outcomes per turn.** Tests passed, the person corrected it, retried: recorded, so cost per verified
   outcome can be measured.
7. **Task state in compaction.** Goal, decisions, files changed, errors, open work kept beside the summary.
8. **Usage detail.** Retry and tool-schema tokens shown apart; cost per task across turns.
9. **Named effects on tools.** Reads files, writes files, network, sends something; rules match on them.
10. **Reads in parallel.** The several reads of one step run on threads.
11. **Privacy Mirror false positives in code** ("sans", "Pomodoro", ":1").

## Later

12. **Plans as a structure** the runtime executes, with dependencies between helpers (DAG), priorities and
    a budget reserved per task.
13. **Learned routing** from the outcome data, minding selection bias; small predictive models only after.
14. **Evidence packs** per helper instead of whole documents; semantic de-duplication of context.
15. **Video QA**: frame sampling before an MP4 is saved; per-scene rendering if video becomes its own product.
16. **Screen differencing** for desktop control.
17. **Resume an interrupted turn** where it stopped.

## Only with own model serving

KV-cache quantization and offloading, speculative decoding, continuous batching (vLLM or llama.cpp
settings on the GPU).

## Outside the code

- Installer size: ONNX models and download on first launch, waiting on the AWS servers.
